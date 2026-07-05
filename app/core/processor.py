"""批处理编排：把扫描/抽帧/识别/命名/重命名/历史/清单串起来。

这里只通过 engines.base.VisionEngine 抽象调用识别后端，
不关心具体是 Ollama 还是别的后端 —— 也不依赖任何 GUI 代码。
"""
from __future__ import annotations

import os
from typing import Callable, Optional

from .. import config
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
                extract_audio: bool = False,
                detect_log: bool = False,
                log_threshold: int = config.LOG_SCORE_THRESHOLD_DEFAULT) -> RenameRecord:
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
        extra_tags: list[str] = []
        if tags.is_self and self_tag:
            extra_tags.append(self_tag)
        if detect_log and frames_mod.detect_log(frame_bytes, threshold=log_threshold):
            extra_tags.append(config.LOG_TAG)
        stem = naming_mod.build_stem(timestamp, tags, extra_tags=extra_tags)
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
    detect_log: bool = False,
    log_threshold: int = config.LOG_SCORE_THRESHOLD_DEFAULT,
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
                                     extract_audio=extract_audio,
                                     detect_log=detect_log,
                                     log_threshold=log_threshold)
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


# 只扫描 Log 用的轻量抽帧：打分聚合用 5 帧更稳（截尾均值），简单均匀抽帧即可，够快。
_LOG_SCAN_FRAME_OPTS = {"mode": "simple", "count": 5}


def run_log_scan(
    folders: list[str],
    recursive: bool = False,
    frame_opts: dict | None = None,
    log_threshold: int = config.LOG_SCORE_THRESHOLD_DEFAULT,
    progress_cb: Optional[ProgressCallback] = None,
    should_stop: Optional[StopCheck] = None,
) -> Batch:
    """只检测 Log 并给文件名加 _log 标记——纯本地、不调用 AI。

    遍历所有文件（含已命名的）：是 Log 就在文件名末尾追加 _log（已带则跳过），
    不是 Log 就不动。可撤销。用于给已经命名过的素材补 Log 标记。
    """
    if isinstance(folders, str):
        folders = [folders]
    max_width = (frame_opts or {}).get("max_width")
    opts = dict(_LOG_SCAN_FRAME_OPTS)
    if max_width:
        opts["max_width"] = max_width

    paths = scan_videos_multi(folders, recursive=recursive)
    ledger = Ledger()
    batch = Batch(batch_id=history_mod.new_batch_id(), folder="；".join(folders))
    total = len(paths)
    if total == 0:
        return batch

    for idx, path in enumerate(paths, start=1):
        if should_stop and should_stop():
            break
        name = os.path.basename(path)
        stem = os.path.splitext(name)[0]
        try:
            fp = fingerprint(path)
        except OSError:
            fp = ""

        # 已带 _log → 幂等跳过
        if naming_mod.has_log_suffix(stem):
            record = RenameRecord(
                original_path=path, original_name=name, new_name=name, new_path=path,
                timestamp="", tags=SceneTags(), fingerprint=fp, skipped=True,
            )
        else:
            try:
                frame_bytes = frames_mod.extract_frames(path, **opts)
                if not frame_bytes:
                    record = RenameRecord(
                        original_path=path, original_name=name, new_name=name, new_path=path,
                        timestamp="", tags=SceneTags(), fingerprint=fp,
                        error="抽帧失败（视频可能损坏或编码不支持）",
                    )
                else:
                    score = int(round(frames_mod.detect_log_score(frame_bytes)))
                    if score >= log_threshold:
                        new_path, new_name = renamer_mod.rename_file(path, naming_mod.add_log_suffix(stem))
                        # 已在清单里的文件（已命名过）→ 更新其名字；未命名文件不新增入册，
                        # 好让「开始处理」以后仍能对它做正常 AI 命名。
                        if fp and ledger.contains_fp(fp):
                            ledger.mark(fp, new_name)
                        record = RenameRecord(
                            original_path=path, original_name=name,
                            new_name=new_name, new_path=new_path,
                            timestamp="", tags=SceneTags(), fingerprint=fp,
                            log_score=score,
                        )
                    else:
                        record = RenameRecord(
                            original_path=path, original_name=name, new_name=name, new_path=path,
                            timestamp="", tags=SceneTags(), fingerprint=fp, skipped=True,
                            log_score=score,
                        )
            except Exception as e:  # noqa: BLE001 —— 单个文件失败不中断整批
                record = RenameRecord(
                    original_path=path, original_name=name, new_name=name, new_path=path,
                    timestamp="", tags=SceneTags(), fingerprint=fp, error=str(e),
                )

        batch.records.append(record)
        if progress_cb:
            progress_cb(idx, total, record)

    ledger.save()
    if any(r.new_path != r.original_path and not r.error and not r.skipped for r in batch.records):
        history_mod.save_batch(batch)
    return batch
