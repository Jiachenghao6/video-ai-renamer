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

# 可自动重试的 HTTP 状态码（限流 + 服务端错误）
_RETRYABLE = {429, 500, 502, 503, 504, 529}


class OpenAICompatibleEngine(VisionEngine):
    """面向任何 OpenAI 兼容多模态接口的引擎。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None,
        display_name: str = "云端 API",
        timeout: int = config.API_TIMEOUT,
        max_retries: int = config.API_MAX_RETRIES,
        retry_base: float = config.API_RETRY_BASE,
        retry_cap: float = config.API_RETRY_CAP,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.model = model
        self.api_key = (api_key or "").strip()
        self.display_name = display_name
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_base = retry_base
        self.retry_cap = retry_cap

    # 云端无需预热/释放显存
    def warmup(self) -> None:
        if not self.base_url:
            raise EngineError("未配置接口地址（base_url）。")
        if not self.model:
            raise EngineError("未指定模型名。")
        if not self.api_key:
            raise EngineError(f"{self.display_name} 需要 API Key，请在界面里填写。")

    @staticmethod
    def _image_part(data: bytes) -> dict:
        b64 = base64.b64encode(data).decode("ascii")
        return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}

    def describe(self, frames: list[bytes], reference: list[bytes] | None = None) -> SceneTags:
        if not frames:
            raise EngineError("没有可用于识别的帧")
        self.warmup()  # 校验配置齐全
        ref = reference or []

        content = [{"type": "text", "text": build_prompt(with_identity=bool(ref), reference_count=len(ref))}]
        if ref:
            content.append({"type": "text", "text": "【参考人物照片】："})
            content.extend(self._image_part(r) for r in ref)
            content.append({"type": "text", "text": "【视频画面】："})
        for frame in frames:
            content.append(self._image_part(frame))

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0.2,
        }
        text = self._post_chat(payload)
        return parse_scene_tags(text)

    # ------------------------------------------------------------------
    def _post_chat(self, payload: dict) -> str:
        url = f"{self.base_url}/chat/completions"
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        body = None
        attempt = 0
        while True:
            try:
                req = urllib.request.Request(url, data=data, method="POST", headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = resp.read().decode("utf-8", errors="ignore")
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", errors="ignore") if e.fp else ""
                # 429 限流、5xx 服务端错误、以及（有限地）403 都重试
                retryable = e.code in _RETRYABLE or e.code == 403
                if retryable and attempt < self.max_retries:
                    time.sleep(self._retry_wait(e, attempt))
                    attempt += 1
                    continue
                raise EngineError(self._friendly_http_error(e.code, detail)) from e
            except urllib.error.URLError as e:
                if attempt < self.max_retries:
                    time.sleep(self._backoff(attempt))
                    attempt += 1
                    continue
                raise EngineError(f"网络错误，无法连接 {self.base_url}：{e.reason}") from e

        try:
            obj = json.loads(body)
            return obj["choices"][0]["message"]["content"] or ""
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
            raise EngineError(f"接口返回格式异常：{body[:300]}") from e

    def _backoff(self, attempt: int) -> float:
        """指数退避：base * 2^attempt，封顶 retry_cap。"""
        return min(self.retry_base * (2 ** attempt), self.retry_cap)

    def _retry_wait(self, err: urllib.error.HTTPError, attempt: int) -> float:
        """优先用服务端给的 Retry-After，否则指数退避。"""
        try:
            ra = err.headers.get("Retry-After") if err.headers else None
            if ra and ra.strip().isdigit():
                return min(float(ra.strip()), self.retry_cap)
        except Exception:  # noqa: BLE001
            pass
        return self._backoff(attempt)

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
            return f"请求被拒绝（HTTP 400），可能是模型不支持图片或参数问题。{snippet}"
        return f"{self.display_name} 调用失败（HTTP {code}）。{snippet}"
