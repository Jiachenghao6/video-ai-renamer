"""引擎注册表 / 工厂。

主流程通过 get_engine(key, ...) 拿到一个 VisionEngine 实例，不关心具体类型。
新增云端厂商：在 config.ENGINE_SPECS 加一条即可（base_url/模型/是否需 key），
本文件与 UI 都会自动识别，无需改动主程序。
"""
from __future__ import annotations

from .base import VisionEngine
from .ollama_engine import OllamaVisionEngine
from .openai_compat import OpenAICompatibleEngine
from .. import config


def available_engines() -> dict[str, str]:
    """返回 {key: 显示名}，供 GUI 下拉框（按 ENGINE_SPECS 顺序）。"""
    return {key: spec["name"] for key, spec in config.ENGINE_SPECS.items()}


def engine_spec(key: str | None = None) -> dict:
    key = key or config.ENGINE
    try:
        return config.ENGINE_SPECS[key]
    except KeyError:
        raise ValueError(f"未知的识别引擎: {key!r}（可选: {list(config.ENGINE_SPECS)}）")


def get_engine(
    key: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    api_keys: list[str] | None = None,
    auto_route: bool = False,
) -> VisionEngine:
    """按 key + 运行时参数创建引擎实例。

    api_keys 为有序的多 key 列表（首个为当前选中）；auto_route 为限额自动切换开关。
    仍兼容只传单个 api_key 的老调用。
    """
    key = key or config.ENGINE
    spec = engine_spec(key)
    kind = spec["kind"]

    if kind == "ollama":
        return OllamaVisionEngine(model=model or config.OLLAMA_MODEL)

    if kind == "openai_compat":
        models = spec.get("models") or []
        return OpenAICompatibleEngine(
            base_url=base_url or spec.get("base_url", ""),
            model=model or (models[0] if models else ""),
            api_key=api_key,
            api_keys=api_keys,
            auto_route=auto_route,
            display_name=spec["name"],
        )

    raise ValueError(f"未知的引擎类型: {kind!r}")


def list_models(
    key: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> list[str]:
    """拉取该引擎当前可用的模型列表（本地 Ollama 列本地模型；云端查官方 /models）。"""
    key = key or config.ENGINE
    spec = engine_spec(key)
    kind = spec["kind"]
    if kind == "ollama":
        return OllamaVisionEngine().list_models()
    if kind == "openai_compat":
        return OpenAICompatibleEngine.list_models(
            base_url or spec.get("base_url", ""), api_key or "",
        )
    raise ValueError(f"未知的引擎类型: {kind!r}")
