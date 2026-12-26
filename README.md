<div align="center">
  <img src="docs/banner.svg" width="100%" alt="live-highlight-clipper banner">
  <h1>live-highlight-clipper</h1>
  <p><b>一键把一场直播回放，切成有「节目效果」的 9:16 竖屏切片。</b></p>
  <p>不只看弹幕——锁定主角本人的表情爆发、声纹和音量峰，再叠加真弹幕，一起打分找高光。</p>
  <p>
    <a href="https://github.com/bolixin666/live-highlight-clipper/actions/workflows/tests.yml"><img src="https://github.com/bolixin666/live-highlight-clipper/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
    <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
    <a href="#contributing"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs welcome"></a>
    <a href="https://github.com/bolixin666/live-highlight-clipper/stargazers"><img src="https://img.shields.io/github/stars/bolixin666/live-highlight-clipper?style=social" alt="GitHub stars"></a>
  </p>
  <p><b>简体中文</b> · <a href="README_EN.md">English</a></p>
</div>

> **实测**：一条 888 秒的直播回放 → 自动选出 3 段 → 每条 34 秒、1080×1920 的竖屏成片；本机整跑一遍约 82 秒（CPU）。

## 它跟「按弹幕热度切片」有什么不一样

| 常见坑 | 这个项目怎么办 |
| --- | --- |
| 弹幕最猛的直播间往往是抽奖房 / 货架房（全是「中」「多少钱」） | 只认「昵称：内容」结构的真弹幕；体检不过直接提示劝退 |
| 整场弹幕很多，但高光是**主播本人**炸了 | 锁定主角：表情只在主角人脸框区域内识别、声纹只把像主角的声音算分、点名弹幕单独加分 |
| 观众打字有 1~3 秒延迟，弹幕峰常常滞后 | 主角表情 / 声纹 / 音量可以**独立触发**准入，不要求弹幕先到 |
| 同一句话被刷满屏（水军 / 复制话术）被当成高潮 | 独句率惩罚：同句刷屏直接打 0.55 折 |
| 切出来往往是高潮中段，开头没钩子 | 从峰值前 2 秒开始切，爆点落在成片开头 2 秒内 |
| 没有弹幕数据就报废 | 没弹幕也能跑：纯靠表情 + 声纹 + 音量，自动降级不用改参数 |

## 快速开始

要求 Python ≥ 3.10，以及**完整版 ffmpeg / ffprobe**（要带 libx264、freetype drawtext、s16le 输出）。

```bash
git clone https://github.com/bolixin666/live-highlight-clipper.git
cd live-highlight-clipper

pip install -e .                 # 核心：只依赖 numpy（纯音量模式也能用）
hlclip 直播回放.mp4               # 一键出 3 条竖屏切片到 ./highlights
```

想打开「表情 + 声纹」两个信号：

```bash
pip install "highlight-clipper[all]"    # mediapipe / torch / resemblyzer
# Windows 装声纹依赖前先跑这一句：pip install webrtcvad-wheels
```

完整姿势（弹幕 + 主角名 + 主角人脸框 + 声纹模板）：

```bash
hlclip 回放.mp4 --top 3 --out highlights \
  --danmaku danmaku.json \
  --hero-name 主播名 \
  --hero-box x,y,w,h \
  --voice-template voiceprint.npy
```

- 只想先看打分、不切视频：`hlclip 回放.mp4 --dry-run`
- 等价写法：`python -m highlight_clipper ...`
- 找不到 ffmpeg：用环境变量 `FFMPEG_PATH` / `FFPROBE_PATH` 指定（PATH 里的精简版 ffmpeg 会被自动识别并报错提示）

### 一键背后做了什么

```
直播回放.mp4 ─┬─ 音量包络（ffmpeg RMS）──────────┐
              ├─ 表情爆发（MediaPipe 52 组系数）──┤
              ├─ 主角声纹（resemblyzer）──────────┼─► 10s 窗口 / 1s 步进稳健 z 分 ─► 挑峰 ─► 9:16 成片 + 报告
              └─ 弹幕（可选 JSON）────────────────┘
```

1. **音量**：8k 单声道 RMS 包络，看窗口峰值。
2. **表情**：MediaPipe FaceLandmarker 取 smile / jaw / wide / brow / squint 五组系数，相对主播个人基线（p50→p90）算爆发；给 `--hero-box` 后只在主角区域识别。
3. **声纹**：1.5 秒窗 / 0.5 秒步与模板做余弦相似度，只把像主角的声音算分。
4. **弹幕**：清洗掉进场、礼物和「昵称：内容」之外的噪声，统计突增、情绪词、刷屏、点名。
5. **打分**：各信号对全程做稳健 z 分（中位数 / MAD，裁剪到 ±3），加权后加共振项、乘独句率惩罚。
6. **出片**：按分排序挑峰，相邻至少隔 45 秒，及格线是头名 60%；成片从峰值前 2 秒开始，自动套模糊背景 + 原画居中的 9:16 竖屏模板。

## 主角声纹：注册一次，反复用

用 2~5 段**主播本人说话**的切片（音频 / 视频都行，总共 1~5 分钟）注册一个 `.npy` 模板：

```bash
hlclip enroll 切片1.mp4 切片2.mp4 切片3.wav -o 主播_voiceprint.npy --name 主播名
```

会打印两两余弦（同一个人应 > 0.7）和自相似；之后切片时带上 `--voice-template 主播_voiceprint.npy`。

> 声纹在混音场里是**弱信号**（队友 / 连麦 / 游戏音会拉低区分度），只当加分项，不要单独依赖。

## 输出长什么样

```
highlights/
├── clip01_529s.mp4     # 9:16 竖屏成片（模糊背景 + 原画居中 + 标题条）
├── clip02_480s.mp4
├── clip03_151s.mp4
├── report.md           # 候选 / 入选 / 每段入选理由 / 参数
└── report.json         # 机器可读（前 50 候选 + 入选）
```

`report.md` 里每一段都写清楚为什么选它（下面是实测回放的真实输出节选，完整版见 [`examples/report_sample.md`](examples/report_sample.md)）：

```text
- clip03：529s 起（峰值 531s），分 6.5，弹幕0条/10s · 表情爆发+3.0(笑1.5 张嘴1.4) · 音量峰+3.0 · 弹幕滞后(先导信号)
- clip01：151s 起（峰值 153s），分 6.2，弹幕0条/10s · 表情爆发+3.0(笑1.5 眯眼1.5) · 音量峰+3.0 · 弹幕滞后(先导信号)
- clip02：480s 起（峰值 482s），分 5.9，弹幕0条/10s · 表情爆发+3.0(张嘴1.5 挑眉1.5) · 音量峰+2.5 · 弹幕滞后(先导信号)
```

## 实测记录

用上面那条 888 秒（14.8 分钟）的抖音直播回放跑默认流程（回放没有实时弹幕，只开声纹 + 表情 + 音量）：

- 表情信号：人脸命中 98%；主角声纹 p50 0.69 / p90 0.77 / max 0.82
- 选出 3 段，头名在 **531s（分 6.5）**：表情爆发（笑 + 张嘴）与音量峰同时顶格
- 每条成片 34 秒、1080×1920；整跑 82 秒（CPU）

> 分数绝对值受「有没有弹幕」影响很大（没弹幕时分数天然低），看**相对排名**和每段的 reason 就行。

## 参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--top` | 3 | 最多出几条 |
| `--length` | 34 | 每条成片秒数（参考高赞切片中位 47s，34s 是折中） |
| `--min-gap` | 45 | 两条热点最小间隔秒 |
| `-o, --out` | `highlights` | 输出目录 |
| `--danmaku` | 无 | 弹幕 JSON：`[{"t": 12.3, "text": "昵称：哈哈哈"}]`（`t` 为相对视频开头的秒） |
| `--hero-name` | 无 | 主角名字：弹幕里点名他的条数加分 |
| `--hero-box` | 无 | 主角人脸框 `x,y,w,h`（整帧像素），自动外扩 1.8 倍当主角区域；多人远景 / 游戏小窗必填 |
| `--voice-template` | 无 | 主角声纹模板 `.npy` |
| `--no-face` / `--no-voice` | 关 | 关掉对应信号 |
| `--window` / `--step` | 10 / 1 | 打分窗口秒 / 步进秒 |
| `--keep` | 0.6 | 及格线：分数 ≥ 头名 × 0.6 才出片（宁缺毋滥） |
| `--dry-run` | 关 | 只打分不切视频 |

## 打分公式（v0.1）

窗口 10s、步进 1s。每条信号对全程做**稳健 z 分**（中位数 / MAD，裁剪到 ±3）后加权：

| 信号 | 权重 | 怎么算 |
| --- | --- | --- |
| 真弹幕突增 | 0.24 | 窗口内「昵称：内容」真弹幕条数 |
| 音量峰 | 0.20 | 8k 单声道 RMS 包络窗口峰值 |
| 表情爆发 | 0.16 | smile / jaw / wide / brow / squint 相对主播个人 p50→p90 上偏 + 1s 内上升幅度 |
| 主角声纹 | 0.16 | 1.5s 窗 / 0.5s 步与模板的余弦相似度，每秒取最高 |
| 情绪词 | 0.10 | 哈哈 / 笑死 / 666 / 牛 / 卧槽 / 破防 / 离谱 / … |
| 短句刷屏 | 0.06 | ≤8 字或带情绪的重复句最多重复数 |
| 送礼进场 | 0.03 | XX来了 / 送出 / 灯牌 次数 |
| 点名主角 | 0.05 | 弹幕含主角名字的条数 |
| 共振 | 0.14 | 主角先导信号（表情 0.40 / 声纹 0.35 / 音量 0.25）加权平均 × 弹幕响应 |

- 没有表情也没有声纹时退回旧权重：`0.35 弹幕 + 0.30 音量 + 0.20 情绪词 + 0.12 刷屏 + 0.08 送礼 + 0.12 点名`。
- **独句率惩罚**：窗口内去重后独句率 < 30% → 分 × 0.55（刷屏 / 水军不算高潮）。
- **准入**：弹幕达标，或表情爆发（z≥1.2），或声纹命中（z≥1.2），或音量爆发（z≥1.2）。
- **挑峰**：按分排序，≥ 头名 60%，相邻至少隔 `min-gap` 秒。
- **钩子前置**：成片起点 = 峰值 − 2s。

## 可选：直接录抖音直播 + 弹幕

```bash
pip install playwright && playwright install chromium
# 需要一份抖音网页登录态 storage_state（浏览器登录后导出）
python scripts/record_live_douyin.py --room 615189692839 --minutes 5 --out my_record --cookie path/to/storage_state.json
hlclip my_record/full.mp4 --danmaku my_record/danmaku.json --top 3
```

> 抖音网页结构随时改版，录制脚本可能失效；只录你有权使用的内容，并遵守平台规则。

## 已知限制

- 不自动生成 / 重打字幕：成片沿用原画面里的字幕（如果原视频有）。
- 16:9 横屏素材会上下模糊填充（竖屏成片里原画占中间一条）。
- 单人近景效果最好（人脸命中率高）；多人远景请给 `--hero-box`，主角脸占画面 <2% 时建议换特写素材。
- 声纹在多人混音里区分度有限，是加分项不是判据。
- 没有 ASR 语义理解：靠声音 + 表情 + 弹幕信号，听不懂梗。

## Roadmap

- [ ] 自动定位主角人脸框（参考照片 → 相似度定位）
- [ ] 接入 ASR（whisper）做金句 / 笑点语义打分
- [ ] 成片自动烧大字幕（逐字 / 逐句）
- [ ] 直播间实时模式：边录边切片

## Contributing

欢迎 Issue 和 PR：新信号、新平台的弹幕适配、竖屏模板、文档修正都收。提 PR 前跑一遍 `pytest -q` 就行。

如果这个项目帮你省下了拖进度条找高光的时间，点一个 **Star** 就是最大的支持。

## License

[MIT](LICENSE)
