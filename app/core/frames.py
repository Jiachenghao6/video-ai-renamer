"""用 ffmpeg 从视频抽帧，返回 JPEG 字节（不落临时文件）。

两种模式：
  simple —— 在时间轴上均匀抽 N 帧。
  smart  —— 多抽候选帧，用 Pillow 按「清晰度 + 亮度」打分，剔除模糊/黑屏/过曝帧，
            再在时间轴上分段挑出最优且分散的 N 张，降低被烂帧带偏的概率。
"""
from __future__ import annotations

import io
import re
import subprocess

from .. import config
from .ffmpeg import get_ffmpeg_exe

# Windows 下隐藏子进程黑窗
_CREATE_NO_WINDOW = 0x08000000 if hasattr(subprocess, "STARTUPINFO") else 0

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")

try:
    from PIL import Image, ImageFilter, ImageOps, ImageStat  # noqa: F401
    _HAS_PIL = True
except ImportError:  # pragma: no cover
    _HAS_PIL = False

# 参考照片入库时的压缩目标：宽度足够保留人脸细节，体积远小于原图
REFERENCE_MAX_WIDTH = 1280
REFERENCE_QUALITY = 85


def _run(args: list[str], capture_stdout: bool) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW,
    )


def get_duration(path: str) -> float:
    """返回视频时长（秒）。读取失败返回 0。"""
    ffmpeg = get_ffmpeg_exe()
    proc = _run([ffmpeg, "-hide_banner", "-i", path], capture_stdout=False)
    stderr = proc.stderr.decode("utf-8", errors="ignore")
    m = _DURATION_RE.search(stderr)
    if not m:
        return 0.0
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


def _extract_at(path: str, seconds: float, max_width: int) -> bytes | None:
    """在指定秒数抽 1 帧，返回 JPEG 字节；失败返回 None。"""
    ffmpeg = get_ffmpeg_exe()
    vf = f"scale='min({max_width},iw)':-2"
    args = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-ss", f"{max(0.0, seconds):.3f}", "-i", path,
        "-frames:v", "1", "-vf", vf,
        "-q:v", "3", "-f", "image2", "-vcodec", "mjpeg", "pipe:1",
    ]
    proc = _run(args, capture_stdout=True)
    return proc.stdout or None


def encode_image_file(path: str, max_width: int | None = None) -> bytes | None:
    """把一张图片文件读出、等比缩放、编码成 JPEG 字节（用于本人参考照片）。"""
    if not _HAS_PIL:
        try:
            with open(path, "rb") as f:
                return f.read()  # 退化：直接读原图字节
        except OSError:
            return None
    max_width = max_width or config.FRAME_MAX_WIDTH
    try:
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)  # 按 EXIF 方向摆正，避免竖拍照片被横过来
        img = img.convert("RGB")
        if img.width > max_width:
            h = int(img.height * max_width / img.width)
            img = img.resize((max_width, h))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=88)
        return buf.getvalue()
    except Exception:  # noqa: BLE001
        return None


def compress_image_file(
    src: str,
    dst_dir: str,
    max_width: int = REFERENCE_MAX_WIDTH,
    quality: int = REFERENCE_QUALITY,
) -> str | None:
    """把一张图片压缩后存到 dst_dir，返回目标路径；失败返回 None。

    用于参考照片入库：等比缩放 + 重新编码成 JPEG，把动辄十兆的原图压到几百 KB，
    既省磁盘也避免后续读入时上下文过大。无 Pillow 时退化为直接拷贝原文件。
    """
    import os
    import shutil

    if not _HAS_PIL:
        try:
            dst = os.path.join(dst_dir, os.path.basename(src))
            shutil.copy2(src, dst)
            return dst
        except OSError:
            return None
    try:
        img = Image.open(src)
        img = ImageOps.exif_transpose(img)  # 按 EXIF 方向摆正
        img = img.convert("RGB")
        if img.width > max_width:
            h = int(img.height * max_width / img.width)
            img = img.resize((max_width, h))
        stem = os.path.splitext(os.path.basename(src))[0]
        dst = os.path.join(dst_dir, stem + ".jpg")
        # 避免重名覆盖
        i = 1
        while os.path.exists(dst):
            dst = os.path.join(dst_dir, f"{stem}_{i}.jpg")
            i += 1
        img.save(dst, "JPEG", quality=quality)
        return dst
    except Exception:  # noqa: BLE001
        return None


def _even_positions(n: int, lo: float, hi: float) -> list[float]:
    """在 [lo, hi] 上均匀取 n 个位置（百分比）。"""
    if n <= 1:
        return [(lo + hi) / 2]
    return [lo + (hi - lo) * i / (n - 1) for i in range(n)]


def _score_frame(data: bytes) -> float:
    """对一帧打分：清晰度（边缘强度）× 亮度合理度。越高越好。"""
    img = Image.open(io.BytesIO(data)).convert("L")
    brightness = ImageStat.Stat(img).mean[0]
    sharpness = ImageStat.Stat(img.filter(ImageFilter.FIND_EDGES)).stddev[0]
    # 近黑/近全白几乎无信息；偏暗/偏亮适度降权
    if brightness < 18 or brightness > 242:
        factor = 0.05
    elif brightness < 35 or brightness > 225:
        factor = 0.5
    else:
        factor = 1.0
    return sharpness * factor


def _ramp_up(x: float, lo: float, hi: float) -> float:
    """x ≤ lo 得 0，x ≥ hi 得 1，线性过渡。"""
    return max(0.0, min(1.0, (x - lo) / (hi - lo)))


def _ramp_dn(x: float, lo: float, hi: float) -> float:
    """x ≤ lo 得 1，x ≥ hi 得 0，线性过渡。"""
    return max(0.0, min(1.0, (hi - x) / (hi - lo)))


def _frame_log_score(data: bytes) -> float | None:
    """单帧的 Log 可能性打分 0-100；近黑/近白帧或解码失败返回 None（不参与）。

    7 个软指标加权（详见 config 里的 LOG_* 常量）+ 3 个否决封顶。
    全部统计量从两个直方图（luma + HSV 饱和度）派生，纯 Pillow、极快。
    """
    try:
        img = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception:  # noqa: BLE001
        return None
    lh = img.convert("L").histogram()[:256]
    sh = img.convert("HSV").histogram()[256:512]
    total = sum(lh) or 1

    mean = sum(i * c for i, c in enumerate(lh)) / total
    lo, hi = config.LOG_FRAME_MEAN_VALID
    if mean < lo or mean > hi:
        return None  # 近黑/近白帧无曲线信息

    var = sum(i * i * c for i, c in enumerate(lh)) / total - mean * mean
    contrast = max(0.0, var) ** 0.5
    # p1 黑位：累计到 1% 处的灰阶
    acc, p1 = 0, 0
    for level, cnt in enumerate(lh):
        acc += cnt
        if acc >= total * 0.01:
            p1 = level
            break
    deep_frac = sum(lh[:config.LOG_DEEP_BLACK_LEVEL]) / total
    clip_frac = sum(lh[config.LOG_CLIP_LEVEL:]) / total
    sat_mean = sum(i * c for i, c in enumerate(sh)) / total
    sat_hi_frac = sum(sh[config.LOG_SAT_HI_LEVEL:]) / total

    a, b, c2, d = config.LOG_MIDTONE_TRAPEZOID
    mid = _ramp_up(mean, a, b) if mean < b else _ramp_dn(mean, c2, d)

    subs = (
        _ramp_up(p1, *config.LOG_BLACK_FLOOR_RAMP),        # 黑位抬升
        _ramp_dn(deep_frac, *config.LOG_DEEP_FRAC_RAMP),   # 深黑像素≈0
        _ramp_dn(clip_frac, *config.LOG_CLIP_FRAC_RAMP),   # 无溢出高光
        _ramp_dn(sat_hi_frac, *config.LOG_SAT_HI_FRAC_RAMP),  # 无强饱和像素
        _ramp_dn(sat_mean, *config.LOG_SAT_MEAN_RAMP),     # 饱和度均值低
        _ramp_dn(contrast, *config.LOG_CONTRAST_RAMP),     # 对比度低
        mid,                                               # 中间调居中
    )
    score = 100.0 * sum(w * s for w, s in zip(config.LOG_WEIGHTS, subs))
    # 否决封顶：强反证不被加权平均稀释
    if deep_frac >= config.LOG_VETO_DEEP_FRAC:
        score = min(score, config.LOG_VETO_DEEP_CAP)
    if sat_hi_frac >= config.LOG_VETO_SAT_FRAC:
        score = min(score, config.LOG_VETO_SAT_CAP)
    if clip_frac >= config.LOG_VETO_CLIP_FRAC:
        score = min(score, config.LOG_VETO_CLIP_CAP)
    return score


def detect_log_score(frames: list[bytes]) -> float:
    """整段素材的 Log 可能性 0-100：帧分做鲁棒聚合（抗个别怪帧）。"""
    if not _HAS_PIL or not frames:
        return 0.0
    scores = sorted(s for s in (_frame_log_score(f) for f in frames) if s is not None)
    n = len(scores)
    if n == 0:
        return 0.0  # 全部近黑/近白 → 按夜景等处理，不判 Log
    if n >= 5:
        return sum(scores[1:-1]) / (n - 2)  # 去最高最低的截尾均值
    if n >= 3:
        return scores[n // 2] if n % 2 else (scores[n // 2 - 1] + scores[n // 2]) / 2
    return sum(scores) / n


def detect_log(frames: list[bytes], threshold: float | None = None) -> bool:
    """这段素材是否为 Log/flat：片分 ≥ 阈值。threshold 缺省取 config 默认。"""
    if not _HAS_PIL or not frames:
        return False
    t = threshold if threshold is not None else config.LOG_SCORE_THRESHOLD_DEFAULT
    return detect_log_score(frames) >= t


def _pick_best_spread(scored: list[tuple[float, bytes, float]], count: int) -> list[bytes]:
    """scored=(位置, 字节, 分数)。把候选按时间分成 count 段，每段取分数最高的一张。

    既保证时间上分散，又保证每段选的是最清晰的。返回按时间顺序排列的帧。
    """
    by_pos = sorted(scored, key=lambda s: s[0])
    n = len(by_pos)
    if n <= count:
        return [s[1] for s in by_pos]
    chosen: list[bytes] = []
    for i in range(count):
        group = by_pos[i * n // count:(i + 1) * n // count]
        if group:
            chosen.append(max(group, key=lambda s: s[2])[1])
    return chosen


def _extract_simple(path: str, duration: float, count: int, max_width: int) -> list[bytes]:
    frames = []
    for p in _even_positions(count, 0.15, 0.85):
        d = _extract_at(path, duration * p, max_width)
        if d:
            frames.append(d)
    return frames


def _extract_smart(path: str, duration: float, count: int, candidates: int, max_width: int) -> list[bytes]:
    # 候选帧覆盖 10%~90%，避开头尾
    cand: list[tuple[float, bytes]] = []
    for p in _even_positions(max(candidates, count), 0.1, 0.9):
        d = _extract_at(path, duration * p, max_width)
        if d:
            cand.append((p, d))
    if not cand:
        return []
    if not _HAS_PIL:
        # 没装 Pillow：退化为均匀挑 count 张（仍优于只抽固定几帧）
        return _pick_best_spread([(p, d, 0.0) for p, d in cand], count)
    scored = []
    for p, d in cand:
        try:
            scored.append((p, d, _score_frame(d)))
        except Exception:  # noqa: BLE001 —— 单帧解码失败给最低分
            scored.append((p, d, 0.0))
    return _pick_best_spread(scored, count)


def extract_frames(
    path: str,
    mode: str | None = None,
    count: int | None = None,
    candidates: int | None = None,
    max_width: int | None = None,
    auto: bool = False,
) -> list[bytes]:
    """抽取用于识别的帧。参数为 None 时取 config 默认值。

    auto=True 时按视频时长自动决定帧数（覆盖 count）。
    返回非空 JPEG 字节列表（按时间顺序），可能少于请求帧数（短视频/抽取失败）。
    """
    mode = mode or config.FRAME_MODE_DEFAULT
    count = count or config.FRAME_COUNT_DEFAULT
    candidates = candidates or config.FRAME_CANDIDATES_DEFAULT
    max_width = max_width or config.FRAME_MAX_WIDTH

    duration = get_duration(path)
    if auto and duration > 0:
        count = config.auto_frame_count(duration)
    if duration <= 0:
        # 拿不到时长：从固定秒数兜底抽 count 张
        frames = [_extract_at(path, 1.0 * (i + 1), max_width) for i in range(count)]
        frames = [f for f in frames if f]
        if not frames:
            d = _extract_at(path, 0.0, max_width)
            if d:
                frames.append(d)
        return frames

    if mode == "smart":
        return _extract_smart(path, duration, count, candidates, max_width)
    return _extract_simple(path, duration, count, max_width)
