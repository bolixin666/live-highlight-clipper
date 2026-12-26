<div align="center">
  <img src="docs/banner.svg" width="100%" alt="live-highlight-clipper banner">
  <h1>live-highlight-clipper</h1>
  <p><b>Turn a full live-stream recording into 9:16 highlight clips with one command.</b></p>
  <p>Not just chat heat — it locks onto the streamer's own expression bursts, voiceprint and loudness peaks, adds real chat spikes on top, and scores everything together to find the moments that actually have <i>show value</i>.</p>
  <p>
    <a href="https://github.com/bolixin666/live-highlight-clipper/actions/workflows/tests.yml"><img src="https://github.com/bolixin666/live-highlight-clipper/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
    <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
    <a href="#contributing"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs welcome"></a>
    <a href="https://github.com/bolixin666/live-highlight-clipper/stargazers"><img src="https://img.shields.io/github/stars/bolixin666/live-highlight-clipper?style=social" alt="GitHub stars"></a>
  </p>
  <p><a href="README.md">简体中文</a> · <b>English</b></p>
</div>

> **Real run**: one 888-second (14.8 min) stream replay → 3 clips picked automatically → 34 s each at 1080×1920. End-to-end runtime on CPU: about 82 s.

## Why not "slice by chat heat"?

| Common pitfall | What this project does |
| --- | --- |
| The loudest chat rooms are giveaway / product-shelf rooms (everyone types "me" or "how much?") | Only counts real chat in a `nickname: message` shape; warns you early when a room is noise |
| Chat is busy all night, but the highlight is the **streamer** popping off | Hero-locked signals: expressions are read only inside the streamer's face box, voiceprint only scores speech that sounds like them, name-drop chat gets its own bonus |
| Viewers type 1–3 s after the moment, so chat peaks lag behind | Expression / voiceprint / loudness can each trigger a window on their own — no need to wait for chat |
| One copied sentence flooding the screen passes as a climax | Unique-message penalty: a window with <30% unique messages is multiplied by 0.55 |
| Clips often start mid-climax with no hook | Clip starts 2 s before the peak, so the punchline lands within the first 2 s |
| No chat export? Most tools give up | Works without chat: falls back to expression + voiceprint + loudness automatically, no flags to change |

## Quick start

Requires Python ≥ 3.10 and a **full build of ffmpeg / ffprobe** (with libx264, freetype drawtext and s16le output).

```bash
git clone https://github.com/bolixin666/live-highlight-clipper.git
cd live-highlight-clipper

pip install -e .                 # core: numpy only (loudness-only mode works out of the box)
hlclip stream_replay.mp4         # one command → 3 vertical clips in ./highlights
```

To enable the expression + voiceprint signals:

```bash
pip install "highlight-clipper[all]"    # mediapipe / torch / resemblyzer
# On Windows, install this wheel first: pip install webrtcvad-wheels
```

Full setup (chat + streamer name + streamer face box + voiceprint template):

```bash
hlclip replay.mp4 --top 3 --out highlights \
  --danmaku danmaku.json \
  --hero-name STREAMER_NAME \
  --hero-box x,y,w,h \
  --voice-template voiceprint.npy
```

- Score only, no cutting: `hlclip replay.mp4 --dry-run`
- Equivalent invocation: `python -m highlight_clipper ...`
- ffmpeg not on PATH: point to it with `FFMPEG_PATH` / `FFPROBE_PATH` (stripped-down ffmpeg builds on PATH are detected and reported)

### What happens under the hood

```
replay.mp4 ─┬─ loudness envelope (ffmpeg RMS) ────────────┐
            ├─ expression bursts (MediaPipe 52 blendshapes) ├─► 10 s window / 1 s step robust z-score ─► peak picking ─► 9:16 clips + report
            ├─ hero voiceprint (resemblyzer) ─────────────┤
            └─ chat (optional JSON) ─────────────────────┘
```

1. **Loudness** — 8 kHz mono RMS envelope, scored by window peak.
2. **Expression** — MediaPipe FaceLandmarker reads five blendshape groups (smile / jaw / wide / brow / squint) and measures bursts against the streamer's own baseline (p50→p90); pass `--hero-box` to look only at the streamer's region.
3. **Voiceprint** — cosine similarity to a template in 1.5 s windows every 0.5 s; only speech that sounds like the streamer scores.
4. **Chat** — cleans out joins, gifts and noise that isn't `nickname: message`; counts spikes, emotion words, spam and name-drops.
5. **Scoring** — every signal is robust-z-scored across the whole stream (median / MAD, clipped to ±3), weighted, plus a resonance term and a unique-message penalty.
6. **Cutting** — peaks are ranked, kept ≥60% of the top score and at least 45 s apart; each clip starts 2 s before the peak and is rendered into a 9:16 template (blurred background + centered original + title bar).

## Hero voiceprint: enroll once, reuse forever

Enroll a `.npy` template from 2–5 clips of the streamer speaking (audio or video, 1–5 minutes total):

```bash
hlclip enroll clip1.mp4 clip2.mp4 clip3.wav -o streamer_voiceprint.npy --name STREAMER
```

It prints pairwise cosine scores (same person should be > 0.7) and self-similarity. Then pass `--voice-template streamer_voiceprint.npy` when clipping.

> In mixed audio the voiceprint is a **weak signal** (teammates, co-hosts and game audio lower its specificity). Treat it as a bonus, never as the only judge.

## What you get

```
highlights/
├── clip01_529s.mp4     # 9:16 vertical clip (blurred background + centered original + title bar)
├── clip02_480s.mp4
├── clip03_151s.mp4
├── report.md           # candidates / picks / reason per clip / parameters
└── report.json         # machine-readable (top 50 candidates + picks)
```

Every pick in `report.md` comes with its reason (real output excerpt from the test replay; full file in [`examples/report_sample.md`](examples/report_sample.md)):

```text
- clip03: starts at 529s (peak 531s), score 6.5, chat 0/10s · expression burst +3.0 (smile 1.5, jaw 1.4) · loudness peak +3.0 · chat lagging (leading signal)
- clip01: starts at 151s (peak 153s), score 6.2, chat 0/10s · expression burst +3.0 (smile 1.5, squint 1.5) · loudness peak +3.0 · chat lagging (leading signal)
- clip02: starts at 480s (peak 482s), score 5.9, chat 0/10s · expression burst +3.0 (jaw 1.5, brow 1.5) · loudness peak +2.5 · chat lagging (leading signal)
```

## Real test record

Default pipeline on the 888-second Douyin replay above (replay has no live chat, so voiceprint + expression + loudness only):

- Expression signal: face hit rate 98%; hero voiceprint p50 0.69 / p90 0.77 / max 0.82
- 3 clips picked; the top one is the **531 s window (score 6.5)** — expression burst (smile + jaw) and loudness peak both maxed out
- Every clip is 34 s at 1080×1920; full run takes ~82 s on CPU

> Absolute scores depend heavily on whether chat is available (they are naturally lower without chat). Read the **relative ranking** and each pick's reason.

## Parameters

| Flag | Default | Description |
| --- | --- | --- |
| `--top` | 3 | Max number of clips |
| `--length` | 34 | Clip length in seconds (median of high-performing clips is ~47 s; 34 s is a compromise) |
| `--min-gap` | 45 | Minimum seconds between two picks |
| `-o, --out` | `highlights` | Output directory |
| `--danmaku` | none | Chat JSON: `[{"t": 12.3, "text": "nickname: hahaha"}]` (`t` = seconds from video start) |
| `--hero-name` | none | Streamer's name: chat messages naming them get a bonus |
| `--hero-box` | none | Streamer face box `x,y,w,h` in full-frame pixels; expanded 1.8× as the hero region. Required for wide multi-person or small-cam layouts |
| `--voice-template` | none | Hero voiceprint template `.npy` |
| `--no-face` / `--no-voice` | off | Disable that signal |
| `--window` / `--step` | 10 / 1 | Scoring window / step in seconds |
| `--keep` | 0.6 | Keep threshold: a clip needs score ≥ top × 0.6 (better none than filler) |
| `--dry-run` | off | Score only, no cutting |

## Scoring (v0.1)

10 s window, 1 s step. Each signal is **robust-z-scored** over the whole stream (median / MAD, clipped to ±3), then weighted:

| Signal | Weight | How it is computed |
| --- | --- | --- |
| Real chat spike | 0.24 | Count of real `nickname: message` chat in the window |
| Loudness peak | 0.20 | Window peak of the 8 kHz mono RMS envelope |
| Expression burst | 0.16 | smile / jaw / wide / brow / squint above the streamer's own p50→p90 baseline + 1 s rise |
| Hero voiceprint | 0.16 | Max per-second cosine similarity to the template (1.5 s window, 0.5 s step) |
| Emotion words | 0.10 | haha / lol / 666 / wow / "broken" / "unreal" / … |
| Short-message spam | 0.06 | Max repeats of a ≤8-char or emotional sentence |
| Gifts / joins | 0.03 | "X joined" / "sent" / fan-badge events |
| Name-drop | 0.05 | Chat messages containing the streamer's name |
| Resonance | 0.14 | Hero-leading signal (expression 0.40 / voiceprint 0.35 / loudness 0.25) × chat response |

- With neither expression nor voiceprint, legacy weights apply: `0.35 chat + 0.30 loudness + 0.20 emotion + 0.12 spam + 0.08 gifts + 0.12 name-drop`.
- **Unique-message penalty**: windows with <30% unique messages are multiplied by 0.55 (spam is not a climax).
- **Admission**: chat passes, or expression burst (z≥1.2), or voiceprint hit (z≥1.2), or loudness burst (z≥1.2).
- **Peak picking**: sort by score, keep ≥60% of the top score, at least `min-gap` seconds apart.
- **Hook first**: clip start = peak − 2 s.

## Optional: record a Douyin live stream + chat directly

```bash
pip install playwright && playwright install chromium
# Needs a Douyin web login storage_state (exported after logging in with a browser)
python scripts/record_live_douyin.py --room 615189692839 --minutes 5 --out my_record --cookie path/to/storage_state.json
hlclip my_record/full.mp4 --danmaku my_record/danmaku.json --top 3
```

> Douyin's web DOM changes without notice, so the recorder may break. Only record content you have the right to use and follow the platform's rules.

## Known limitations

- No auto subtitles: clips keep the subtitles already burned into the source video (if any).
- 16:9 landscape footage is letterboxed over a blurred fill (the original occupies a band in the middle of the vertical clip).
- Works best on close-up single-person footage (high face hit rate). For wide shots pass `--hero-box`; if the streamer's face is <2% of the frame, use close-up footage.
- Voiceprint has limited separation in mixed audio — a bonus signal, not a verdict.
- No ASR semantic understanding: it judges by sound, face and chat signals, not by understanding jokes.

## Roadmap

- [ ] Auto-locate the hero face box (reference photo → similarity search)
- [ ] ASR (whisper) semantic scoring for punchlines / jokes
- [ ] Burned-in big subtitles on clips (word / sentence level)
- [ ] Real-time mode: clip while the stream is still live

## Contributing

Issues and PRs are welcome: new signals, chat adapters for more platforms, vertical templates, docs fixes. Run `pytest -q` before opening a PR.

If this project saves you from scrubbing timelines by hand, a **Star** is the biggest support.

## License

[MIT](LICENSE)
