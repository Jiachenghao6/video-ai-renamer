"""读取拍摄时间：优先视频元数据 creation_time，否则用文件修改时间。"""
from __future__ import annotations

import os
import re
import subprocess
from datetime import datetime, timezone

from .ffmpeg import get_ffmpeg_exe

_CREATE_NO_WINDOW = 0x08000000 if hasattr(subprocess, "STARTUPINFO") else 0
_CREATION_RE = re.compile(r"creation_time\s*:\s*([0-9T:\-\.Z\+ ]+)", re.IGNORECASE)


def _read_creation_time(path: str) -> datetime | None:
    """从 ffmpeg 元数据解析 creation_time，返回本地时间的 datetime。"""
    ffmpeg = get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", path],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW,
    )
    stderr = proc.stderr.decode("utf-8", errors="ignore")
    m = _CREATION_RE.search(stderr)
    if not m:
        return None
    raw = m.group(1).strip()
    try:
        # ISO8601，可能带 Z（UTC）。统一解析后转本地时间。
        iso = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone()  # 转本地时区
            dt = dt.replace(tzinfo=None)
        return dt
    except ValueError:
        return None


def get_capture_time(path: str) -> datetime:
    """返回视频的拍摄时间（本地时间）。失败回退到文件修改时间。"""
    dt = _read_creation_time(path)
    if dt is not None and dt.year > 1970:
        return dt
    return datetime.fromtimestamp(os.path.getmtime(path))


def format_timestamp(dt: datetime) -> str:
    """格式化为 YYYY-MM-DD_HHMM。"""
    return dt.strftime("%Y-%m-%d_%H%M")
