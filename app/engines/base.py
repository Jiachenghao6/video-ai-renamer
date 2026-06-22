"""识别引擎抽象接口。

这是整个「AI 识别」步骤的统一契约：
    输入  = 同一段视频抽取的若干帧（图片字节）
    输出  = 结构化的三维度描述 SceneTags

任何后端（本地 Ollama、云端多模态 API…）只要实现这个接口即可被主流程使用，
主流程/界面/文件处理逻辑都不需要知道具体后端是什么。
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import SceneTags


class VisionEngine(ABC):
    """视觉识别引擎抽象基类。"""

    #: 供 UI / 日志展示的人类可读名称
    display_name: str = "未命名引擎"

    @abstractmethod
    def describe(self, frames: list[bytes]) -> SceneTags:
        """综合给定帧，输出三维度描述。

        Args:
            frames: 同一段视频抽取的若干帧，每帧为图片字节（JPEG）。
        Returns:
            SceneTags：主体动作 / 场景环境 / 氛围调性 + 原始输出。
        Raises:
            EngineError: 调用后端失败（连接不上、模型缺失、超时等）。
        """
        raise NotImplementedError

    def warmup(self) -> None:
        """批处理开始时调用，可用于预加载模型到显存。默认无操作。"""
        return None

    def release(self) -> None:
        """批处理结束时调用，可用于释放显存/资源。默认无操作。"""
        return None


class EngineError(RuntimeError):
    """识别引擎调用失败。"""
