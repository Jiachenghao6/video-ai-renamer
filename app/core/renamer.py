"""执行重命名，处理重名冲突。"""
from __future__ import annotations

import os
import time


def _resolve_collision(folder: str, stem: str, ext: str, self_path: str) -> str:
    """返回 folder 下不冲突的文件名（含扩展名）。

    若目标已存在且不是文件自身，则依次尝试 _01、_02 …
    self_path 用于忽略「目标就是文件自己」的情况（Windows 大小写不敏感）。
    """
    candidate = f"{stem}{ext}"
    target = os.path.join(folder, candidate)
    self_norm = os.path.normcase(os.path.abspath(self_path))

    i = 0
    while os.path.exists(target) and os.path.normcase(os.path.abspath(target)) != self_norm:
        i += 1
        candidate = f"{stem}_{i:02d}{ext}"
        target = os.path.join(folder, candidate)
    return candidate


def _safe_rename(src: str, dst: str) -> None:
    """稳健地把 src 改名为 dst。

    应对 Windows 上的两类干扰：
      1) 文件被 ffmpeg/杀毒/索引器短暂占用 → 短暂重试。
      2) os.rename 抛异常但其实已改好（部分杀软/网络盘会误报）→ 复查文件系统，
         若 src 已消失且 dst 已存在，则视为成功，避免「明明改好了却报错」。
    """
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            os.rename(src, dst)
            return
        except OSError as e:
            last_exc = e
            # 复查：改名其实已经生效
            if os.path.exists(dst) and not os.path.exists(src):
                return
            # 源还在 → 可能只是被短暂占用，稍等重试
            if os.path.exists(src) and attempt < 2:
                time.sleep(0.3)
                continue
            break
    # 最后再确认一次是否其实已成功
    if os.path.exists(dst) and not os.path.exists(src):
        return
    raise last_exc if last_exc else OSError(f"重命名失败：{src} -> {dst}")


def rename_file(original_path: str, new_stem: str) -> tuple[str, str]:
    """把 original_path 重命名为 new_stem + 原扩展名。

    Returns:
        (new_path, new_name) —— 实际生效的新路径与新文件名。
    """
    folder = os.path.dirname(original_path)
    ext = os.path.splitext(original_path)[1]
    new_name = _resolve_collision(folder, new_stem, ext, original_path)
    new_path = os.path.join(folder, new_name)

    # 名字完全没变则不动
    if os.path.normcase(os.path.abspath(new_path)) == os.path.normcase(os.path.abspath(original_path)):
        return original_path, os.path.basename(original_path)

    _safe_rename(original_path, new_path)
    return new_path, new_name
