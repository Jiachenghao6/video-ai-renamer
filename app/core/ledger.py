"""持久化「已处理」清单。

判断一个文件是否已命名采用「两者结合」：
  1) 文件名是否符合本工具格式（naming.is_named）；
  2) 文件是否在本清单里。

清单按「内容指纹」(文件大小 + 修改时间) 记录，重命名不改变这两者，
所以即使文件被改了名/移动到别处，仍能识别为已处理。
"""
from __future__ import annotations

import json
import os

from .. import config
from . import naming


def fingerprint(path: str) -> str:
    """文件指纹：大小_修改时间(取整)。重命名/移动不会改变它。"""
    st = os.stat(path)
    return f"{st.st_size}_{int(st.st_mtime)}"


class Ledger:
    """已处理清单（内存 + JSON 落盘）。"""

    def __init__(self, path: str | None = None):
        self.path = path or config.LEDGER_PATH
        self._data: dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self._data = json.load(f)
        except (OSError, json.JSONDecodeError):
            self._data = {}

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    # -- 查询 / 更新 ------------------------------------------------------
    def contains_fp(self, fp: str) -> bool:
        return fp in self._data

    def mark(self, fp: str, name: str) -> None:
        self._data[fp] = {"name": name}

    def remove(self, fp: str) -> None:
        self._data.pop(fp, None)

    def is_processed(self, path: str) -> bool:
        """文件名符合格式 或 在清单里 → 视为已命名。"""
        if naming.is_named(os.path.basename(path)):
            return True
        try:
            return self.contains_fp(fingerprint(path))
        except OSError:
            return False
