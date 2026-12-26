"""把高光片段切成 9:16 竖屏短片：模糊背景 + 原画居中 + 顶部标题条。"""

from __future__ import annotations

import os
import subprocess

from .media import ffmpeg, ffmpeg_caps

_FONT_CANDIDATES = [
    os.environ.get("HLC_FONT", ""),
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def find_font() -> str:
    for p in _FONT_CANDIDATES:
        if p and os.path.exists(p):
            return p
    return ""


def safe_text(t: str, n: int = 16) -> str:
    """drawtext 里能安全用的短文本（去掉会破坏滤镜语法的字符）。"""
    for ch in ":'\"%\\[]{},；;":
        t = (t or "").replace(ch, "")
    return (t or "").strip()[:n]


def _esc_font(path: str) -> str:
    return path.replace("\\", "/").replace(":", "\\:")


def cut_vertical(src: str, start: float, out: str, length: float = 34,
                 title: str = "", width: int = 1080, height: int = 1920) -> tuple[bool, str]:
    """切一条竖屏短片。start 是成片开头（秒），长 length 秒。"""
    graph = (
        "[0:v]split=2[bg][fg];"
        f"[bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},boxblur=24:2[bgb];"
        f"[fg]scale={width}:-2[fgs];"
        "[bgb][fgs]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v0]"
    )
    title = safe_text(title)
    font = find_font()
    last = "[v0]"
    # 缺 drawtext 滤镜的精简版 ffmpeg 也能切片，只是不叠标题条
    if title and font and ffmpeg_caps(ffmpeg()).get("drawtext"):
        graph += (f";[v0]drawtext=fontfile='{_esc_font(font)}':text='{title}':fontcolor=white:"
                  f"fontsize=44:box=1:boxcolor=black@0.45:boxborderw=16:"
                  f"x=(w-text_w)/2:y=100[v]")
        last = "[v]"
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error",
           "-ss", f"{max(0.0, start):.1f}", "-t", f"{length:.1f}", "-i", src,
           "-filter_complex", graph,
           "-map", last, "-map", "0:a?",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-r", "30",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-y", out]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        return False, (r.stderr or "")[-400:]
    return True, ""
