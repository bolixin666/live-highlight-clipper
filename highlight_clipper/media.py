"""ffmpeg / ffprobe 查找、能力探测与视频探测。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from functools import lru_cache


def _listing(exe: str, flag: str) -> str:
    try:
        r = subprocess.run([exe, "-hide_banner", flag], capture_output=True,
                           text=True, timeout=15, errors="replace")
        return r.stdout or ""
    except Exception:  # noqa: BLE001
        return ""


def _has_s16le(exe: str) -> bool:
    """判断 ffmpeg 是否完整版：精简版/残缺版连 s16le 输出都没有，后面的算法都用不了。"""
    return "s16le" in _listing(exe, "-muxers")


@lru_cache(maxsize=8)
def ffmpeg_caps(exe: str) -> dict:
    """探测 ffmpeg 能力：s16le 输出（必需）、drawtext 滤镜（叠标题条用，可选）。"""
    return {
        "s16le": "s16le" in _listing(exe, "-muxers"),
        "drawtext": "drawtext" in _listing(exe, "-filters"),
    }


def _find(env_var: str, exe: str) -> str:
    p = os.environ.get(env_var, "").strip('" ')
    if p and os.path.exists(p):
        if exe == "ffmpeg" and not _has_s16le(p):
            raise RuntimeError(f"{env_var} 指向的 ffmpeg 是残缺版（没有 s16le 输出），请换完整版。")
        return p
    w = shutil.which(exe)
    if w:
        if exe == "ffmpeg" and not _has_s16le(w):
            raise RuntimeError(
                "PATH 里的 ffmpeg 是精简版（没有 s16le 输出），"
                "请安装完整版 ffmpeg（含 libx264、freetype），或用环境变量 FFMPEG_PATH 指定完整版路径。")
        return w
    raise RuntimeError(
        f"找不到 {exe}。请先安装 ffmpeg（含 ffprobe）并加入 PATH，"
        f"或用环境变量 {env_var} 指定完整路径。"
    )


@lru_cache(maxsize=1)
def ffmpeg() -> str:
    return _find("FFMPEG_PATH", "ffmpeg")


@lru_cache(maxsize=1)
def ffprobe() -> str:
    return _find("FFPROBE_PATH", "ffprobe")


def probe(path: str) -> tuple[int, int, float]:
    """返回 (宽, 高, 时长秒)。"""
    r = subprocess.run(
        [ffprobe(), "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,width,height", "-of", "json", path],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe 失败：{r.stderr[-300:]}")
    j = json.loads(r.stdout or "{}")
    try:
        dur = float(j.get("format", {}).get("duration") or 0)
    except ValueError:
        dur = 0.0
    w = h = 0
    for s in j.get("streams", []):
        if s.get("codec_type") == "video":
            w, h = int(s.get("width") or 0), int(s.get("height") or 0)
            break
    if not w or not h:
        raise RuntimeError("没找到视频流，确认输入是带画面的视频文件。")
    return w, h, dur
