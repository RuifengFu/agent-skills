---
name: bilibili-to-text
description: B站视频下载 + 字幕/音频转文本。支持提取B站自带字幕，无字幕时用 faster-whisper 做 ASR 转写。M4 Mac + uv 环境。
tools:
  - terminal
  - file
---

# B站视频 → 文本

将 B 站视频的音频/字幕提取为纯文本。

## 前置依赖

- `yt-dlp`（已安装）
- `ffmpeg`（已安装）
- `uv`（已安装）
- Python venv 在 `~/.hermes/skills/bilibili-to-text/.venv`

## 首次使用 - 初始化环境

```bash
cd ~/.hermes/skills/media/bilibili-to-text
uv venv
# 关键：必须指定 --python 指向新创建的 .venv，否则 uv pip 会装到 hermes 自己的 venv
uv pip install --python .venv/bin/python faster-whisper
```

初始化只需一次。

**陷阱：** `uv pip install` 不加 `--python .venv/bin/python` 时，会安装到 hermes agent 自己的 Python 3.11 venv，导致 `ModuleNotFoundError`。

## 使用流程

### 1. 下载音频 + 尝试提取字幕

B站字幕需要登录才能提取。不登录时 yt-dlp 会报 `Subtitles are only available when logged in`，此时只能走 Whisper 转写。

```bash
# 输出目录默认 ~/Downloads/bilibili/
OUTPUT_DIR=~/Downloads/bilibili
mkdir -p "$OUTPUT_DIR"

# 方案A：尝试用浏览器 cookie 提取字幕（需要 Chrome 已登录 B站）
yt-dlp \
  --paths "$OUTPUT_DIR" \
  -f "bestaudio[ext=m4a]/bestaudio" \
  --write-subs --write-auto-subs --sub-langs "zh.*,en.*" --sub-format json3/srt/best \
  -o "%(title)s.%(ext)s" \
  --cookies-from-browser chrome \
  "<BV号或链接>"

# 方案B：cookie 提取超时时，只下载音频，后续走 Whisper
yt-dlp \
  --paths "$OUTPUT_DIR" \
  -f "bestaudio[ext=m4a]/bestaudio" \
  -o "%(title)s.%(ext)s" \
  "<BV号或链接>"
```

### 2. 检查字幕是否提取成功

在输出目录中查找 `.srt`、`.json3`、`.vtt` 等字幕文件。

如果有字幕文件，解析为纯文本即可完成，不需要跑 Whisper。

### 3. 无字幕时 - 用 faster-whisper 转写

```bash
cd ~/.hermes/skills/bilibili-to-text
source .venv/bin/activate

python3 scripts/transcribe.py "<音频文件路径>" "<输出文本路径>"
```

转写模型默认用 `medium`（可通过环境变量 `WHISPER_MODEL` 覆盖，如 `WHISPER_MODEL=large-v3`），首次会自动下载到 `~/.cache/huggingface/`。

**重要：模型选择**
- `medium`（默认）：约 1.5GB，中英文效果已经很好，下载快
- `large-v3`：约 3GB，效果最佳但下载和转写都慢很多
- 首次使用时会下载模型，耗时取决于网速，请用 background 模式运行并设较大 timeout

**运行转写（必须用 background + 大 timeout）：**
```bash
cd ~/.hermes/skills/bilibili-to-text
.venv/bin/python scripts/transcribe.py "<音频文件路径>" "<输出文本路径>"
```

### 4. 清理中间文件（可选）

音频文件较大，转写完成后可删除 `.m4a` 中间文件。

## 注意事项

- B 站链接格式：`https://www.bilibili.com/video/BV1xxxxxx` 或直接 BV 号
- **B站字幕提取需要登录**：yt-dlp 不带 cookie 时会报 "Subtitles are only available when logged in"。尝试 `--cookies-from-browser chrome`，但有两种常见失败模式：
  - **超时**：Mac 上 Chrome cookie 提取可能超过 60s
  - **v10 cookie 解密失败**：`WARNING: cannot decrypt v10 cookies: no key found`，提取到 0 个 cookie。这是 macOS Keychain 访问问题——Chrome 的加密密钥存在 Keychain 中，yt-dlp 无法在无交互情况下访问。解决方法：手动从浏览器导出 cookie 文件（如用 EditThisCookie 扩展），或直接走 Whisper 转写
  - 两种情况下都只能下载音频，后续走 Whisper 转写
- **uv venv 的坑**：`uv venv` 创建的 venv 和 `uv pip install` 默认目标可能不一致。必须用 `uv pip install --python .venv/bin/python <pkg>` 显式指定目标 venv
- **faster-whisper 运行方式**：必须用 `.venv/bin/python` 直接运行脚本（而非 `source .venv/bin/activate && python`），因为 uv 创建的精简 venv 可能没有 `pip` 入口
- **后台运行 + 轮询纪律**：转写耗时长（下载模型 + 转写），务必用 `background=true` + `notify_on_complete=true`。**严禁高频轮询**（每 3 秒 poll 一次），应在 30-60 秒间隔检查，或等 notify 回调
- **并行转写的 CPU 竞争**：同时运行多个 whisper 转写会导致 CPU 竞争，每个任务耗时显著增加。实测：4 个 5-10 分钟音频并行转写，每个耗时 15-20 分钟（串行应为 5-10 分钟）。建议每次只跑 1-2 个转写任务，或用 `notify_on_complete` 等前一个完成后再启动下一个
- faster-whisper 在 M4 Mac 上走 CPU + int8 量化，medium 模型转写 20 分钟音频约 15-20 分钟（30 分钟音频约 20-25 分钟）。输出是逐段实时写入 stdout 的，但 stdout 只显示最后几段（output_preview），中间内容已写入输出文件
- 分 P 视频会下载所有分 P，注意区分
- 字幕文件可能是 JSON3 格式（B 站特有），需要解析 body 中的 content 字段

## 生成 PDF 笔记（可选）

转写完成后，如需生成 PDF 笔记：

1. 先整理转写文本为结构化 Markdown（带标题、表格、引用等）
2. 用 pandoc 转 HTML：`pandoc notes.md -o notes.html --standalone --metadata title="标题"`
3. 将 `templates/notes-html-style.css` 中的样式注入 HTML 的 `</head>` 前面（Python 读取文件做字符串替换即可）
4. 用 Chrome headless 生成 PDF（最可靠方案，Mac 上 pymupdf/wkhtmltopdf 都不可用或超时）：

```bash
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --headless --disable-gpu \
  --print-to-pdf=output.pdf --no-margins \
  "file://$(pwd)/input.html"
```

**PDF 生成陷阱：**
- `wkhtmltopdf`：未安装，不可用
- `pymupdf`（fitz）的 `insert_html()` 和 `open(html)` 在此 M4 Mac 上持续超时，不可靠
- `mdpdf` Python 包也会超时
- **Chrome headless 是唯一可靠方案**，且已验证可用（生成 683KB PDF）
- HTML 中需指定 `font-family: "PingFang SC"` 确保中文渲染
- 推荐使用 `templates/notes-html-style.css` 中的样式（已适配中文排版），用 pandoc 生成 HTML 后注入该 CSS

**微信发送 PDF 陷阱（重要）：**

`send_message` 工具在 agent 线程中调用时会报 `Timeout context manager should be used inside a task`。这不是文件大小问题——连纯文本都发不出去。

根因：`send_message` 工具内部使用 `asyncio.run_coroutine_threadsafe()` 调度到网关事件循环，但微信 adapter 的 `_send_text_chunk` / `send_document` 依赖 `async with session.post(...)` 等 async context manager，在某些上下文中缺少 running asyncio Task（只有 running loop 但没有 Task），导致 `Timeout context manager should be used inside a task`。

**注意：** 网关正常回复用户消息时走的是自己的事件循环 Task，所以文字回复不受影响。只有 agent 主动调用 `send_message` 工具时才触发此 bug。

正确的发送方式：

1. **不要用 `send_message` 工具发文件。** 把 `MEDIA:/absolute/path/to/file.pdf` 直接写在回复正文中，网关在发送回复时会自动处理 MEDIA: 标签，走的是网关自己的事件循环 Task，不会触发此 bug。

2. 如果网关回复也卡住了（说明整个会话上下文都有问题），用 `open /path/to/file.pdf` 在 Finder 打开让用户自取。

3. Ghostscript 压缩 PDF（`-dPDFSETTINGS=/screen`）不能解决此问题，因为根本不是文件大小的问题。
