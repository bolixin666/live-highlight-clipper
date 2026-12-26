"""弹幕清洗与直播间体检（可选信号）。

输入 JSON 格式（list）：
    [{"t": 12.3, "text": "昵称：哈哈哈哈"}, ...]
`t` 是相对视频开头的秒数；`text` 是弹幕原始文本（抖音网页端会带「昵称：内容」）。
没弹幕也能跑：所有弹幕类信号自动变成 0。
"""

from __future__ import annotations

import json

EMO_WORDS = ["哈哈", "笑死", "666", "牛", "卧槽", "绝了", "离谱", "破防", "泪目", "急了",
             "牛批", "牛逼", "好家伙", "绷不住", "笑不活", "麻了", "啊这", "就这", "？？", "！！"]
SYS_PAT = ("送出", "点亮粉丝团", "加入粉丝团", "为主播", "关注了主播", "分享了直播间", "加入了直播间")
LOTTERY = ("中", "抽", "福袋", "奖")
TRADE = ("多少钱", "链接", "几号", "包邮", "券", "多少", "好看", "码", "厚", "尺码", "拍", "发货")


def load_danmaku(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = data.get("danmaku") or data.get("data") or []
    out = []
    for d in data:
        try:
            out.append({"t": float(d["t"]), "text": str(d.get("text", ""))})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def clean_dm(dm: list[dict]):
    """只留「昵称：内容」结构的真弹幕，送礼/进场/页面 UI 单独计数。

    抖音直播间里真弹幕一定带全角冒号，送礼进场（XX来了 / 送出 xx）和页面
    UI 文案（私信加载中… / 壁纸 / 通知）都没有，用这一条结构规则就能一次过掉。
    """
    msgs, gifts = [], []
    for d in dm:
        t = " ".join((d.get("text") or "").split())
        flat = t.replace(" ", "")
        if not flat:
            continue
        if any(k in flat for k in SYS_PAT) or flat.endswith("来了") or "灯牌" in flat:
            gifts.append(int(d.get("t", 0)))
            continue
        if "：" not in flat:
            continue
        who, _, body = flat.partition("：")
        if not body or len(who) > 24:
            continue
        msgs.append({"t": float(d.get("t", 0)), "text": body, "who": who})
    return msgs, gifts


def room_verdict(msgs: list[dict], gifts: list[int], seconds: float) -> dict:
    """直播间切片适配度体检：冷场房、抽奖房、货架房直接劝退。"""
    total = len(msgs) + len(gifts)
    chat = len(msgs) / max(1, total)
    lot = sum(1 for m in msgs if any(k in m["text"] for k in LOTTERY)) / max(1, len(msgs))
    trade = sum(1 for m in msgs if any(k in m["text"] for k in TRADE)) / max(1, len(msgs))
    per_min = len(msgs) / max(0.1, seconds / 60)
    tips = []
    if per_min < 15:
        tips.append("选手偏冷：真弹幕每分钟不足 15 条，切出来大概率没量")
    if lot > 0.3:
        tips.append(f"抽奖房嫌疑：{lot:.0%} 弹幕在喊「中」，密度是抽奖刷的，不是情绪")
    if trade > 0.35:
        tips.append(f"货架房：{trade:.0%} 弹幕是「多少钱/链接/好看」，只有交易没有情绪")
    if chat < 0.35:
        tips.append(f"聊天真实度低：{1 - chat:.0%} 是送礼/进场")
    return {"per_min": round(per_min, 1), "lottery": round(lot, 2),
            "trade": round(trade, 2), "chat_ratio": round(chat, 2), "tips": tips}
