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

<p align="center"><img src="docs/demo.svg" width="880" alt="hlclip demo: an 888-second stream replay becomes 3 vertical 9:16 clips"></p>

> **Real run**: one 888-second (14.8 min) stream replay → 3 clips picked automatically → 34 s each at 1080×1920. End-to-end runtime on CPU: about 75 s.

## Highlights

- **Any platform, fully local**: feed it any local recording (Douyin, Twitch, YouTube, Kick captures — no platform lock-in; an optional Douyin live + chat recorder script is included). Nothing leaves your machine.
- **Not "slice wherever chat is loud"**: real chat spikes (0.24), loudness peaks (0.20), expression bursts (0.16), hero voiceprint (0.16), emotion words, short-message spam, gifts and name-drops — plus a resonance term (0.14) that rewards "hero pops first, chat reacts after". Every 10 s window is weighted; windows flooded by one copied sentence are multiplied by 0.55 (never applied when the window has no chat).
- **Hero-locked**: `--hero-box` restricts expression reading to the streamer's face region, `--voice-template` only credits speech that sounds like the streamer, and `--hero-name` counts chat that names them — teammates, co-hosts and passers-by get pushed down.
- **Runs with whatever you have**: chat present → used; no chat → falls back to expression + voiceprint + loudness; mediapipe / resemblyzer not installed → those signals are skipped automatically; with only the core dependency (numpy) it still cuts by loudness. No data wrangling first.
- **Explainable, not a black box**: every clip gets its score and reason in `report.md` (which signal maxed out, which held it back), plus machine-readable `report.json`.
- **Clips ready to post**: 1080×1920 vertical, blurred background + centered original + title bar; starts 2 s before the peak so the punchline lands up front; 34 s each (adjustable), picks at least 45 s apart.
- **Enroll once, reuse forever**: `hlclip enroll` builds a voiceprint `.npy` from 2–5 clips of the streamer; bring it to every future stream.
- **Light, local, hackable**: pure Python, core needs only numpy + ffmpeg, nothing is uploaded. The only network call is the one-time ~3.7 MB `face_landmarker.task` download when the expression signal is first enabled (SHA-256 verified; point `HLC_MODEL_PATH` at a local file or set `HLC_MODEL_URL` to a mirror). Weights and parameters live in `highlight_clipper/scoring.py` — a few lines gets you your own room's style.

## Why not "slice by chat heat"?

| Common pitfall | What this project does |
| --- | --- |
| The loudest chat rooms are giveaway / product-shelf rooms (everyone types "me" or "how much?") | Only counts real chat in a `nickname: message` shape; warns you early when a room is noise |
| Chat is busy all night, but the highlight is the **streamer** popping off | Hero-locked signals: expressions are read only inside the streamer's face box, voiceprint only scores speech that sounds like them, name-drop chat gets its own bonus |
| Viewers type 1–3 s after the moment, so chat peaks lag behind | Expression / voiceprint / loudness can each trigger a window on their own — no need to wait for chat |
| One copied sentence flooding the screen passes as a climax | Unique-message penalty: a window with <30% unique messages is multiplied by 0.55 (skipped when the window has no chat) |
| Clips often start mid-climax with no hook | Clip starts 2 s before the peak, so the punchline lands within the first 2 s |
| No chat export? Most tools give up | Works without chat: falls back to expression + voiceprint + loudness automatically, no flags to change |

## How to use: from zero to clips

### Step 0 — install

- Python ≥ 3.10
- A **full build of ffmpeg / ffprobe** (libx264 and s16le output required; stripped-down builds on PATH are detected and reported. A build without the drawtext filter still cuts clips, just without the title bar)
- ffmpeg not on PATH? Point to it with environment variables:

```bash
# Linux / macOS
export FFMPEG_PATH=/path/to/ffmpeg FFPROBE_PATH=/path/to/ffprobe
# Windows PowerShell
$env:FFMPEG_PATH="D:\ffmpeg\bin\ffmpeg.exe"; $env:FFPROBE_PATH="D:\ffmpeg\bin\ffprobe.exe"
```

Then clone and install — two lines:

```bash
git clone https://github.com/bolixin666/live-highlight-clipper.git
cd live-highlight-clipper
pip install -e .                        # core: numpy only (loudness-only mode works out of the box)
```

To enable the expression + voiceprint signals, add the optional extras:

```bash
pip install "highlight-clipper[all]"    # mediapipe / torch / resemblyzer
# On Windows, install this wheel first: pip install webrtcvad-wheels
```

Then run the self-check to see what is missing at a glance:

```bash
hlclip doctor
```

It checks the Python version, ffmpeg (s16le / drawtext), ffprobe, numpy, the optional signal dependencies (mediapipe / torch / resemblyzer / playwright), a CJK font and the expression model cache; it exits non-zero when a core check fails.

> Expression model: the first run with the expression signal downloads a ~3.7 MB `face_landmarker.task` and verifies its SHA-256. If the download is blocked, fetch it manually and point `HLC_MODEL_PATH=/path/to/face_landmarker.task` at it, or set `HLC_MODEL_URL` to a mirror. Apart from that, nothing touches the network and nothing is uploaded.

### Step 1 — one command to clips

```bash
hlclip stream_replay.mp4                # one command → 3 vertical clips in ./highlights
```

It runs: loudness envelope → face expression signal → (if extras are installed) voiceprint → 10 s window scoring → peak picking → 3 vertical 9:16 clips → `report.md` / `report.json`.

Only want the scores first, no cutting yet:

```bash
hlclip stream_replay.mp4 --dry-run
```

### Step 2 (optional) — turn on the hero signals

1. **Enroll a voiceprint**: 2–5 clips of the streamer speaking (audio or video, 1–5 minutes total):

   ```bash
   hlclip enroll clip1.mp4 clip2.mp4 clip3.wav -o streamer_voiceprint.npy --name STREAMER
   ```

   It prints pairwise cosine scores (same person should be > 0.7) and self-similarity. Then pass `--voice-template streamer_voiceprint.npy`.
2. **Measure the hero face box** `--hero-box x,y,w,h` (full-frame pixels): pause the player on one frame and measure the bounding box of the streamer's face. It is expanded 1.8× into the hero region and expressions are read only inside it — strongly recommended for wide multi-person or small-cam layouts.
3. **Prepare a chat JSON** (optional): `[{"t": 12.3, "text": "nickname: hahaha"}]`, where `t` is seconds from the start of the video.
4. **Run everything together**:

```bash
hlclip replay.mp4 --top 3 --out highlights \
  --danmaku danmaku.json \
  --hero-name STREAMER_NAME \
  --hero-box x,y,w,h \
  --voice-template streamer_voiceprint.npy
```

### Step 3 — tune it

| Goal | Flag |
| --- | --- |
| Longer / shorter clips | `--length 45` (median of high-performing clips is ~47 s; default 34 s) |
| Stricter picks (better none than filler) | `--keep 0.75` (default 0.6: keep clips scoring ≥ 60% of the top) |
| More clips | `--top 5`, and lower `--min-gap` accordingly |
| Keep picks further apart | `--min-gap 90` |
| Slow machine — skip the two heavy signals | `--no-voice` or `--no-face` |
| Scores only, no cutting | `--dry-run` |

- Equivalent invocation: `python -m highlight_clipper ...`
- Full flag table: [Parameters](#parameters); signal math: [Scoring](#scoring-v01).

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
- clip03: starts at 529s (peak 531s), score 11.7, chat 0/10s · expression burst +3.0 (smile 1.5, jaw 1.4) · loudness peak +3.0 · chat lagging (leading signal)
- clip01: starts at 151s (peak 153s), score 11.3, chat 0/10s · expression burst +3.0 (smile 1.5, squint 1.5) · loudness peak +3.0 · chat lagging (leading signal)
- clip02: starts at 480s (peak 482s), score 10.7, chat 0/10s · expression burst +3.0 (jaw 1.5, brow 1.5) · loudness peak +2.5 · chat lagging (leading signal)
```

## Real test record

Default pipeline on an 888-second (14.8 min), 1920×1080, single-person close-up stream replay (no live chat available, so voiceprint + expression + loudness only):

- Expression signal: face hit rate 98%; hero voiceprint p50 0.69 / p90 0.77 / max 0.82
- 3 clips picked; the top one is the **531 s window (score 11.7)** — expression burst (smile + jaw) and loudness peak both maxed out
- Every clip is 34 s at 1080×1920; full run takes ~75 s on CPU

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
- **Unique-message penalty**: windows that have chat and <30% unique messages are multiplied by 0.55 (spam is not a climax); windows with no chat are never penalized.
- **Admission**: chat passes, or expression burst (z≥1.2), or voiceprint hit (z≥1.2), or loudness burst (z≥1.2).
- **Peak picking**: sort by score, keep ≥60% of the top score, at least `min-gap` seconds apart.
- **Hook first**: clip start = peak − 2 s.

## FAQ

- **Why did I get zero clips?** No window passed admission, or every score fell below top × `--keep`. Try footage with clearer ups and downs, add `--hero-box` / a voiceprint template, or lower `--keep` to 0.5.
- **Why do scores look low?** Without chat they are naturally lower (chat is nearly 40% of the weight). Read the relative ranking and each pick's reason instead of the absolute number.
- **The expression model download fails on first run?** Fetch `face_landmarker.task` (3.7 MB) manually and point `HLC_MODEL_PATH` at it, or set `HLC_MODEL_URL` to a mirror; downloads are SHA-256 verified. Run `hlclip doctor` first to see whether ffmpeg or a dependency is the real problem.
- **Does `--dry-run` create the output folder?** No — it only prints candidate scores and the clips it would cut; no folder, no files.
- **`hlclip enroll` fails on a voiceprint dependency?** On Windows run `pip install webrtcvad-wheels` first, then `pip install "highlight-clipper[all]"`.
- **mediapipe / torch won't install?** You don't need them: the core install (`pip install -e .`) skips expression and voiceprint automatically and still scores by loudness + chat.
- **Why is the picture a horizontal band in the middle?** That's the vertical template: original centered, blurred fill above and below. For full-screen vertical output, use portrait footage.
- **Are the original subtitles kept?** Yes — clips keep the subtitles already burned into the source video; nothing is re-rendered.

## Optional: record a Douyin live stream + chat directly

```bash
pip install playwright && playwright install chromium
# Needs a Douyin web login storage_state (exported after logging in with a browser)
python scripts/record_live_douyin.py --room <ROOM_ID> --minutes 5 --out my_record --cookie path/to/storage_state.json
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

Issues and PRs are welcome: new signals, chat adapters for more platforms, vertical templates, docs fixes. Run `pytest -q` before opening a PR: unit tests cover scoring and chat cleaning, and `tests/test_e2e.py` synthesizes a small video with ffmpeg and runs the full CLI (doctor / dry-run / cutting / report; skipped automatically if ffmpeg lacks libx264).

If this project saves you from scrubbing timelines by hand, a **Star** is the biggest support.

## License

[MIT](LICENSE)
