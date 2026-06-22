"""所有识别后端共享的 prompt 与输出解析逻辑。

prompt 与三维度解析与后端无关（本地 Ollama / 云端 API 通用），集中在这里，
避免在每个引擎里重复，也保证不同后端行为一致。
"""
from __future__ import annotations

import re

from .. import config
from ..models import SceneTags

# 固定中文 prompt —— 严格三行输出
PROMPT = (
    "你是专业的视频素材标注助手。这几张图是从【同一段视频】里按时间顺序抽取的画面帧，"
    "请把它们当作一段连续素材来综合判断，不要分别描述每张图。\n"
    "用具体、凝练的中文关键词描述这段素材，严格按以下三个维度输出：\n\n"
    "【主体动作】画面里最重要的人/物，以及它在做什么。要具体：抓住可见的对象、姿态、动作、"
    "数量。例：女孩望向窗外、男人独自抽烟、海浪拍打礁石、一群鸟掠过、空椅子。"
    "如果确实是没有人物的纯空镜，就描述最主要的景物，不要写「无明显主体」这类空话。\n"
    "【场景环境】地点 + 光线 + 时段，尽量具体。例：室内窗边逆光、黄昏海边、雨夜街头、"
    "清晨树林、城市天台。不要写「时段感不明」「光线均匀」这类废话，拿不准就只写能确定的部分。\n"
    "【氛围调性】只能从下面 12 个固定标签里挑 1-2 个最贴近的，用顿号分隔，禁止自创新词：\n"
    "{moods}。\n\n"
    "要求：每个维度只给关键词或短词组，不要写完整句子，不要解释，不要标点堆砌。\n"
    "严格只输出下面三行，每行以对应标签加中文冒号开头：\n"
    "主体动作：xxx\n"
    "场景环境：xxx\n"
    "氛围调性：xxx"
).format(moods="、".join(config.MOOD_TAGS))

# 启用「本人识别」时，在画面帧之前会附带参考人物照片，并要求多输出一行身份判断。
_IDENTITY_PREFIX = (
    "注意：我在视频画面帧【之前】先给了你 {k} 张【参考人物照片】（同一个人）。"
    "这些参考照片【只用于身份比对，不要写进下面的三维度描述】。\n\n"
)
_IDENTITY_SUFFIX = (
    "\n\n完成上面三行后，再比较【视频画面】里的主要人物和【参考照片】是不是同一个人。"
    "此人可能化妆、换发型/造型，或对照片做过轻度修图——请主要依据"
    "五官比例、脸型与骨架来判断，不要因为妆容、发型、滤镜或角度差异就否定。"
    "单独输出第四行，给一个相似度分数（0-100 的整数，越大越像；同一个人通常 70 以上）：\n"
    "相似度：N"
)


_AUDIO_SUFFIX = (
    "\n\n另外：你还会收到这段视频的【音频片段】。请结合里面的人声、对话内容与环境声，"
    "辅助判断上面的主体动作、场景环境与氛围调性（音频仅作线索，输出格式不变）。"
)


def build_prompt(with_identity: bool = False, reference_count: int = 0,
                 with_audio: bool = False) -> str:
    """构造发给模型的中文 prompt。

    with_identity=True 时加入本人身份比对；with_audio=True 时加入音频辅助说明。
    """
    prompt = PROMPT
    if with_identity and reference_count > 0:
        prompt = _IDENTITY_PREFIX.format(k=reference_count) + prompt + _IDENTITY_SUFFIX
    if with_audio:
        prompt = prompt + _AUDIO_SUFFIX
    return prompt


def parse_scene_tags(text: str) -> SceneTags:
    """从模型输出里抽取三维度。允许中/英文冒号、缺行。"""
    tags = SceneTags(raw=(text or "").strip())
    patterns = {
        "subject_action": r"主体(?:与)?动作",
        "scene_env": r"场景环境",
        "mood": r"氛围调性",
    }
    for field_name, label in patterns.items():
        m = re.search(rf"{label}\s*[：:]\s*(.+)", text or "")
        if m:
            setattr(tags, field_name, m.group(1).strip())
    # 氛围只保留固定标签表里的词，过滤模型可能混入的杂质/自创词
    if tags.mood:
        picked = [t for t in config.MOOD_TAGS if t in tags.mood]
        if picked:
            tags.mood = "、".join(picked[:2])
    # 身份判断（启用本人识别时模型会多输出一行）
    body = text or ""
    ms = re.search(r"相似度\s*[：:]\s*(\d{1,3})", body)
    if ms:
        tags.self_score = max(0, min(100, int(ms.group(1))))
    else:
        # 兼容模型仍按「是否本人：是/否」回答的情况
        my = re.search(r"是否本人\s*[：:]\s*(是|否|yes|no|true|false)", body, re.IGNORECASE)
        if my:
            yes = my.group(1).strip().lower() in ("是", "yes", "true")
            tags.self_score = 85 if yes else 10
    return tags
