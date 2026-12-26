"""音量包络：找主播吼 / 笑 / 破音的那一下。"""

from __future__ import annotations

import subprocess

import numpy as np

from .media import ffmpeg


def loudness_env(src: str, hop: float = 0.5, sr: int = 8000) -> list[float]:
    """每 hop 秒一个 RMS 值（8k 单声道），长度 = 时长 / hop。"""
    p = subprocess.run(
        [ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", src, "-vn",
         "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
        capture_output=True,
    )
    x = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(sr * hop)
    if n <= 0 or x.size < n:
        return []
    x = x[: (x.size // n) * n].reshape(-1, n)
    return np.sqrt((x ** 2).mean(axis=1)).round(6).tolist()
