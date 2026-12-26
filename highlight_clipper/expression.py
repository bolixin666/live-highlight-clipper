"""表情爆发信号：MediaPipe FaceLandmarker 的 52 个 blendshape 系数。

思路：
- 5fps 抽帧 → 取 smile / jaw(张嘴) / wide(瞪眼) / brow(挑眉) / squint(眯眼)
- 相对「这个主播自己的常态」做上偏归一化（超过个人 p90 才算爆发）
- 每秒取 10s 窗口峰值 + 1s 内上升幅度（突变比持续活跃更像高光）

多人同框 / 游戏小窗的画面，整帧找不到主角的脸 → 用 `roi=(x, y, w, h)`
只识别主角那块区域（先裁再放大到 320 宽）。

没装 mediapipe 或模型下不来时自动降级，不影响其他信号。
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import urllib.request

from .media import ffmpeg, ffprobe

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
# 官方 float16/1 模型（3,758,596 字节）的 SHA-256，下载后校验防篡改/防半截文件
MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"

EXPR_FPS = 5     # 表情抽样帧率
EXPR_W = 480     # 整帧模式下的抽样宽度


def model_dir() -> str:
    d = os.environ.get("HLC_MODEL_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "highlight_clipper")
    os.makedirs(d, exist_ok=True)
    return d


def model_path() -> str:
    """模型文件位置：优先 HLC_MODEL_PATH，其次 HLC_MODEL_DIR / ~/.cache/highlight_clipper。"""
    p = os.environ.get("HLC_MODEL_PATH", "").strip('" ')
    if p:
        return p
    return os.path.join(model_dir(), "face_landmarker.task")


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model(log=print) -> str | None:
    path = model_path()
    if os.path.exists(path) and os.path.getsize(path) > 100_000:
        return path
    if os.environ.get("HLC_MODEL_PATH", "").strip('" '):
        log(f"⚠ HLC_MODEL_PATH 指向的模型不存在或过小：{path}")
        return None
    # 国内直连 Google 存储经常失败，可用 HLC_MODEL_URL 换成自建镜像/Release 附件地址
    url = os.environ.get("HLC_MODEL_URL", "").strip('" ') or MODEL_URL
    tmp = path + ".part"
    try:
        log("首次运行：下载人脸表情模型 face_landmarker.task（约 3.7MB）…")
        urllib.request.urlretrieve(url, tmp)
        digest = _sha256(tmp)
        if digest != MODEL_SHA256:
            os.remove(tmp)
            log(f"⚠ 模型校验失败（SHA-256 {digest[:12]}… ≠ 预期 {MODEL_SHA256[:12]}…），已删除；"
                "请用 HLC_MODEL_PATH 指定手动下载的官方模型")
            return None
        os.replace(tmp, path)
        return path
    except Exception as e:  # noqa: BLE001
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        log(f"⚠ 表情模型下载失败（{e}），本次不使用表情信号；"
            "可手动下载 face_landmarker.task 后用 HLC_MODEL_PATH 指定，或用 HLC_MODEL_URL 换镜像")
        return None


def expression_env(src: str, seconds: int, win: int = 10, roi=None,
                   fps: int = EXPR_FPS, width: int = EXPR_W, log=print):
    """返回 (per_sec, labels, info)；不可用时返回 (None, None, info)。"""
    try:
        os.environ.setdefault("GLOG_minloglevel", "2")
        import numpy as np
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
    except Exception as e:  # noqa: BLE001
        log(f"⚠ 没装 mediapipe，跳过表情信号：{e}")
        return None, None, {"disabled": "no_mediapipe"}

    model = ensure_model(log)
    if not model:
        return None, None, {"disabled": "no_model"}

    try:
        w0, h0, _ = probe_size(src)
    except Exception:  # noqa: BLE001
        return None, None, {"disabled": "probe_failed"}

    if roi:
        x, y, w, h = [int(v) for v in roi]
        x = max(0, min(w0 - 8, x))
        y = max(0, min(h0 - 8, y))
        w = max(8, min(w0 - x, w))
        h = max(8, min(h0 - y, h))
        ew = 320
        eh = int(round(h * ew / w / 2)) * 2
        vf = f"fps={fps},crop={w}:{h}:{x}:{y},scale={ew}:-2,format=rgb24"
    else:
        ew = width
        eh = int(round(h0 * ew / w0 / 2)) * 2
        vf = f"fps={fps},scale={ew}:-2,format=rgb24"

    p = subprocess.run(
        [ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", src,
         "-t", str(seconds), "-vf", vf, "-f", "rawvideo", "-"],
        capture_output=True,
    )
    raw = p.stdout
    n = len(raw) // (ew * eh * 3)
    if n < 10:
        return None, None, {"disabled": "too_short"}
    frames = np.frombuffer(raw[: n * ew * eh * 3], np.uint8).reshape(n, eh, ew, 3)

    base = mp_python.BaseOptions(model_asset_path=model)
    opts = vision.FaceLandmarkerOptions(
        base_options=base, output_face_blendshapes=True, num_faces=1,
        running_mode=vision.RunningMode.VIDEO,
        min_face_detection_confidence=0.4, min_face_presence_confidence=0.4,
        min_tracking_confidence=0.4)
    det = vision.FaceLandmarker.create_from_options(opts)

    keys = ("mouthSmileLeft", "mouthSmileRight", "jawOpen", "eyeWideLeft", "eyeWideRight",
            "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
            "eyeSquintLeft", "eyeSquintRight")
    cols = {k: np.full(n, np.nan) for k in keys}
    hit = 0
    for i in range(n):
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(frames[i]))
        res = det.detect_for_video(img, int(i * 1000 / fps))
        if not res.face_blendshapes:
            continue
        hit += 1
        bs = {c.category_name: c.score for c in res.face_blendshapes[0]}
        for k in keys:
            cols[k][i] = bs.get(k, 0.0)
    det.close()

    hit_rate = hit / n
    info = {"hit": round(hit_rate, 2), "frames": n}
    # 人脸都找不到（游戏小窗 / 背对镜头 / 画中画太小）→ 这个画面不适合表情信号
    if hit_rate < 0.30:
        log(f"⚠ 人脸命中率仅 {hit_rate:.0%}（画面不适合表情识别，如游戏小窗/远景），关闭表情信号")
        return None, None, info

    def mean2(a, b):
        return np.nanmean(np.vstack([cols[a], cols[b]]), axis=0)

    raw_feat = {
        "smile": mean2("mouthSmileLeft", "mouthSmileRight"),
        "jaw": cols["jawOpen"].copy(),
        "wide": mean2("eyeWideLeft", "eyeWideRight"),
        "brow": np.nanmean(np.vstack([cols["browInnerUp"], cols["browOuterUpLeft"], cols["browOuterUpRight"]]), axis=0),
        "squint": mean2("eyeSquintLeft", "eyeSquintRight"),
    }

    def up(v, min_span=0.08):
        """相对个人常态的上偏：0 = 常态 p50 以下，1 = 冲到 p90，允许到 1.5。"""
        ok = v[~np.isnan(v)]
        if ok.size < 10:
            return np.zeros_like(v)
        p50, p90 = np.percentile(ok, [50, 90])
        span = max(p90 - p50, min_span)
        return np.clip((v - p50) / span, 0, 1.5)

    u = {k: up(v) for k, v in raw_feat.items()}
    comp = (u["smile"] + u["jaw"] + 0.7 * u["wide"] + 0.5 * u["brow"] + 0.5 * u["squint"]) / 3.2
    comp = np.nan_to_num(comp, nan=0.0)

    # 1 秒内上升幅度：从平静到爆发的「突变」比持续活跃更像高光
    onset = np.zeros(n)
    for i in range(1, n):
        onset[i] = max(0.0, comp[i] - float(np.min(comp[max(0, i - fps):i + 1])))

    per_sec, labels = [], []
    for s in range(seconds):
        a, b = s * fps, min(n, (s + win) * fps)
        if a >= n:
            per_sec.append(0.0)
            labels.append("")
            continue
        k = a + int(np.argmax(comp[a:b]))
        val = float(comp[a:b].max()) + 0.8 * float(onset[a:b].max())
        per_sec.append(round(val, 3))
        parts = []
        for key, name, th in (("smile", "笑", 0.9), ("jaw", "张嘴", 0.9), ("wide", "瞪眼", 0.7),
                              ("brow", "挑眉", 0.9), ("squint", "眯眼", 0.7)):
            if u[key][k] >= th:
                parts.append(f"{name}{u[key][k]:.1f}")
        labels.append(" ".join(parts[:2]))

    info["peak"] = round(max(per_sec), 2) if per_sec else 0
    info["p90"] = round(float(np.percentile(per_sec, 90)), 2)
    pairs = sorted(range(len(per_sec)), key=lambda i: -per_sec[i])[:5]
    info["top"] = [(i, per_sec[i], labels[i]) for i in pairs]
    return per_sec, labels, info


def probe_size(src: str) -> tuple[int, int, float]:
    """视频宽高（给 roi 裁剪用）。"""
    import json
    r = subprocess.run([ffprobe(), "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "json", src],
                       capture_output=True, text=True)
    j = json.loads(r.stdout or "{}")
    s = (j.get("streams") or [{}])[0]
    return int(s["width"]), int(s["height"]), 0.0
