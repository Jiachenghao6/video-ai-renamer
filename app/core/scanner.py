"""扫描文件夹，找出待处理的视频文件（可选递归子文件夹）。"""
from __future__ import annotations

import os

from .. import config


def scan_videos(folder: str, recursive: bool = False) -> list[str]:
    """返回 folder 下所有视频文件的完整路径，按路径排序。

    Args:
        folder: 待扫描文件夹。
        recursive: True 时递归处理所有子文件夹；False 只扫当前一层。
    隐藏文件/文件夹（以 . 开头）忽略。
    """
    if not folder or not os.path.isdir(folder):
        return []
    exts = config.VIDEO_EXTENSIONS
    out: list[str] = []

    if recursive:
        for root, dirs, files in os.walk(folder):
            # 跳过隐藏目录
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if name.startswith("."):
                    continue
                if name.lower().endswith(exts):
                    out.append(os.path.join(root, name))
    else:
        for name in os.listdir(folder):
            if name.startswith("."):
                continue
            path = os.path.join(folder, name)
            if os.path.isfile(path) and name.lower().endswith(exts):
                out.append(path)

    out.sort(key=lambda p: p.lower())
    return out


def display_name(path: str, base_folder: str) -> str:
    """用于表格展示的名字：递归时显示相对 base_folder 的相对路径，否则只显示文件名。"""
    try:
        rel = os.path.relpath(path, base_folder)
    except ValueError:
        return os.path.basename(path)
    return rel if not rel.startswith("..") else os.path.basename(path)
