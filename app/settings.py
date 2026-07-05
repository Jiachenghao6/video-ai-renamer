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
        # 每个引擎可保存多个命名的 API Key：{engine: [{"name","key"}, ...]}
        self.api_keys: dict[str, list[dict]] = {}
        self.active_key: dict[str, int] = {}  # 每个引擎当前选中的 key 下标
        self.auto_route: bool = config.AUTO_ROUTE_DEFAULT  # 限额时自动切换 key
        self.custom_base_url: str = ""
        # 抽帧设置
        self.frame_mode: str = config.FRAME_MODE_DEFAULT
        self.frame_count: int = config.FRAME_COUNT_DEFAULT
        self.frame_candidates: int = config.FRAME_CANDIDATES_DEFAULT
        self.frame_max_width: int = config.FRAME_MAX_WIDTH
        self.frame_auto: bool = config.FRAME_AUTO_DEFAULT
        self.extract_audio: bool = config.EXTRACT_AUDIO_DEFAULT
        self.detect_log: bool = config.DETECT_LOG_DEFAULT
        self.log_threshold: int = config.LOG_SCORE_THRESHOLD_DEFAULT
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
        self.api_keys = _migrate_api_keys(d.get("api_keys", {}))
        self.active_key = {k: int(v) for k, v in dict(d.get("active_key", {})).items()}
        self.auto_route = bool(d.get("auto_route", self.auto_route))
        self.custom_base_url = d.get("custom_base_url", "")
        self.frame_mode = d.get("frame_mode", self.frame_mode)
        self.frame_count = int(d.get("frame_count", self.frame_count))
        self.frame_candidates = int(d.get("frame_candidates", self.frame_candidates))
        self.frame_max_width = int(d.get("frame_max_width", self.frame_max_width))
        self.frame_auto = bool(d.get("frame_auto", self.frame_auto))
        self.extract_audio = bool(d.get("extract_audio", self.extract_audio))
        self.detect_log = bool(d.get("detect_log", self.detect_log))
        self.log_threshold = int(d.get("log_threshold", self.log_threshold))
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
            "active_key": self.active_key,
            "auto_route": self.auto_route,
            "custom_base_url": self.custom_base_url,
            "frame_mode": self.frame_mode,
            "frame_count": self.frame_count,
            "frame_candidates": self.frame_candidates,
            "frame_max_width": self.frame_max_width,
            "frame_auto": self.frame_auto,
            "extract_audio": self.extract_audio,
            "detect_log": self.detect_log,
            "log_threshold": self.log_threshold,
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

    def keys_for(self, engine: str) -> list[dict]:
        """返回该引擎保存的所有命名 key（[{"name","key"}, ...]）。"""
        return self.api_keys.setdefault(engine, [])

    def active_index(self, engine: str) -> int:
        """当前选中的 key 下标（越界时夹到合法范围）。"""
        lst = self.api_keys.get(engine) or []
        if not lst:
            return 0
        return max(0, min(self.active_key.get(engine, 0), len(lst) - 1))

    def ordered_keys(self, engine: str) -> list[str]:
        """用于自动路由的 key 列表：当前选中的排第一，其余按原顺序跟随，去空去重。"""
        lst = self.api_keys.get(engine) or []
        if not lst:
            return []
        ai = self.active_index(engine)
        rotated = lst[ai:] + lst[:ai]
        out: list[str] = []
        for item in rotated:
            k = (item.get("key") or "").strip()
            if k and k not in out:
                out.append(k)
        return out


def _migrate_api_keys(raw) -> dict[str, list[dict]]:
    """把磁盘上的 api_keys 归一化成 {engine: [{"name","key"}, ...]}。

    兼容旧格式（每个引擎只存一个字符串 key），也容错 list 里混入纯字符串。
    """
    out: dict[str, list[dict]] = {}
    if not isinstance(raw, dict):
        return out
    for engine, val in raw.items():
        items: list[dict] = []
        if isinstance(val, str):
            if val.strip():
                items.append({"name": "默认", "key": val.strip()})
        elif isinstance(val, list):
            for it in val:
                if isinstance(it, dict) and (it.get("key") or "").strip():
                    items.append({
                        "name": str(it.get("name") or "").strip(),
                        "key": str(it.get("key") or "").strip(),
                    })
                elif isinstance(it, str) and it.strip():
                    items.append({"name": "", "key": it.strip()})
        out[engine] = items
    return out
