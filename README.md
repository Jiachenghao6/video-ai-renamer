<div align="center">

<img src="assets/icon.png" width="96" alt="logo" />

# Video AI Renamer · 视频素材 AI 重命名工具

**English** | [中文](#中文)

A local-first desktop tool that watches no folders and runs on demand: drop your video clips in,
click once, and a vision model renames each file by what's actually on screen — for fast retrieval.

本地优先的桌面小工具：把视频素材丢进文件夹，点一下，AI 视觉模型按画面内容自动重命名，方便检索。

<img src="assets/screenshot.png" width="760" alt="screenshot" />

</div>

---

## English

### What it does

Point it at a folder of freshly imported clips → click **Start** → for each video it extracts a few
representative frames, sends them to a vision model, and renames the file as:

```
YYYY-MM-DD_HHMM_subject-action_scene_mood.mp4
e.g. 2026-06-21_1830_女孩望向窗外_室内逆光_孤独.mp4
```

Built for emotional/B-roll footage libraries where you later search by content.

### Features

- **Local or cloud** recognition — local [Ollama](https://ollama.com) (free, offline) or cloud APIs
  (Gemini / OpenAI / Qwen-VL / GLM-4V / Kimi / any OpenAI-compatible endpoint). Pluggable by design.
- **Live model list** — click ↻ to pull the models your account/host can actually use right now.
- **Smart frame selection** — over-samples candidate frames, drops blurry/black/over-exposed ones
  (via brightness + edge sharpness scoring), keeps the sharpest, well-spread N. Or simple even sampling.
- **Adaptive frame count** — optionally scale frame count to clip duration.
- **Recursive** subfolder processing; renames in place.
- **Already-named tracking** — skips files already in the naming format or in the processed ledger.
- **Flag yourself** — optionally add reference photos of yourself; clips where you appear get a
  tag (e.g. `_hjc`) plus the match score in the list. An **adjustable similarity threshold**
  (lower = more tolerant of makeup / restyling / light retouching) controls sensitivity.
  Photos stay in `%APPDATA%`, never committed. (VLM matching is approximate — a heads-up, not access control.)
- **One-click undo** of the last batch (keeps the last 10 batches).
- **Rate limiting (RPM)** + **automatic retry** with exponential backoff (honors `Retry-After`) so
  cloud free tiers don't get rate-limited.
- **Auto-saved settings** — engine, model, API keys, all parameters persist on change.
- Minimalist macOS-style UI; frameless window with a tray-free, console-free launcher.

### Requirements

- Python 3.10+
- For **local** mode: [Ollama](https://ollama.com) + a vision model, e.g. `ollama pull qwen2.5vl:7b`
- For **cloud** mode: an API key for your chosen provider
- ffmpeg is **not** required separately — bundled via `imageio-ffmpeg` (system ffmpeg used if present)

### Install

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

### Run

- Double-click `启动.vbs` (silent, no console), or create desktop/Start-menu shortcuts with
  `powershell -ExecutionPolicy Bypass -File scripts\create_shortcuts.ps1`, or run:

```bash
python -m app.main
```

CLI preview (no GUI, prints proposed names without renaming):

```bash
python -m scripts.smoke_test "D:\footage\inbox"
python -m scripts.smoke_test "D:\footage\inbox" --recursive --rename
python -m scripts.smoke_test "D:\footage\inbox" --engine gemini --model gemini-3.1-flash-lite --key YOUR_KEY
```

### Recognition engines

| Engine | Notes |
|---|---|
| Local Ollama | Free, fully offline, no upload |
| Gemini (Google) | Cheap & fast; generous free tier |
| ChatGPT (OpenAI) | `gpt-4o-mini` cheap, `gpt-4o` higher quality |
| Qwen-VL (Alibaba) | Strongest Chinese understanding, very cheap |
| GLM-4V (Zhipu) | Has a free `glm-4v-flash` tier |
| Kimi (Moonshot) | Good Chinese |
| Custom OpenAI-compatible | Paste any base URL (Doubao / MiniMax / …) |

> ⚠️ Cloud engines upload the extracted frames (and, if "flag yourself" is on, your reference photos)
> to the provider. API keys live in plaintext at `%APPDATA%\VideoAutoRenamer\settings.json`; reference
> photos live in `%APPDATA%\VideoAutoRenamer\reference\`. All of it stays on your machine and is
> git-ignored — never committed. Use local Ollama if you want zero upload.

### Architecture / extending

`app/engines/` is decoupled behind a `VisionEngine` interface (`describe(frames) -> SceneTags`).
The rest of the app never touches a specific backend. Add a provider by adding one entry to
`ENGINE_SPECS` in `app/config.py` — registry and UI pick it up automatically.

```
app/
  engines/   pluggable recognition backends (base / ollama / openai_compat / registry / prompt)
  core/      scan · frames · metadata · naming · renamer · history · ledger · ratelimit · processor
  gui/       PySide6 window · theme · chrome · worker
  config.py  all tunables (models, frame params, mood tags, rate limits …)
```

### License

[MIT](LICENSE)

---

## 中文

### 这是什么

选中刚导入素材的文件夹 → 点「开始处理」→ 工具给每段视频抽取几张代表性画面，交给视觉模型识别，
然后按下面格式重命名：

```
YYYY-MM-DD_HHMM_主体动作_场景环境_氛围调性.mp4
例：2026-06-21_1830_女孩望向窗外_室内逆光_孤独.mp4
```

为情绪片 / 空镜素材库设计，方便日后按内容检索。

### 功能

- **本地或云端**识别 —— 本地 [Ollama](https://ollama.com)（免费、离线），或云端 API
  （Gemini / OpenAI / 通义千问 / 智谱 GLM-4V / Kimi / 任意 OpenAI 兼容端点）。引擎可插拔。
- **实时模型列表** —— 点 ↻ 拉取你账号/本机当前真正可用的模型。
- **智能选帧** —— 多抽候选帧，按亮度+边缘清晰度打分，剔除模糊/黑屏/过曝帧，挑最清晰且分散的 N 张；也可简单均匀抽帧。
- **抽帧数按时长自动** —— 短片少抽、长片多抽（可选）。
- **递归**处理子文件夹，就地重命名。
- **已命名追踪** —— 跳过已是命名格式、或已处理过的文件。
- **本人识别** —— 可添加本人参考照片；识别到你出现的片段会在文件名加标记（如 `_hjc`）并显示相似度。
  **相似阈值可调**（调低更宽松，容忍化妆/换造型/轻度修图）。照片只存 `%APPDATA%`、**绝不进 git**。
  （基于视觉模型的比对是近似的，适合提醒、不适合当门禁。）
- **一键撤销**上一批（保留最近 10 批）。
- **速率限制（RPM）** + **自动重试**（指数退避，尊重 `Retry-After`），云端免费层不易被限流。
- **设置改即存** —— 引擎、模型、API Key、各参数一改动就保存。
- 极简 macOS 风界面；无边框窗口，启动无控制台黑窗。

### 环境要求

- Python 3.10+
- **本地模式**：装 [Ollama](https://ollama.com) + 视觉模型，如 `ollama pull qwen2.5vl:7b`
- **云端模式**：所选服务商的 API Key
- 无需单独装 ffmpeg —— 已通过 `imageio-ffmpeg` 内置（系统有 ffmpeg 则优先用）

### 安装

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 运行

- 双击 `启动.vbs`（静默、无黑窗）；或用
  `powershell -ExecutionPolicy Bypass -File scripts\create_shortcuts.ps1` 创建桌面/开始菜单快捷方式；或：

```bash
python -m app.main
```

命令行预览（不开界面，只打印建议命名、默认不改名）：

```bash
python -m scripts.smoke_test "D:\素材\待处理"
python -m scripts.smoke_test "D:\素材\待处理" --recursive --rename
python -m scripts.smoke_test "D:\素材\待处理" --engine gemini --model gemini-3.1-flash-lite --key 你的KEY
```

### 识别引擎

| 引擎 | 说明 |
|---|---|
| 本地 Ollama | 免费、全离线、不上传 |
| Gemini（Google） | 便宜快、免费额度大 |
| ChatGPT（OpenAI） | `gpt-4o-mini` 便宜，`gpt-4o` 质量高 |
| 通义千问 Qwen-VL（阿里） | 中文理解最强、很便宜 |
| 智谱 GLM-4V | 有免费档 `glm-4v-flash` |
| Kimi（Moonshot） | 中文好 |
| 自定义 OpenAI 兼容 | 填任意 base URL（豆包 / MiniMax …） |

> ⚠️ 云端引擎会把抽出的画面帧（若开启「本人识别」，还包括你的参考照片）上传给服务商。
> API Key 明文存于 `%APPDATA%\VideoAutoRenamer\settings.json`，参考照片存于
> `%APPDATA%\VideoAutoRenamer\reference\`。这些都只在本机、且已被 git 忽略，**绝不进仓库**。
> 想零上传就用本地 Ollama。

### 架构 / 扩展

`app/engines/` 通过 `VisionEngine` 抽象解耦（`describe(frames) -> SceneTags`），
主程序不接触任何具体后端。新增厂商只需在 `app/config.py` 的 `ENGINE_SPECS` 加一条，registry 和界面自动识别。

```
app/
  engines/   可插拔识别后端（base / ollama / openai_compat / registry / prompt）
  core/      扫描 · 抽帧 · 元数据 · 命名 · 重命名 · 历史 · 清单 · 限速 · 编排
  gui/       PySide6 窗口 · 主题 · 外壳 · 后台线程
  config.py  全部可调项（模型、抽帧参数、氛围标签、速率…）
```

### 协议

[MIT](LICENSE)
