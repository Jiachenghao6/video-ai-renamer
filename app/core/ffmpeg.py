"""定位 ffmpeg 可执行文件：优先系统 PATH，回退 imageio-ffmpeg 内置二进制。"""
from __future__ import annotations

import functools
import shutil


@functools.lru_cache(maxsize=1)
def get_ffmpeg_exe() -> str:
    """返回可用的 ffmpeg 可执行路径。"""
    system = shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(
            "找不到 ffmpeg。请安装系统 ffmpeg 或执行 pip install imageio-ffmpeg。"
        ) from e
