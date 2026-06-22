"""用 ffmpeg 把视频音轨抽成极低码率 MP3（不落临时文件）。

和抽帧（frames.py）配套：在抽帧的同时顺手抽音，把人声/对话/环境声这条信息维度
也交给云端多模态模型，提升识别准确度。码率极低（默认 16kbps 单声道 16kHz），
几十分钟也只有几 MB；并只抽前 N 秒（音频按时长计 token），控制长视频成本。
"""
from __future__ import annotations

import subprocess

from .. import config
from .ffmpeg import get_ffmpeg_exe

# Windows 下隐藏子进程黑窗（与 frames.py 保持一致）
_CREATE_NO_WINDOW = 0x08000000 if hasattr(subprocess, "STARTUPINFO") else 0


def _run(args: list[str], capture_stdout: bool) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW,
    )


def extract_audio_mp3(path: str, max_seconds: int | None = None) -> bytes | None:
    """把视频音轨抽成低码率 MP3 字节；无音轨/抽取失败返回 None（静默降级）。

    Args:
        path: 视频文件路径。
        max_seconds: 最多抽取的秒数；默认取 config.AUDIO_MAX_SECONDS。
    """
    if max_seconds is None:
        max_seconds = config.AUDIO_MAX_SECONDS
    ffmpeg = get_ffmpeg_exe()
    args = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-t", str(max_seconds), "-i", path,
        "-vn",                                    # 丢弃画面
        "-ac", str(config.AUDIO_CHANNELS),        # 单声道
        "-ar", str(config.AUDIO_SAMPLE_RATE),     # 采样率
        "-b:a", config.AUDIO_BITRATE,             # 码率
        "-f", "mp3", "pipe:1",
    ]
    try:
        proc = _run(args, capture_stdout=True)
    except Exception:  # noqa: BLE001 —— 抽音失败不应中断主流程
        return None
    return proc.stdout or None
