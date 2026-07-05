"""全局配置。可调参数集中放这里，方便后期扩展。"""
from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# 识别引擎
# ---------------------------------------------------------------------------
# 默认选中的引擎（会被本地保存的设置覆盖）。
ENGINE = "local_ollama"

# Ollama 相关
OLLAMA_MODEL = "qwen2.5vl:7b"
OLLAMA_HOST = os.environ.get("OLLAMA_HOST")  # None 时用 ollama 默认 (127.0.0.1:11434)
# 处理过程中模型在显存里保留多久；release() 时会用 0 立即卸载。
OLLAMA_KEEP_ALIVE = "5m"
OLLAMA_TIMEOUT = 180  # 单次识别超时（秒）
API_TIMEOUT = 120     # 云端 API 单次识别超时（秒）

# 速率限制：每分钟最多发多少次识别请求。0 = 不限制（本地用）。
# Gemini 等云端免费层有 RPM 上限（如 3.1 Flash Lite 约 15 RPM），建议设比上限略低（如 14）。
RPM_DEFAULT = 0
RPM_RANGE = (0, 600)

# 云端 API 自动重试（限流 429 / 服务端 5xx / 网络错误）
API_MAX_RETRIES = 4
API_RETRY_BASE = 2.0   # 指数退避基数（秒）
API_RETRY_CAP = 20.0   # 单次最长等待（秒）

# 多 API Key 自动路由：某个 key 触发 429（限额/限速）时自动切到下一个；
# 所有 key 都 429 则整体冷却后再从头试，最多重试这么多轮，仍不行才报错。
AUTO_ROUTE_DEFAULT = True
KEY_ROUTE_MAX_PASSES = 3

# 本地 Ollama 模型预置（可在界面里自行输入其它）。
# 适配 RTX 4060 Ti 16GB：7b/12b 类可全显存；32b 会溢出到内存、变慢。
OLLAMA_MODEL_PRESETS = (
    "qwen2.5vl:7b", "gemma3:12b", "minicpm-v", "qwen2.5vl:32b", "llama3.2-vision",
)

# ---------------------------------------------------------------------------
# 引擎规格表
# ---------------------------------------------------------------------------
# 每个识别引擎的元信息。新增一个云端厂商：在这里加一条即可，registry 和 UI 自动识别。
#   kind          : "ollama" | "openai_compat"
#   base_url      : openai_compat 的接口根地址
#   models        : 模型预置（UI 下拉，可自行输入覆盖）
#   needs_key     : 是否需要 API Key
#   needs_base_url: 是否需要用户填接口地址（自定义端点用）
ENGINE_SPECS = {
    "local_ollama": {
        "name": "本地 Ollama（全本地免费）",
        "kind": "ollama",
        "models": list(OLLAMA_MODEL_PRESETS),
        "needs_key": False,
        "needs_base_url": False,
    },
    "gemini": {
        "name": "Gemini（Google）",
        "kind": "openai_compat",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        # 仅为回退默认值；点「刷新」可从官方接口拉取你账号当前可用的真实列表
        "models": [
            "gemini-3.1-flash-lite", "gemini-3.1-flash", "gemini-3.5-flash",
            "gemini-3.1-pro", "gemini-2.5-flash",
        ],
        "needs_key": True,
        "needs_base_url": False,
    },
    "openai": {
        "name": "ChatGPT（OpenAI）",
        "kind": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
        "needs_key": True,
        "needs_base_url": False,
    },
    "qwen": {
        "name": "通义千问 Qwen-VL（阿里·中文强）",
        "kind": "openai_compat",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-vl-max", "qwen-vl-plus", "qwen2.5-vl-72b-instruct"],
        "needs_key": True,
        "needs_base_url": False,
    },
    "zhipu": {
        "name": "智谱 GLM-4V（有免费档 flash）",
        "kind": "openai_compat",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": ["glm-4v-flash", "glm-4v-plus", "glm-4v"],
        "needs_key": True,
        "needs_base_url": False,
    },
    "moonshot": {
        "name": "Kimi 视觉（Moonshot）",
        "kind": "openai_compat",
        "base_url": "https://api.moonshot.cn/v1",
        "models": ["moonshot-v1-8k-vision-preview", "moonshot-v1-32k-vision-preview"],
        "needs_key": True,
        "needs_base_url": False,
    },
    "custom_openai": {
        "name": "自定义 OpenAI 兼容端点（豆包/MiniMax 等）",
        "kind": "openai_compat",
        "base_url": "",
        "models": [],
        "needs_key": True,
        "needs_base_url": True,
    },
}

# ---------------------------------------------------------------------------
# 抽帧
# ---------------------------------------------------------------------------
# 模式：
#   simple —— 在时间轴上均匀抽 N 帧（快，适合单镜头）
#   smart  —— 多抽候选帧，按清晰度/亮度打分，剔除模糊/黑/过曝帧，再挑最优且分散的 N 张
FRAME_MODE_DEFAULT = "smart"
FRAME_COUNT_DEFAULT = 4         # 最终发给模型的帧数
FRAME_CANDIDATES_DEFAULT = 9    # smart 模式抽取的候选帧数（从中挑 N 张）
FRAME_MAX_WIDTH = 896           # 抽出的帧最大宽度（等比缩放）；越大越清晰但越慢
FRAME_AUTO_DEFAULT = False      # 是否按视频时长自动决定帧数

# UI 参数范围
FRAME_COUNT_RANGE = (1, 8)
FRAME_CANDIDATES_RANGE = (4, 24)
FRAME_WIDTH_RANGE = (384, 1536)

# 本人识别：相似度 ≥ 阈值才算「本人」。调低更宽松（化妆/换造型也算），调高更严格。
SELF_THRESHOLD_DEFAULT = 60
SELF_THRESHOLD_RANGE = (0, 100)

# ---------------------------------------------------------------------------
# Log / flat 画面检测（视觉启发式，加权打分制 0-100）
# ---------------------------------------------------------------------------
# 两个物理事实做主判据：
#   1. Log 曲线抬升一切 → 真 Log 几乎没有深黑像素，p1 黑位 ~24+；夜景/逆光必有真深黑。
#   2. Log 压缩两端和色度 → 真 Log 几乎没有溢出高光和强饱和像素；雾天常有。
# 7 个软指标（线性 ramp → 0-1 子分）加权合成帧分，3 个否决封顶防强反证被稀释。
DETECT_LOG_DEFAULT = False      # 是否检测 Log 画面并在文件名加标记（默认关，opt-in）
LOG_TAG = "log"                 # 检测到 Log 时追加到文件名末尾的标记
LOG_SCORE_THRESHOLD_DEFAULT = 60  # 片分 ≥ 此值判为 Log；调低抓漏判、调高防误判
LOG_SCORE_RANGE = (0, 100)

LOG_BLACK_FLOOR_RAMP = (12, 24)    # p1 黑位抬升 ramp（起点, 满分）；F-Log/OPPO Log 黑位 ~24-40
LOG_DEEP_BLACK_LEVEL = 16          # 「深黑」像素的灰阶上限
LOG_DEEP_FRAC_RAMP = (0.002, 0.03) # 深黑占比 ramp（满分, 零分）；真 Log ≈ 0
LOG_CLIP_LEVEL = 250               # 「溢出高光」灰阶下限
LOG_CLIP_FRAC_RAMP = (0.003, 0.04)
LOG_SAT_HI_LEVEL = 110             # 「强饱和」像素的 S 下限
LOG_SAT_HI_FRAC_RAMP = (0.02, 0.15)
LOG_SAT_MEAN_RAMP = (35, 80)       # 放宽：晴天 Log sat~52 仍得 ~0.6
LOG_CONTRAST_RAMP = (34, 58)       # 放宽：晴天 Log ~45 仍得 ~0.55
LOG_MIDTONE_TRAPEZOID = (45, 80, 150, 200)  # 均亮度梯形：Log 中灰落在 ~100-130
# 权重顺序：黑位 / 深黑 / 溢出 / 强饱和 / 饱和均值 / 对比度 / 中间调
LOG_WEIGHTS = (0.26, 0.22, 0.10, 0.14, 0.12, 0.10, 0.06)
# 否决封顶：强反证直接把帧分压下去
LOG_VETO_DEEP_FRAC, LOG_VETO_DEEP_CAP = 0.06, 25   # 有真深黑 → 物理上不可能是 Log
LOG_VETO_SAT_FRAC, LOG_VETO_SAT_CAP = 0.20, 30     # 大量强饱和 → 雾天带彩色主体
LOG_VETO_CLIP_FRAC, LOG_VETO_CLIP_CAP = 0.06, 40   # 高光硬溢出 → Rec709 晴天/逆光
LOG_FRAME_MEAN_VALID = (30, 225)   # 帧均亮度在此区间外不参与打分（近黑/近白无曲线信息）

# ---------------------------------------------------------------------------
# 抽音（混合识别：把视频音轨抽成极低码率 MP3，连同画面帧一起发给云端多模态模型）
# ---------------------------------------------------------------------------
EXTRACT_AUDIO_DEFAULT = False   # 是否附带音频识别（默认关，opt-in；仅云端模型有效）
AUDIO_BITRATE = "16k"           # MP3 码率：够听清人声、体积极小
AUDIO_SAMPLE_RATE = 16000       # 采样率 16kHz（人声足够）
AUDIO_CHANNELS = 1              # 单声道
AUDIO_MAX_SECONDS = 300         # 只抽前 N 秒（音频按时长计 token，截断控制长视频成本）


def auto_frame_count(duration_sec: float) -> int:
    """按视频时长自动决定抽帧数：短片少抽、长片多抽。"""
    d = duration_sec
    if d <= 0:
        return FRAME_COUNT_DEFAULT
    if d < 4:
        return 2
    if d < 10:
        return 3
    if d < 25:
        return 4
    if d < 60:
        return 5
    if d < 150:
        return 6
    return 8

# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------
VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".m4v", ".wmv", ".flv", ".webm")
RECURSIVE_DEFAULT = False   # 默认是否递归处理子文件夹
SKIP_NAMED_DEFAULT = True   # 默认是否跳过已命名过的文件

# ---------------------------------------------------------------------------
# 文件名
# ---------------------------------------------------------------------------
MAX_FILENAME_LENGTH = 60  # 不含扩展名的总长上限（字符数）
WINDOWS_ILLEGAL_CHARS = r'\/:*?"<>|'

# ---------------------------------------------------------------------------
# 氛围标签（固定表，后期可扩充）
# ---------------------------------------------------------------------------
MOOD_TAGS = (
    "孤独", "宁静", "治愈", "压抑", "温暖", "清冷",
    "空旷", "怀旧", "希望", "迷茫", "躁动", "释然",
)

# ---------------------------------------------------------------------------
# 撤销历史 & 已处理清单
# ---------------------------------------------------------------------------
HISTORY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "history")
MAX_HISTORY_BATCHES = 10
# 持久化「已处理」清单文件（与文件名格式识别一起判定是否已命名）
LEDGER_PATH = os.path.join(HISTORY_DIR, "processed_ledger.json")
