"""命令行入口：hlclip 视频.mp4 [选项] / hlclip enroll 参考1 参考2 ... -o voice.npy"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

from . import __version__


def log(msg: str) -> None:
    print(msg, flush=True)


def _title_of(rep_text: str, rep: int) -> str:
    return rep_text if rep >= 3 else ""


def _run(args) -> int:
    from .audio import loudness_env
    from .cutter import cut_vertical
    from .danmaku import clean_dm, load_danmaku, room_verdict
    from .expression import expression_env
    from .media import probe
    from .scoring import pick_peaks, score_windows
    from .voice import voice_env

    if not os.path.exists(args.video):
        log(f"✗ 找不到视频文件：{args.video}")
        return 2

    w, h, dur = probe(args.video)
    seconds = int(dur)
    if seconds < args.window + 5:
        log(f"✗ 视频太短（{seconds}s），至少要比窗口 {args.window}s 长 5 秒")
        return 2
    log(f"输入：{args.video}")
    log(f"时长 {seconds}s ｜ 分辨率 {w}×{h} ｜ {__version__}")

    # 1) 弹幕（可选）
    msgs, gifts = [], []
    if args.danmaku:
        dm = load_danmaku(args.danmaku)
        msgs, gifts = clean_dm(dm)
        v = room_verdict(msgs, gifts, seconds)
        log(f"弹幕事件 {len(dm)} 条 → 真弹幕 {len(msgs)} 条 / 送礼进场 {len(gifts)} 次 ｜ 每分钟 {v['per_min']} 条")
        for t in v["tips"]:
            log(f"⚠ {t}")
    else:
        log("没提供弹幕（--danmaku），只用画面和声音信号打分")

    # 2) 音量包络
    env = loudness_env(args.video)
    log(f"音频包络 {len(env)} 个采样点")

    # 3) 表情信号（主角区域可选）
    roi = None
    if args.hero_box:
        try:
            bx, by, bw, bh = [int(x) for x in args.hero_box.split(",")]
            k = 1.8
            nw, nh = int(bw * k), int(bh * k)
            nx = max(0, min(w - nw, int(bx + bw / 2 - nw / 2)))
            ny = max(0, min(h - nh, int(by + bh / 2 - nh / 2)))
            roi = (nx, ny, nw, nh)
            log(f"主角通道：表情只识别区域 {roi}（人脸框 {args.hero_box} 外扩 1.8 倍）")
            log(f"主角脸占画面 {bw * bh / (w * h):.1%}（高赞切片是主角近景特写；多人远景 <2% 建议换时段）")
        except Exception as e:  # noqa: BLE001
            log(f"⚠ --hero-box 解析失败（{e}），退回整帧")

    expr, expr_lbl = None, None
    if not args.no_face:
        expr, expr_lbl, einfo = expression_env(args.video, seconds, win=args.window, roi=roi, log=log)
        if expr:
            log(f"表情信号{'（主角通道）' if roi else ''}：人脸命中 {einfo['hit']:.0%}，峰值 {einfo['peak']}，p90 {einfo['p90']}")
            log("  表情峰：" + "、".join(f"{t}s({v} {lb})" for t, v, lb in einfo["top"]))
        else:
            log(f"表情信号未启用：{einfo.get('disabled') or einfo}")

    # 4) 主角声纹（可选）
    voice = None
    if args.voice_template and not args.no_voice:
        voice = voice_env(args.video, seconds, args.voice_template, log=log)
        if voice:
            vs = sorted(v for v in voice if v > 0) or [0.0]
            log(f"主角声纹信号：p50={vs[len(vs) // 2]:.2f} p90={vs[int(len(vs) * 0.9)]:.2f} max={vs[-1]:.2f}")
            topv = sorted(range(len(voice)), key=lambda i: -voice[i])[:5]
            log("  声纹峰：" + "、".join(f"{i}s({voice[i]:.2f})" for i in sorted(topv)))

    # 5) 打分 + 挑峰
    rows = score_windows(msgs, gifts, env, seconds, expr=expr, expr_lbl=expr_lbl,
                         win=args.window, step=args.step, hero_name=args.hero_name, voice=voice)
    peaks = pick_peaks(rows, args.top, min_gap=args.min_gap, keep=args.keep)

    log("候选热点（按分数排序）：")
    for r in rows[:8]:
        log(f"  {r['start']:>4.0f}s 分{r['score']:>6} ｜ {r['reason']}")
    log("入选：")
    if not peaks:
        log("  （没有窗口达到及格线，宁缺毋滥：换一段素材或降低窗口/放宽信号）")
    for r in peaks:
        log(f"  {r['start']:>4.0f}s 分{r['score']:>6} ｜ {r['reason']}")

    # 6) 出片（--dry-run 只打分，不建目录、不写文件）
    if not args.dry_run:
        os.makedirs(args.out, exist_ok=True)
    done = 0
    report = [f"# 直播高光切片报告", "",
              f"- 输入：`{os.path.basename(args.video)}`",
              f"- 时长 / 分辨率：{seconds}s / {w}×{h}",
              f"- 弹幕：{len(msgs)} 条真弹幕，{len(gifts)} 次送礼进场" if args.danmaku else "- 弹幕：未提供",
              f"- 信号：音量 ✅ ｜ 表情 {'✅' if expr else '—'} ｜ 声纹 {'✅' if voice else '—'}",
              f"- 参数：窗口 {args.window}s / 步进 {args.step}s / 成片 {args.length}s / 最小间隔 {args.min_gap}s / 及格线 {args.keep:.0%}",
              "", "## 候选（前 8）", ""]
    for r in rows[:8]:
        report.append(f"- {r['start']}s 分 {r['score']} ｜ {r['reason']}")
    report += ["", "## 入选", ""]

    for i, r in enumerate(peaks, 1):
        s = max(0.0, r["start"] - 2.0)   # 钩子前置：爆点落在开头 2 秒内
        out = os.path.join(args.out, f"clip{i:02d}_{int(s)}s.mp4")
        if args.dry_run:
            log(f"[dry-run] 将切出 {out}（峰值 {r['start']}s 分 {r['score']}）")
            report.append(f"- clip{i:02d}：{s:.0f}s 起（峰值 {r['start']}s），分 {r['score']}，{r['reason']}")
            continue
        label = _title_of(r.get("rep_text", ""), r.get("rep", 0))
        ok, err = cut_vertical(args.video, s, out, length=args.length, title=label)
        if ok:
            done += 1
            log(f"✓ {os.path.basename(out)} ｜ 分{r['score']}")
            seg = [m["text"] for m in msgs if s <= m["t"] <= s + args.length]
            if seg:
                with open(os.path.join(args.out, f"clip{i:02d}_弹幕.txt"), "w", encoding="utf-8") as f:
                    f.write("\n".join(seg))
            report.append(f"- clip{i:02d}：{s:.0f}s 起（峰值 {r['start']}s），分 {r['score']}，{r['reason']}")
            if seg:
                report.append(f"  - 窗口弹幕：{' / '.join(seg[:12])}")
        else:
            log(f"✗ clip{i:02d} 失败：{err}")
            report.append(f"- clip{i:02d} 切片失败：{err}")

    if not args.dry_run:
        with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(report) + "\n")
        with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as f:
            json.dump({"input": os.path.abspath(args.video), "seconds": seconds,
                       "size": [w, h], "signals": {"expr": bool(expr), "voice": bool(voice)},
                       "params": {"window": args.window, "step": args.step, "length": args.length,
                                  "min_gap": args.min_gap, "keep": args.keep, "top": args.top},
                       "candidates": rows[:50], "picked": peaks}, f, ensure_ascii=False, indent=1)
        log(f"\n完成：{done}/{len(peaks)} 条，输出目录 {os.path.abspath(args.out)}")
    return 0


def _enroll(args) -> int:
    from .voice import enroll_voice
    try:
        enroll_voice(args.refs, args.out, name=args.name, log=log)
    except Exception as e:  # noqa: BLE001
        log(f"✗ 声纹注册失败：{e}")
        return 1
    return 0


def _doctor(_args) -> int:
    """自检：核心依赖能不能跑、可选信号能不能开、缺什么。"""
    import importlib.util

    from .expression import model_path

    rows: list[tuple[str, str, str]] = []

    def add(status: str, name: str, detail: str) -> None:
        rows.append((status, name, detail))

    py_ok = sys.version_info >= (3, 10)
    add("✓" if py_ok else "✗", "Python", f"{sys.version.split()[0]}（需要 ≥3.10）")

    try:
        from .media import ffmpeg, ffmpeg_caps
        caps = ffmpeg_caps(ffmpeg())
        add("✓" if caps.get("s16le") else "✗", "ffmpeg(s16le)", ffmpeg())
        add("✓" if caps.get("drawtext") else "⚠", "ffmpeg(drawtext)",
            "可用，能叠标题条" if caps.get("drawtext") else "缺失：成片不叠标题条，其余不受影响")
    except Exception as e:  # noqa: BLE001
        add("✗", "ffmpeg(s16le)", str(e))
    try:
        from .media import ffprobe
        add("✓", "ffprobe", ffprobe())
    except Exception as e:  # noqa: BLE001
        add("✗", "ffprobe", str(e))

    for mod, name, required, note in (
        ("numpy", "numpy（核心）", True, "核心依赖，必装"),
        ("mediapipe", "mediapipe（表情信号）", False, "可选，没装自动跳过表情"),
        ("torch", "torch（声纹依赖）", False, "可选，没装自动跳过声纹"),
        ("resemblyzer", "resemblyzer（声纹信号）", False, "可选，没装自动跳过声纹"),
        ("playwright", "playwright（直播录制脚本）", False, "可选，只影响录播脚本"),
    ):
        ok = importlib.util.find_spec(mod) is not None
        add("✓" if ok else ("✗" if required else "⚠"), name,
            "已安装" if ok else f"未安装：{note}")

    try:
        from .cutter import find_font
        font = find_font()
    except Exception:  # noqa: BLE001
        font = ""
    add("✓" if font else "⚠", "中文字体", font or "没找到中文字体，成片不叠标题条（可用 HLC_FONT 指定字体文件）")

    mp = model_path()
    ok_model = os.path.exists(mp) and os.path.getsize(mp) > 100_000
    add("✓" if ok_model else "⚠", "表情模型",
        f"{mp}（已缓存）" if ok_model else
        f"{mp}（未缓存：首次开表情会下载；下不动可手动放置后用 HLC_MODEL_PATH 指定）")

    log(f"hlclip {__version__} 自检：")
    for status, name, detail in rows:
        log(f"  {status} {name}：{detail}")
    fails = [r for r in rows if r[0] == "✗"]
    warns = [r for r in rows if r[0] == "⚠"]
    if fails:
        log(f"\n✗ 自检未通过：{len(fails)} 项核心依赖缺失，按上面的提示补齐")
        return 1
    log(f"\n✓ 自检通过：核心依赖齐全，可以切片（可选信号缺 {len(warns)} 项，会自动降级）")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="hlclip",
        description="直播高光切片：多信号找「有节目效果」的片段，一键切成竖屏短片。"
                    "子命令 enroll 用来注册主播声纹。",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    # hlclip <video> ...（默认命令，不用写子命令名）
    r = sub.add_parser("run", help="给一段视频找高光并切片（默认）")
    r.add_argument("video", help="视频文件：直播回放 / 录屏 / 切片素材都可以")
    r.add_argument("--top", type=int, default=3, help="最多出几条（默认 3）")
    r.add_argument("--length", type=float, default=34, help="每条成片时长秒（默认 34）")
    r.add_argument("--min-gap", type=float, default=45, help="两个热点最小间隔秒（默认 45）")
    r.add_argument("-o", "--out", default="highlights", help="输出目录（默认 ./highlights）")
    r.add_argument("--danmaku", default="", help="弹幕 JSON：[{t: 秒, text: '昵称：内容'}]，可选")
    r.add_argument("--hero-name", default="", help="主角名字：弹幕里点名他的条数作为加分信号")
    r.add_argument("--hero-box", default="", help="主角人脸框 x,y,w,h（整帧像素）：只在这个区域识别表情")
    r.add_argument("--voice-template", default="", help="主角声纹模板 .npy（hlclip enroll 生成）")
    r.add_argument("--no-face", action="store_true", help="关闭表情信号")
    r.add_argument("--no-voice", action="store_true", help="关闭声纹信号")
    r.add_argument("--window", type=int, default=10, help="打分窗口秒（默认 10）")
    r.add_argument("--step", type=int, default=1, help="窗口步进秒（默认 1）")
    r.add_argument("--keep", type=float, default=0.6, help="及格线：头名分数的比例（默认 0.6）")
    r.add_argument("--dry-run", action="store_true", help="只打分列候选，不切视频")
    r.set_defaults(func=_run)

    # hlclip enroll ref1 ref2 ... -o voice.npy
    e = sub.add_parser("enroll", help="用 2~5 段主播本人说话的音/视频注册声纹模板")
    e.add_argument("refs", nargs="+", help="参考素材：切片 / 录屏 / wav / mp3 都行")
    e.add_argument("-o", "--out", default="voiceprint.npy", help="输出模板路径（默认 voiceprint.npy）")
    e.add_argument("--name", default="", help="主播名字（只写进 json 备注）")
    e.set_defaults(func=_enroll)

    # hlclip doctor：一条命令看缺什么
    d = sub.add_parser("doctor", help="自检：ffmpeg / 依赖 / 字体 / 表情模型，一键看缺什么")
    d.set_defaults(func=_doctor)
    return ap


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # 支持 `hlclip video.mp4 ...` 这种不带子命令的「一键」写法（选项写在前面也行）
    if not argv or argv[0] not in ("run", "enroll", "doctor", "-h", "--help", "--version"):
        argv = ["run"] + argv
    ap = build_parser()
    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    t0 = time.time()
    rc = args.func(args)
    log(f"用时 {time.time() - t0:.1f}s")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
