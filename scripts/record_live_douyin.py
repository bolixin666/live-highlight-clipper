#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""（可选）录制抖音直播间 + 采弹幕，产出的目录可以直接喂给 hlclip。

用法：
    pip install playwright && playwright install chromium
    python scripts/record_live_douyin.py --room 123456789 --minutes 5 --out my_record

输出：
    my_record/full.mp4
    my_record/danmaku.json   [{"t": 秒, "text": "昵称：内容"}, ...]
    my_record/meta.json

说明：抖音网页结构随时可能改版，页面抓不到流 / 弹幕时脚本会直接报错退出。
请只录制你有权使用的内容，并遵守平台规则。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

from highlight_clipper.media import ffmpeg

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0")


async def collect(room_id: str, seconds: int, rec_path: str, cookie: str):
    from playwright.async_api import async_playwright

    if not os.path.exists(cookie):
        raise SystemExit(f"找不到登录态文件：{cookie}（先 --cookie 指定浏览器 storage_state）")
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True)
        ctx = await b.new_context(storage_state=cookie, viewport={"width": 1600, "height": 1000}, user_agent=UA)
        p = await ctx.new_page()

        streams: list[str] = []

        async def on_req(req):
            u = req.url
            if ".flv" in u and u not in streams:
                streams.append(u)

        p.on("request", lambda r: asyncio.create_task(on_req(r)))
        await p.goto(f"https://live.douyin.com/{room_id}", wait_until="domcontentloaded", timeout=45000)
        await p.wait_for_timeout(6000)
        if not streams:
            await p.wait_for_timeout(5000)
        if not streams:
            await b.close()
            raise SystemExit("✗ 没抓到拉流地址（可能未开播 / 需要重新登录 / 被风控）")
        url = streams[0]
        print(f"✓ 拉流地址已获取（{len(streams)} 个候选）", flush=True)

        rec_start = time.time()
        ff = subprocess.Popen(
            [ffmpeg(), "-hide_banner", "-loglevel", "error", "-user_agent", UA,
             "-i", url, "-t", str(seconds), "-c", "copy", "-y", rec_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        await p.evaluate("""() => {
          window.__dm = []; window.__t0 = Date.now();
          const keep = t => t && t.length > 1 && t.length < 60;
          const push = t => { if (keep(t)) window.__dm.push({t:(Date.now()-window.__t0)/1000, text:t.slice(0,50)}); };
          new MutationObserver(ms => {
            for (const m of ms) for (const n of m.addedNodes) {
              if (n && n.nodeType === 1) push((n.innerText||'').trim());
            }
          }).observe(document.body, {childList:true, subtree:true});
        }""")
        dm_wall0 = time.time()
        title = await p.title()
        await p.wait_for_timeout(seconds * 1000)
        dm = await p.evaluate("() => window.__dm || []")
        await b.close()
        try:
            ff.wait(timeout=30)
        except subprocess.TimeoutExpired:
            ff.kill()
    return title, dm, rec_start, dm_wall0


def main() -> int:
    ap = argparse.ArgumentParser(description="录制抖音直播间 + 弹幕（可选工具）")
    ap.add_argument("--room", required=True, help="直播间 web_rid（直播间网址 live.douyin.com/ 后面的那串数字）")
    ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--out", default="record")
    ap.add_argument("--cookie", default=os.path.expanduser("~/.dy/cookies/default.json"),
                    help="playwright storage_state 登录态文件")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    rec = os.path.join(args.out, "full.mp4")
    seconds = int(args.minutes * 60)
    title, dm, rec_start, dm_wall0 = asyncio.run(collect(args.room, seconds, rec, args.cookie))
    offset = dm_wall0 - rec_start
    for d in dm:
        d["t"] = round(d["t"] + offset, 2)
    with open(os.path.join(args.out, "danmaku.json"), "w", encoding="utf-8") as f:
        json.dump(dm, f, ensure_ascii=False)
    with open(os.path.join(args.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"title": title, "offset": round(offset, 2), "room": args.room}, f, ensure_ascii=False)
    print(f"✓ 录制完成：{rec}（{seconds}s，弹幕事件 {len(dm)} 条）-> {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
