"""通用「OpenAI 兼容」云端识别引擎。

OpenAI、Gemini、通义千问、智谱 GLM-4V、Moonshot/Kimi 等都提供 OpenAI 兼容的
/chat/completions 接口，区别只是 base_url、模型名、API Key，所以共用这一个类。
仅用标准库 urllib 发请求，不引入额外依赖、不绑定某家 SDK。
"""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request

from .. import config
from ..models import SceneTags
from .base import VisionEngine, EngineError
from .prompt import build_prompt, parse_scene_tags

# 服务端/网络类瞬时错误（重试或换 key 都可能有用）
_TRANSIENT = {500, 502, 503, 504, 529}


class _RateLimited(Exception):
    """该 key 触发 429 限额/限速。retry_after 为服务端建议的等待秒数（可选）。"""
    def __init__(self, retry_after: float | None = None):
        super().__init__("rate limited")
        self.retry_after = retry_after


class _InvalidKey(Exception):
    """该 key 鉴权失败（401/403）——填错/过期/无权限。"""
    def __init__(self, code: int, detail: str = ""):
        super().__init__(f"invalid key (HTTP {code})")
        self.code = code
        self.detail = detail


class _Transient(Exception):
    """服务端 5xx 或网络错误（同一 key 退避后可重试）。"""
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class OpenAICompatibleEngine(VisionEngine):
    """面向任何 OpenAI 兼容多模态接口的引擎。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        api_keys: list[str] | None = None,
        auto_route: bool = False,
        display_name: str = "云端 API",
        timeout: int = config.API_TIMEOUT,
        max_retries: int = config.API_MAX_RETRIES,
        retry_base: float = config.API_RETRY_BASE,
        retry_cap: float = config.API_RETRY_CAP,
        route_max_passes: int = config.KEY_ROUTE_MAX_PASSES,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.model = model
        # 统一成有序、去空的 key 列表；第一个为「当前选中」。
        keys = list(api_keys) if api_keys else ([api_key] if api_key else [])
        self.api_keys = [k.strip() for k in keys if k and k.strip()]
        self.api_key = self.api_keys[0] if self.api_keys else ""  # 兼容单 key 路径
        self.auto_route = auto_route
        self.display_name = display_name
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_base = retry_base
        self.retry_cap = retry_cap
        self.route_max_passes = route_max_passes

    # 云端无需预热/释放显存
    def warmup(self) -> None:
        if not self.base_url:
            raise EngineError("未配置接口地址（base_url）。")
        if not self.model:
            raise EngineError("未指定模型名。")
        if not self.api_keys:
            raise EngineError(f"{self.display_name} 需要 API Key，请在界面里填写。")

    @staticmethod
    def _image_part(data: bytes) -> dict:
        b64 = base64.b64encode(data).decode("ascii")
        return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}

    @staticmethod
    def _audio_part(data: bytes) -> dict:
        b64 = base64.b64encode(data).decode("ascii")
        return {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}}

    def describe(self, frames: list[bytes], reference: list[bytes] | None = None,
                 audio: bytes | None = None) -> SceneTags:
        if not frames:
            raise EngineError("没有可用于识别的帧")
        self.warmup()  # 校验配置齐全
        ref = reference or []

        content = [{"type": "text", "text": build_prompt(
            with_identity=bool(ref), reference_count=len(ref), with_audio=bool(audio))}]
        if ref:
            content.append({"type": "text", "text": "【参考人物照片】："})
            content.extend(self._image_part(r) for r in ref)
            content.append({"type": "text", "text": "【视频画面】："})
        for frame in frames:
            content.append(self._image_part(frame))
        if audio:
            content.append({"type": "text", "text": "【视频音频】："})
            content.append(self._audio_part(audio))

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0.2,
        }
        text = self._post_chat(payload)
        return parse_scene_tags(text)

    # ------------------------------------------------------------------
    def _post_chat(self, payload: dict) -> str:
        """发请求并拿回模型文本。多 key + auto_route 时按限额自动切换。"""
        if self.auto_route and len(self.api_keys) > 1:
            return self._post_routed(payload)
        return self._post_single(payload, self.api_keys[0])

    def _post_single(self, payload: dict, api_key: str) -> str:
        """单 key 路径：429/5xx/网络错误退避重试，鉴权失败立即报错。"""
        attempt = 0
        while True:
            try:
                return self._request_once(payload, api_key)
            except _RateLimited as e:
                if attempt < self.max_retries:
                    time.sleep(self._retry_wait(e.retry_after, attempt))
                    attempt += 1
                    continue
                raise EngineError(
                    f"{self.display_name} 触发限流或额度不足（HTTP 429）。可在界面添加多个 API Key 并开启「限额自动切换」。"
                ) from e
            except _Transient as e:
                if attempt < self.max_retries:
                    time.sleep(self._backoff(attempt))
                    attempt += 1
                    continue
                raise EngineError(e.message) from e
            except _InvalidKey as e:
                raise EngineError(self._friendly_http_error(e.code, e.detail)) from e

    def _post_routed(self, payload: dict) -> str:
        """多 key 自动路由：遇 429 切下一个 key；全部 429 则整体冷却后再从头试。

        鉴权失败（无效 key）按用户设定立即停下报错，避免静默跳过填错的 key。
        """
        keys = self.api_keys
        n = len(keys)
        last_transient: str | None = None
        for pass_no in range(self.route_max_passes + 1):
            limited = 0
            for key in keys:
                try:
                    return self._request_once(payload, key)
                except _RateLimited:
                    limited += 1
                    continue          # 这个 key 被限额，换下一个
                except _Transient as e:
                    last_transient = e.message
                    continue          # 服务端/网络抖动，也换下一个试试
                except _InvalidKey as e:
                    raise EngineError(self._friendly_http_error(e.code, e.detail)) from e
            # 本轮所有 key 都没成功
            if limited == 0 and last_transient:
                # 没有一个是 429，而是服务端/网络问题——直接报这个
                raise EngineError(last_transient)
            if pass_no < self.route_max_passes:
                time.sleep(self._backoff(pass_no))  # 整体冷却，让每分钟限速恢复
        raise EngineError(
            f"全部 {n} 个 API Key 都已被限额（HTTP 429）。请稍后再试，或更换/增加可用的 Key。"
        )

    def _request_once(self, payload: dict, api_key: str) -> str:
        """用指定 key 发一次请求。成功返回模型文本；否则抛出分类异常。"""
        url = f"{self.base_url}/chat/completions"
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        try:
            req = urllib.request.Request(url, data=data, method="POST", headers=headers)
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="ignore")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore") if e.fp else ""
            if e.code == 429:
                raise _RateLimited(self._parse_retry_after(e)) from e
            if e.code in (401, 403):
                raise _InvalidKey(e.code, detail) from e
            if e.code in _TRANSIENT:
                raise _Transient(self._friendly_http_error(e.code, detail)) from e
            raise EngineError(self._friendly_http_error(e.code, detail)) from e
        except urllib.error.URLError as e:
            raise _Transient(f"网络错误，无法连接 {self.base_url}：{e.reason}") from e

        try:
            obj = json.loads(body)
            return obj["choices"][0]["message"]["content"] or ""
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
            raise EngineError(f"接口返回格式异常：{body[:300]}") from e

    def _backoff(self, attempt: int) -> float:
        """指数退避：base * 2^attempt，封顶 retry_cap。"""
        return min(self.retry_base * (2 ** attempt), self.retry_cap)

    def _retry_wait(self, retry_after: float | None, attempt: int) -> float:
        """优先用服务端给的 Retry-After，否则指数退避。"""
        if retry_after is not None:
            return min(retry_after, self.retry_cap)
        return self._backoff(attempt)

    @staticmethod
    def _parse_retry_after(err: urllib.error.HTTPError) -> float | None:
        try:
            ra = err.headers.get("Retry-After") if err.headers else None
            if ra and ra.strip().isdigit():
                return float(ra.strip())
        except Exception:  # noqa: BLE001
            pass
        return None

    @staticmethod
    def list_models(base_url: str, api_key: str, timeout: int = 15) -> list[str]:
        """从 OpenAI 兼容接口的 /models 拉取当前可用模型 ID（实时对齐官方）。"""
        base = (base_url or "").rstrip("/")
        if not base:
            raise EngineError("未配置接口地址（base_url）。")
        if not (api_key or "").strip():
            raise EngineError("需要 API Key 才能拉取模型列表。")
        req = urllib.request.Request(
            f"{base}/models", method="GET",
            headers={"Authorization": f"Bearer {api_key.strip()}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="ignore")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore") if e.fp else ""
            raise EngineError(f"拉取模型列表失败（HTTP {e.code}）。{detail[:160]}") from e
        except urllib.error.URLError as e:
            raise EngineError(f"网络错误，无法连接 {base}：{e.reason}") from e

        try:
            data = json.loads(body).get("data") or []
        except json.JSONDecodeError as e:
            raise EngineError(f"模型列表返回格式异常：{body[:200]}") from e
        ids = []
        for m in data:
            mid = (m.get("id") or "").strip()
            if mid:
                ids.append(mid.split("/")[-1])  # 去掉 Gemini 可能带的 "models/" 前缀
        return sorted(set(ids))

    def _friendly_http_error(self, code: int, detail: str) -> str:
        snippet = detail.strip()[:200]
        if code in (401, 403):
            return f"API Key 无效或无权限（HTTP {code}）。请检查 {self.display_name} 的 Key。"
        if code == 404:
            return f"模型 {self.model} 不存在或地址不对（HTTP 404）。{snippet}"
        if code == 429:
            return f"{self.display_name} 触发限流或额度不足（HTTP 429）。{snippet}"
        if code == 400:
            return f"请求被拒绝（HTTP 400），可能是模型不支持图片/音频或参数问题。{snippet}"
        return f"{self.display_name} 调用失败（HTTP {code}）。{snippet}"
