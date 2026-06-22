"""本地 Ollama 识别引擎。

用本地视觉模型（默认 qwen2.5vl:7b）识别画面。模型按需加载、整批结束后卸载释放显存。
"""
from __future__ import annotations

from .. import config
from ..models import SceneTags
from .base import VisionEngine, EngineError
from .prompt import build_prompt, parse_scene_tags


class OllamaVisionEngine(VisionEngine):
    display_name = "本地 Ollama"

    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
        keep_alive: str | int = config.OLLAMA_KEEP_ALIVE,
        timeout: int = config.OLLAMA_TIMEOUT,
    ):
        self.model = model or config.OLLAMA_MODEL
        self.host = host if host is not None else config.OLLAMA_HOST
        self.keep_alive = keep_alive
        self.timeout = timeout
        self._client = None  # 延迟创建，避免 import 时就要求 ollama 在线

    # -- 内部 -------------------------------------------------------------
    def _get_client(self):
        if self._client is None:
            try:
                import ollama  # 延迟导入，使该后端的依赖只在被用到时才需要
            except ImportError as e:  # pragma: no cover
                raise EngineError("未安装 ollama Python 包，请先 pip install ollama") from e
            self._client = ollama.Client(host=self.host, timeout=self.timeout)
        return self._client

    def list_models(self) -> list[str]:
        """列出本地已下载的 Ollama 模型名。"""
        client = self._get_client()
        try:
            resp = client.list()
        except Exception as e:  # noqa: BLE001
            raise EngineError(self._friendly_error(e)) from e
        models = resp.get("models", []) if isinstance(resp, dict) else getattr(resp, "models", [])
        names = []
        for m in models:
            name = (m.get("model") or m.get("name")) if isinstance(m, dict) else (
                getattr(m, "model", None) or getattr(m, "name", None))
            if name:
                names.append(name)
        return sorted(names)

    # -- 生命周期 ---------------------------------------------------------
    def warmup(self) -> None:
        """把模型载入显存（发一个空 generate）。失败时抛出友好错误。"""
        client = self._get_client()
        try:
            client.generate(model=self.model, prompt="", keep_alive=self.keep_alive)
        except Exception as e:  # noqa: BLE001
            raise EngineError(self._friendly_error(e)) from e

    def release(self) -> None:
        """卸载模型释放显存（keep_alive=0）。释放失败不影响主流程。"""
        if self._client is None:
            return
        try:
            self._client.generate(model=self.model, prompt="", keep_alive=0)
        except Exception:  # noqa: BLE001
            pass

    # -- 识别 -------------------------------------------------------------
    def describe(self, frames: list[bytes], reference: list[bytes] | None = None,
                 audio: bytes | None = None) -> SceneTags:
        # 本地视觉模型仅支持图片，audio 参数忽略（保持与抽象接口一致）。
        if not frames:
            raise EngineError("没有可用于识别的帧")
        ref = reference or []
        prompt = build_prompt(with_identity=bool(ref), reference_count=len(ref))
        # 参考照片放在最前，prompt 已说明「前 k 张是参考照片」
        images = ref + frames
        client = self._get_client()
        try:
            resp = client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt, "images": images}],
                keep_alive=self.keep_alive,
                options={"temperature": 0.2},
            )
        except Exception as e:  # noqa: BLE001
            raise EngineError(self._friendly_error(e)) from e

        content = (resp.get("message") or {}).get("content", "") if isinstance(resp, dict) else getattr(resp.message, "content", "")
        return parse_scene_tags(content or "")

    @staticmethod
    def _friendly_error(e: Exception) -> str:
        msg = str(e)
        low = msg.lower()
        if "connection" in low or "refused" in low or "max retries" in low:
            return "无法连接 Ollama 服务，请确认 Ollama 已启动（命令行运行 `ollama serve` 或打开 Ollama 应用）。"
        if "not found" in low or "no such model" in low or "pull" in low:
            return f"模型 {config.OLLAMA_MODEL} 不存在，请先运行：ollama pull {config.OLLAMA_MODEL}"
        if "timeout" in low or "timed out" in low:
            return "Ollama 识别超时，可尝试关闭其他占用显存的程序后重试。"
        return f"Ollama 调用失败：{msg}"
