"""可替换的识别引擎模块。

主流程只依赖 base.VisionEngine 抽象与 registry.get_engine()，
不直接 import 任何具体后端（如 Ollama），从而保证后期可无侵入地新增后端。
"""
