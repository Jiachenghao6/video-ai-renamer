"""批处理编排：把扫描/抽帧/识别/命名/重命名/历史/清单串起来。

这里只通过 engines.base.VisionEngine 抽象调用识别后端，
不关心具体是 Ollama 还是别的后端 —— 也不依赖任何 GUI 代码。
"""
from __future__ import annotations

import os
from typing import Callable, Optional

from . import audio as audio_mod
from . import frames as frames_mod
from . import metadata as metadata_mod
from . import naming as naming_mod
from . import renamer as renamer_mod
from . import history as history_mod
from .ledger import Ledger, fingerprint
from .ratelimit import RateLimiter
from .scanner import scan_videos_multi
from ..engines.base import VisionEngine
from ..models import Batch, RenameRecord, SceneTags

# 进度回调: (已完成数, 总数, 当前文件的记录)
ProgressCallback = Callable[[int, int, RenameRecord], None]
StopCheck = Callable[[], bool]


def process_one(path: str, engine: VisionEngine, frame_opts: dict | None = None,
                limiter: "RateLimiter | None" = None,
                should_stop: Optional[StopCheck] = None,
                reference: list[bytes] | None = None,
                self_tag: str = "",
                self_threshold: int = 60,
                extract_audio: bool = False) -> RenameRecord:
    """处理单个视频，返回重命名记录（失败时记录里带 error，不抛出）。"""
    frame_opts = frame_opts or {}
    original_name = os.path.basename(path)
    try:
        fp = fingerprint(path)
    except OSError:
        fp = ""
    try:
        dt = metadata_mod.get_capture_time(path)
        timestamp = metadata_mod.format_timestamp(dt)

        frame_bytes = frames_mod.extract_frames(path, **frame_opts)
        if not frame_bytes:
            return RenameRecord(
                original_path=path, original_name=original_name,
                new_name=original_name, new_path=path,
                timestamp=timestamp, tags=SceneTags(), fingerprint=fp,
                error="抽帧失败（视频可能损坏或编码不支持）",
            )

        audio_bytes = audio_mod.extract_audio_mp3(path) if extract_audio else None

        if limiter is not None:
            limiter.acquire(should_stop)  # 发请求前按 RPM 节流
        tags = engine.describe(frame_bytes, reference=reference, audio=audio_bytes)
        # 按相似度阈值判定是否本人（有参考照片时才判）
        if reference and tags.self_score >= 0:
            tags.is_self = tags.self_score >= self_threshold
        else:
            tags.is_self = False
        extra = self_tag if (tags.is_self and self_tag) else ""
        stem = naming_mod.build_stem(timestamp, tags, extra_tag=extra)
        new_path, new_name = renamer_mod.rename_file(path, stem)

        return RenameRecord(
            original_path=path, original_name=original_name,
            new_name=new_name, new_path=new_path,
            timestamp=timestamp, tags=tags, fingerprint=fp,
        )
    except Exception as e:  # noqa: BLE001 —— 单个文件失败不应中断整批
        return RenameRecord(
            original_path=path, original_name=original_name,
            new_name=original_name, new_path=path,
            timestamp="", tags=SceneTags(), fingerprint=fp, error=str(e),
        )


def run_batch(
    folders: list[str],
    engine: VisionEngine,
    recursive: bool = False,
    skip_named: bool = True,
    frame_opts: dict | None = None,
    rpm: int = 0,
    reference: list[bytes] | None = None,
    self_tag: str = "",
    self_threshold: int = 60,
    extract_audio: bool = False,
    progress_cb: Optional[ProgressCallback] = None,
    should_stop: Optional[StopCheck] = None,
) -> Batch:
    """处理一个或多个文件夹。模型在开头加载、结尾释放。

    Args:
        folders: 待处理的文件夹列表（合并去重后统一处理）。
        recursive: 是否递归子文件夹。
        skip_named: 是否跳过「已命名」文件（文件名格式 或 在已处理清单里）。
    Returns:
        Batch —— 含所有处理记录；若有实际改名会写入撤销历史并更新已处理清单。
    """
    if isinstance(folders, str):  # 容错：单字符串也接受
        folders = [folders]
    paths = scan_videos_multi(folders, recursive=recursive)
    ledger = Ledger()
    limiter = RateLimiter(rpm) if rpm and rpm > 0 else None
    batch = Batch(batch_id=history_mod.new_batch_id(), folder="；".join(folders))
    total = len(paths)
    if total == 0:
        return batch

    engine.warmup()  # 失败会抛出（如 Ollama 未启动 / 模型缺失），由上层提示
    try:
        for idx, path in enumerate(paths, start=1):
            if should_stop and should_stop():
                break

            if skip_named and ledger.is_processed(path):
                name = os.path.basename(path)
                record = RenameRecord(
                    original_path=path, original_name=name,
                    new_name=name, new_path=path,
                    timestamp="", tags=SceneTags(), skipped=True,
                )
            else:
                record = process_one(path, engine, frame_opts, limiter, should_stop,
                                     reference=reference, self_tag=self_tag,
                                     self_threshold=self_threshold,
                                     extract_audio=extract_audio)
                # 成功改名 → 记入已处理清单
                if not record.error and record.fingerprint:
                    ledger.mark(record.fingerprint, record.new_name)

            batch.records.append(record)
            if progress_cb:
                progress_cb(idx, total, record)
    finally:
        engine.release()  # 无论成功失败都释放显存

    ledger.save()
    # 有任何实际改名才落盘（供撤销）
    if any(r.new_path != r.original_path and not r.error and not r.skipped for r in batch.records):
        history_mod.save_batch(batch)

    return batch
