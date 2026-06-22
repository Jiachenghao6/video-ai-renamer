"""本地设置持久化：记住上次选的引擎/模型、各厂商 API Key、自定义接口地址、抽帧/速率等。

存到用户级目录（Windows: %APPDATA%\\VideoAutoRenamer\\settings.json），
独立于 history/ —— 即使清空处理历史，设置与 API Key 也不会丢。
注意：API Key 以明文保存在本地，仅供个人机器使用。
"""
from __future__ import annotations

import json
import os

from . import config


def _settings_dir() -> str:
    base = (
        os.environ.get("APPDATA")
        or os.environ.get("XDG_CONFIG_HOME")
        or os.path.join(os.path.expanduser("~"), ".config")
    )
    return os.path.join(base, "VideoAutoRenamer")


SETTINGS_PATH = os.path.join(_settings_dir(), "settings.json")

# 本人参考照片目录（在用户目录、项目之外，绝不进 git）
REFERENCE_DIR = os.path.join(_settings_dir(), "reference")
_IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def reference_dir() -> str:
    os.makedirs(REFERENCE_DIR, exist_ok=True)
    return REFERENCE_DIR


def list_reference_photos() -> list[str]:
    """返回参考照片完整路径列表。"""
    d = REFERENCE_DIR
    if not os.path.isdir(d):
        return []
    out = [os.path.join(d, n) for n in sorted(os.listdir(d))
           if n.lower().endswith(_IMG_EXTS)]
    return out


class Settings:
    def __init__(self, path: str | None = None):
        self.path = path or SETTINGS_PATH
        self.engine: str = config.ENGINE
        self.models: dict[str, str] = {}     # 每个引擎记住各自的模型选择
        self.api_keys: dict[str, str] = {}   # 每个引擎记住各自的 key
        self.custom_base_url: str = ""
        # 抽帧设置
        self.frame_mode: str = config.FRAME_MODE_DEFAULT
        self.frame_count: int = config.FRAME_COUNT_DEFAULT
        self.frame_candidates: int = config.FRAME_CANDIDATES_DEFAULT
        self.frame_max_width: int = config.FRAME_MAX_WIDTH
        self.frame_auto: bool = config.FRAME_AUTO_DEFAULT
        self.rpm: int = config.RPM_DEFAULT
        # 本人识别
        self.flag_self: bool = False
        self.self_tag: str = "hjc"
        self.self_threshold: int = config.SELF_THRESHOLD_DEFAULT
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        self.engine = d.get("engine", self.engine)
        self.models = dict(d.get("models", {}))
        self.api_keys = dict(d.get("api_keys", {}))
        self.custom_base_url = d.get("custom_base_url", "")
        self.frame_mode = d.get("frame_mode", self.frame_mode)
        self.frame_count = int(d.get("frame_count", self.frame_count))
        self.frame_candidates = int(d.get("frame_candidates", self.frame_candidates))
        self.frame_max_width = int(d.get("frame_max_width", self.frame_max_width))
        self.frame_auto = bool(d.get("frame_auto", self.frame_auto))
        self.rpm = int(d.get("rpm", self.rpm))
        self.flag_self = bool(d.get("flag_self", self.flag_self))
        self.self_tag = d.get("self_tag", self.self_tag)
        self.self_threshold = int(d.get("self_threshold", self.self_threshold))

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        d = {
            "engine": self.engine,
            "models": self.models,
            "api_keys": self.api_keys,
            "custom_base_url": self.custom_base_url,
            "frame_mode": self.frame_mode,
            "frame_count": self.frame_count,
            "frame_candidates": self.frame_candidates,
            "frame_max_width": self.frame_max_width,
            "frame_auto": self.frame_auto,
            "rpm": self.rpm,
            "flag_self": self.flag_self,
            "self_tag": self.self_tag,
            "self_threshold": self.self_threshold,
        }
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)

    # -- 便捷访问 --------------------------------------------------------
    def model_for(self, engine: str, default: str = "") -> str:
        return self.models.get(engine, default)

    def key_for(self, engine: str) -> str:
        return self.api_keys.get(engine, "")
