"""主角声纹信号：resemblyzer 声纹编码器。

用途：一场直播里说话的人很多（队友 / 连麦 / 背景音），声纹信号只把
「像主角本人」的片段算成信号，避免把别人的高光算到主角头上。

用法：
    from highlight_clipper.voice import enroll_voice, voice_env
    tpl, info = enroll_voice(["ref1.mp4", "ref2.wav"], "voice.npy")
    per_sec = voice_env("full.mp4", 300, "voice.npy")

没装 torch / resemblyzer 或模板不存在时返回 None，自动降级（其余信号照常）。
"""

from __future__ import annotations

import json
import os
import subprocess

import numpy as np

from .media import ffmpeg

WIN = 24000   # 1.5s 窗 @16k
STEP = 8000   # 0.5s 步 @16k
MIN_RMS = 0.004
_CACHE = {}


def _patch_torch():
    """resemblyzer 的老权重是非 zip 格式，torch>=2.6 默认 weights_only=True 会加载失败。"""
    import torch
    if getattr(torch.load, "_hlc_patched", False):
        return
    _orig = torch.load

    def _load(*a, **k):
        k.setdefault("weights_only", False)
        return _orig(*a, **k)

    _load._hlc_patched = True  # type: ignore[attr-defined]
    torch.load = _load


def _encoder():
    if "enc" not in _CACHE:
        _patch_torch()
        from resemblyzer import VoiceEncoder
        _CACHE["enc"] = VoiceEncoder("cpu")
    return _CACHE["enc"]


def decode16k(src: str, seconds: float | None = None) -> np.ndarray:
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", src]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    p = subprocess.run(cmd, capture_output=True)
    return np.frombuffer(p.stdout, np.int16).astype(np.float32) / 32768.0


def cos(a, b) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def enroll_voice(refs: list[str], out_path: str, name: str = "", log=print):
    """用 2~5 段主播本人说话的音频/视频注册声纹模板，保存 .npy + .json。"""
    try:
        import torch  # noqa: F401
        _patch_torch()
        from resemblyzer import preprocess_wav
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"没装声纹依赖（torch / resemblyzer）：{e}") from e
    enc = _encoder()
    files, embs = [], []
    for f in refs:
        wav = decode16k(f)
        if wav.size < 16000 * 2:
            log(f"⚠ 跳过（太短/没声音）：{f}")
            continue
        wav = preprocess_wav(wav, source_sr=16000)
        e = enc.embed_utterance(wav)
        files.append(os.path.basename(f))
        embs.append(e)
        log(f"  注册 {os.path.basename(f)}  {len(wav) / 16000:.1f}s")
    if not embs:
        raise RuntimeError("没有可用的参考音频。")
    log("两两余弦（同一个人应 > 0.7）：")
    for i in range(len(embs)):
        log("  " + " ".join(f"{cos(embs[i], embs[j]):.2f}" for j in range(len(embs))))
    tmpl = np.mean(embs, axis=0)
    tmpl = (tmpl / (np.linalg.norm(tmpl) + 1e-9)).astype(np.float32)
    self_sims = [round(cos(t, tmpl), 3) for t in embs]
    np.save(out_path, tmpl)
    meta = {"name": name or os.path.splitext(os.path.basename(out_path))[0],
            "files": files, "self_sims": self_sims, "dim": int(tmpl.shape[0])}
    with open(os.path.splitext(out_path)[0] + ".json", "w", encoding="utf-8") as fp:
        json.dump(meta, fp, ensure_ascii=False, indent=1)
    log(f"自相似（与模板）: {self_sims}")
    log(f"✓ 声纹模板已保存 -> {out_path}")
    return tmpl, meta


def voice_env(src: str, seconds: int, template_path: str, log=print):
    """每秒「与主角声纹模板的最高相似度」列表（长度 seconds）。"""
    try:
        import torch  # noqa: F401
        _patch_torch()
    except Exception as e:  # noqa: BLE001
        log(f"⚠ 没装声纹依赖（{e}），跳过主角声纹信号")
        return None
    if not os.path.exists(template_path):
        log(f"⚠ 声纹模板不存在：{template_path}")
        return None
    tmpl = np.load(template_path).astype(np.float32)
    tmpl = tmpl / (np.linalg.norm(tmpl) + 1e-9)
    y = decode16k(src, seconds)
    if y.size < 16000 * 3:
        return None
    enc = _encoder()
    per = [0.0] * seconds
    for a in range(0, len(y) - WIN, STEP):
        seg = y[a:a + WIN]
        if float(np.sqrt(np.mean(seg ** 2))) < MIN_RMS:   # 静音 / 极小声不算
            continue
        e = enc.embed_utterance(seg)
        sim = float(np.dot(e, tmpl) / (np.linalg.norm(e) + 1e-9))
        k = int((a + WIN / 2) / 16000)
        if 0 <= k < seconds and sim > per[k]:
            per[k] = sim
    return per
