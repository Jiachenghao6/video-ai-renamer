"""把拍摄时间 + 三维度描述拼接、清洗成合法文件名（不含扩展名）。

格式：YYYY-MM-DD_HHMM_主体动作_场景环境_氛围调性
"""
from __future__ import annotations

import re

from .. import config
from ..models import SceneTags

# 非「字（含中文/字母/数字/下划线）」的字符一律视为分隔，替换为下划线
_NONWORD_RE = re.compile(r"[^\w]+", re.UNICODE)
_MULTI_US_RE = re.compile(r"_+")

# 本工具产出的文件名形如 2026-06-21_1830_主体_场景_氛围
# 用它来判断一个文件是否「已经命名过」。
_NAMED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}_\S+")


def is_named(filename: str) -> bool:
    """文件名是否符合本工具的命名格式（即已命名过）。传入可含或不含扩展名。"""
    import os
    stem = os.path.splitext(os.path.basename(filename))[0]
    return bool(_NAMED_RE.match(stem))


def clean_field(text: str) -> str:
    """清洗单个维度：去非法字符/空格/标点，词间用下划线连接。"""
    if not text:
        return ""
    # 去掉 Windows 非法字符（被 _NONWORD_RE 覆盖，这里显式保险）
    for ch in config.WINDOWS_ILLEGAL_CHARS:
        text = text.replace(ch, " ")
    text = _NONWORD_RE.sub("_", text)
    text = _MULTI_US_RE.sub("_", text)
    return text.strip("_")


def build_stem(timestamp: str, tags: SceneTags) -> str:
    """生成文件名主体（不含扩展名），并控制总长不超过上限。"""
    parts = [clean_field(tags.subject_action), clean_field(tags.scene_env), clean_field(tags.mood)]
    parts = [p for p in parts if p]
    desc = "_".join(parts)

    if not desc:
        desc = "未识别"

    stem = f"{timestamp}_{desc}"
    if len(stem) > config.MAX_FILENAME_LENGTH:
        # 保留时间前缀完整，截断描述部分
        keep = config.MAX_FILENAME_LENGTH - len(timestamp) - 1
        if keep < 1:
            stem = timestamp[: config.MAX_FILENAME_LENGTH]
        else:
            stem = f"{timestamp}_{desc[:keep]}".rstrip("_")
    return stem
