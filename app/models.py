"""数据类型定义。这些类型在 engines / core / gui 之间传递，是模块解耦的契约。"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class SceneTags:
    """识别引擎对一段视频的结构化三维度描述。"""
    subject_action: str = ""   # 主体动作
    scene_env: str = ""        # 场景环境
    mood: str = ""             # 氛围调性
    is_self: bool = False      # 画面主要人物是否疑似「本人」（按相似度阈值判定）
    self_score: int = -1       # 与本人参考照的相似度 0-100；-1=未评估
    raw: str = ""              # 模型原始输出（存档/排查用）

    def is_empty(self) -> bool:
        return not (self.subject_action or self.scene_env or self.mood)


@dataclass
class RenameRecord:
    """单个文件的一次重命名记录，写入撤销日志。"""
    original_path: str      # 原文件完整路径
    original_name: str      # 原文件名（含扩展名）
    new_name: str           # 新文件名（含扩展名）
    new_path: str           # 新文件完整路径
    timestamp: str          # 拍摄时间字符串 YYYY-MM-DD_HHMM
    tags: SceneTags         # 模型识别结果
    error: Optional[str] = None  # 该文件处理失败时的错误信息
    skipped: bool = False        # 因「已命名」被跳过
    fingerprint: str = ""        # 内容指纹（用于已处理清单/撤销时同步）
    log_score: int = -1          # Log 可能性打分 0-100；-1=未评估（供 UI 展示/校准阈值）

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "RenameRecord":
        tags = SceneTags(**d.get("tags", {})) if isinstance(d.get("tags"), dict) else SceneTags()
        return cls(
            original_path=d["original_path"],
            original_name=d["original_name"],
            new_name=d["new_name"],
            new_path=d["new_path"],
            timestamp=d.get("timestamp", ""),
            tags=tags,
            error=d.get("error"),
            skipped=d.get("skipped", False),
            fingerprint=d.get("fingerprint", ""),
            log_score=d.get("log_score", -1),
        )


@dataclass
class Batch:
    """一批处理的撤销单元。"""
    batch_id: str                       # 批次 id（生成时间戳）
    folder: str                         # 处理的文件夹
    records: list[RenameRecord] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "batch_id": self.batch_id,
            "folder": self.folder,
            "records": [r.to_dict() for r in self.records],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Batch":
        return cls(
            batch_id=d["batch_id"],
            folder=d.get("folder", ""),
            records=[RenameRecord.from_dict(r) for r in d.get("records", [])],
        )
