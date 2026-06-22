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


def scan_videos_multi(folders: list[str], recursive: bool = False) -> list[str]:
    """扫描多个文件夹，合并去重后返回所有视频路径（按路径排序）。

    多个文件夹可能彼此嵌套或重复，这里按绝对路径去重，避免同一文件被处理两次。
    """
    seen: set[str] = set()
    out: list[str] = []
    for folder in folders or []:
        for p in scan_videos(folder, recursive=recursive):
            key = os.path.normcase(os.path.abspath(p))
            if key not in seen:
                seen.add(key)
                out.append(p)
    out.sort(key=lambda p: p.lower())
    return out


def display_name(path: str, base_folder: str) -> str:
    """用于表格展示的名字：递归时显示相对 base_folder 的相对路径，否则只显示文件名。"""
    try:
        rel = os.path.relpath(path, base_folder)
    except ValueError:
        return os.path.basename(path)
    return rel if not rel.startswith("..") else os.path.basename(path)


def display_name_multi(path: str, folders: list[str]) -> str:
    """多文件夹下的展示名：找出包含该文件的选中文件夹，显示「文件夹名/相对路径」。

    这样跨多个文件夹时，一眼能看出每个文件属于哪个文件夹。
    """
    owner = ""
    for f in folders or []:
        try:
            rel = os.path.relpath(path, f)
        except ValueError:
            continue
        if not rel.startswith(".."):
            # 取「最深」的归属文件夹（嵌套时更精确）
            if len(f) > len(owner):
                owner = f
    if not owner:
        return os.path.basename(path)
    try:
        # 相对 owner 的父目录 → 带上 owner 自己的名字，提供归属上下文
        return os.path.relpath(path, os.path.dirname(owner))
    except ValueError:
        return os.path.basename(path)
