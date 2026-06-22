"""撤销历史：每批写一个 JSON，支持撤销最近一批，保留最近 N 批。"""
from __future__ import annotations

import glob
import json
import os
from datetime import datetime

from .. import config
from ..models import Batch


def _ensure_dir() -> str:
    os.makedirs(config.HISTORY_DIR, exist_ok=True)
    return config.HISTORY_DIR


def new_batch_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _batch_path(batch_id: str) -> str:
    return os.path.join(config.HISTORY_DIR, f"batch_{batch_id}.json")


def save_batch(batch: Batch) -> str:
    """把一批记录写入 JSON 并清理超出保留数的旧批。返回写入路径。"""
    _ensure_dir()
    path = _batch_path(batch.batch_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(batch.to_dict(), f, ensure_ascii=False, indent=2)
    _prune()
    return path


def _all_batch_files() -> list[str]:
    """所有批文件，按文件名（即时间）倒序，最新在前。"""
    _ensure_dir()
    files = glob.glob(os.path.join(config.HISTORY_DIR, "batch_*.json"))
    files.sort(reverse=True)
    return files


def _prune() -> None:
    files = _all_batch_files()
    for old in files[config.MAX_HISTORY_BATCHES:]:
        try:
            os.remove(old)
        except OSError:
            pass


def load_latest_batch() -> Batch | None:
    """读取最近一批；没有则返回 None。"""
    files = _all_batch_files()
    if not files:
        return None
    try:
        with open(files[0], "r", encoding="utf-8") as f:
            return Batch.from_dict(json.load(f))
    except (OSError, json.JSONDecodeError, KeyError):
        return None


def has_undoable_batch() -> bool:
    return bool(_all_batch_files())


def undo_latest_batch() -> tuple[int, int, list[str]]:
    """撤销最近一批：把文件名还原回原名。

    Returns:
        (成功数, 失败数, 错误信息列表)
    成功撤销后删除该批的 JSON，下次撤销将作用于更早一批。
    """
    files = _all_batch_files()
    if not files:
        return 0, 0, ["没有可撤销的批次"]

    latest_file = files[0]
    try:
        with open(latest_file, "r", encoding="utf-8") as f:
            batch = Batch.from_dict(json.load(f))
    except (OSError, json.JSONDecodeError, KeyError) as e:
        return 0, 0, [f"读取撤销记录失败：{e}"]

    from .ledger import Ledger  # 延迟导入，避免循环依赖
    ledger = Ledger()

    ok = 0
    fail = 0
    errors: list[str] = []
    for rec in batch.records:
        # 没有实际改名（出错/跳过/同名）的记录跳过
        if rec.error or rec.skipped or rec.new_path == rec.original_path:
            continue
        try:
            if not os.path.exists(rec.new_path):
                fail += 1
                errors.append(f"文件已不存在，跳过：{rec.new_name}")
                continue
            if os.path.exists(rec.original_path):
                fail += 1
                errors.append(f"原名已被占用，跳过：{rec.original_name}")
                continue
            os.rename(rec.new_path, rec.original_path)
            # 从已处理清单移除，使其重新变回「未命名」
            if rec.fingerprint:
                ledger.remove(rec.fingerprint)
            ok += 1
        except OSError as e:
            fail += 1
            errors.append(f"{rec.new_name} → {rec.original_name} 失败：{e}")

    ledger.save()

    # 撤销完成后移除该批记录（即使部分失败，也认为该批已处理过）
    try:
        os.remove(latest_file)
    except OSError:
        pass

    return ok, fail, errors
