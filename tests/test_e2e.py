"""端到端：用 ffmpeg 合成一段带响度峰的小视频，跑真实 CLI（自检 / dry-run / 切片 / 报告）。

CI 只装核心依赖（numpy），正好覆盖「没装 mediapipe / torch 时自动降级」的路径。
没有带 libx264 的完整版 ffmpeg 时整组跳过。
"""

import json
import os
import subprocess
import sys

import pytest


def _ffmpeg_ready():
    try:
        from highlight_clipper.media import ffmpeg

        exe = ffmpeg()
    except Exception:  # noqa: BLE001
        return None
    r = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True,
                       text=True, errors="replace", timeout=30)
    return exe if "libx264" in (r.stdout or "") else None


@pytest.fixture(scope="module")
def synth_video(tmp_path_factory):
    exe = _ffmpeg_ready()
    if not exe:
        pytest.skip("需要带 libx264 的完整版 ffmpeg")
    d = tmp_path_factory.mktemp("hlc_e2e")
    out = d / "synth.mp4"
    # 40 秒合成画面；背景音量缓慢起伏，16~24s 明显变响（制造一个可识别的音量峰）
    cmd = [
        exe, "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=40",
        "-f", "lavfi", "-i",
        "aevalsrc='0.02*(1+0.8*sin(2*PI*t/36))*(1+8*between(t,16,24))*sin(2*PI*440*t)':s=16000:d=40",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=120)
    if r.returncode != 0:
        pytest.skip("无法合成测试视频：" + (r.stderr or "")[-200:])
    return out


@pytest.fixture(scope="module")
def synth_danmaku(tmp_path_factory):
    """17 条互不重复的真弹幕，集中在 16~24s（每秒 2 条）。"""
    d = tmp_path_factory.mktemp("hlc_danmaku")
    p = d / "danmaku.json"
    data = [{"t": 16.0 + i * 0.5, "text": f"观众{i}：哈哈{i}"} for i in range(17)]
    data.append({"t": 17.0, "text": "路人甲 来了"})
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def _cli(*args):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, "-m", "highlight_clipper", *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=300)


def test_cli_doctor_passes_with_core_deps():
    try:
        from highlight_clipper.media import ffmpeg, ffprobe

        ffmpeg()
        ffprobe()
    except Exception:  # noqa: BLE001
        pytest.skip("环境里没有可用的 ffmpeg/ffprobe，跳过 doctor 通过用例")
    r = _cli("doctor")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "自检通过" in r.stdout
    assert "ffmpeg(s16le)" in r.stdout


def test_cli_doctor_fails_without_ffmpeg():
    """没有 ffmpeg 时 doctor 必须明确报未通过（返回 1），不能假装通过。"""
    env = dict(os.environ)
    env.pop("FFMPEG_PATH", None)
    env.pop("FFPROBE_PATH", None)
    env["PATH"] = ""
    env["Path"] = ""  # Windows 下 PATH 的大小写
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run([sys.executable, "-m", "highlight_clipper", "doctor"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, timeout=120)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "自检未通过" in r.stdout
    assert "ffmpeg(s16le)" in r.stdout


def test_cli_dry_run_loudness_only(synth_video, tmp_path):
    """不给弹幕、关掉表情/声纹：只靠音量也能列出候选（降级路径）。"""
    r = _cli("run", str(synth_video), "--no-face", "--no-voice",
             "--dry-run", "-o", str(tmp_path / "dry"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "将切出" in r.stdout
    assert "音量峰" in r.stdout
    assert not (tmp_path / "dry").exists()


def test_cli_end_to_end_cut_and_report(synth_video, synth_danmaku, tmp_path):
    from highlight_clipper.media import probe

    out = tmp_path / "out"
    r = _cli("run", str(synth_video), "--no-face", "--no-voice",
             "--danmaku", str(synth_danmaku),
             "--top", "1", "--length", "12", "--min-gap", "14", "-o", str(out))
    assert r.returncode == 0, r.stdout + r.stderr

    clips = sorted(p for p in out.iterdir() if p.suffix == ".mp4")
    assert len(clips) == 1, r.stdout
    w, h, dur = probe(str(clips[0]))
    assert (w, h) == (1080, 1920)
    assert 11.0 <= dur <= 13.0

    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert rep["picked"], rep
    picked = rep["picked"][0]
    assert "条/10s" in picked["reason"]
    assert "情绪词" in picked["reason"]
    assert "话术重复" not in picked["reason"]
    # 弹幕峰在 16~24s：成片从峰值窗口前 2s 开始切
    assert 8 <= picked["start"] <= 20

    md = (out / "report.md").read_text(encoding="utf-8")
    assert "## 入选" in md and "clip01" in md
    # 落盘弹幕 txt（标题条用重复句，这里应有窗口弹幕）
    assert any(p.name.endswith("_弹幕.txt") for p in out.iterdir())
