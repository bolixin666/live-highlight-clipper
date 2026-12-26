"""多信号打分：把每条信号做稳健 z 分后加权，找出「有节目效果」的窗口。

核心信号（有表情/声纹时）：
    0.24 弹幕突增 + 0.20 音量峰 + 0.16 表情爆发 + 0.16 声纹命中
    + 0.10 情绪词 + 0.06 短句刷屏 + 0.03 送礼进场 + 0.05 点名主角
    + 0.14 共振（主角先炸 → 弹幕跟上）

只有弹幕+音量时退回老权重：0.35 弹幕 + 0.30 音量 + 0.20 情绪词
    + 0.12 刷屏 + 0.08 送礼 + 0.12 点名。

三条规则：
  1. 独句率惩罚：同一句话刷满屏（水军/复制话术）不是高潮，分乘以 0.55~1.0；窗口里没有弹幕时不惩罚
  2. 准入放宽：弹幕少不要紧，主角表情/声纹/音量爆了也算（观众打字有 1~3 秒延迟）
  3. 及格线：只有分数 ≥ 头名 60% 的窗口才出片（宁缺毋滥）
"""

from __future__ import annotations

from .danmaku import EMO_WORDS


def _med(xs):
    s = sorted(xs)
    return s[len(s) // 2] if s else 0


def _mad(xs):
    m = _med(xs)
    return _med([abs(x - m) for x in xs]) or 1


def _z(v, xs):
    """稳健 z 分（中位数/MAD），裁剪到 ±3，避免个别离群值把分数拉爆。"""
    z = (v - _med(xs)) / _mad(xs)
    return max(-3.0, min(3.0, z))


def score_windows(msgs, gifts, env, seconds: int, expr=None, expr_lbl=None,
                  win: int = 10, step: int = 1, hero_name: str = "", voice=None):
    """返回按分数从高到低排序的 [{start, score, reason, ...}]。

    msgs:   [{"t": 秒, "text": 弹幕内容}]，可为空
    gifts:  [送礼/进场时间戳]，可为空
    env:    loudness_env 的输出（每 hop 秒一个 RMS）
    expr:   expression_env 的 per_sec（可为 None）
    voice:  voice_env 的 per_sec（可为 None）
    """
    has_expr = bool(expr)
    has_voice = bool(voice)
    rate, emo, gift_n, rep_n, rep_txt, loud, div, call = [], [], [], [], [], [], [], []
    for s in range(0, max(1, seconds - win), step):
        seg = [m for m in msgs if s <= m["t"] < s + win]
        g = sum(1 for t in gifts if s <= t < s + win)
        e = sum(1 for m in seg if any(w in m["text"] for w in EMO_WORDS))
        cc = sum(1 for m in seg if hero_name and hero_name in m["text"])
        cnt = {}
        for m in seg:
            # 只把「短句」或「带情绪」的重复算成刷屏；主播/机器人复制长促单话术不算
            if len(m["text"]) > 8 and not any(w in m["text"] for w in EMO_WORDS):
                continue
            cnt[m["text"]] = cnt.get(m["text"], 0) + 1
        top = max(cnt.items(), key=lambda x: x[1]) if cnt else ("", 0)
        a0, a1 = int(s / 0.5), int((s + win) / 0.5)
        pk = max(env[a0:a1]) if env[a0:a1] else 0
        rate.append(len(seg))
        emo.append(e)
        gift_n.append(g)
        rep_n.append(top[1])
        rep_txt.append(top[0])
        loud.append(pk)
        # 窗口里没有弹幕时记 1.0（不惩罚）；只有真有弹幕才看独句率
        div.append(len({m["text"] for m in seg}) / len(seg) if seg else 1.0)
        call.append(cc)

    starts = list(range(0, max(1, seconds - win), step))
    # expr 来自 expression_env：expr[s] 本身就是「从 s 秒起 win 秒窗口」的峰值，
    # 所以按窗口起点 s 取（不能用枚举下标 i，否则 --step>1 时错位）；voice 仍未分窗，按 [s, s+win) 取峰值
    ex_seq = [expr[s] if s < len(expr) else 0.0 for s in starts] if has_expr else []
    ex_lbl = [expr_lbl[s] if expr_lbl and s < len(expr_lbl) else ""
              for s in starts] if has_expr else []
    v_seq = [max(seg_v) if seg_v else 0.0
             for seg_v in (voice[s:s + win] for s in starts)] if has_voice else []

    rows = []
    for i, s in enumerate(starts):
        zr = _z(rate[i], rate)
        zl = _z(loud[i], loud)
        ze = _z(ex_seq[i], ex_seq) if has_expr else 0.0
        zv = _z(v_seq[i], v_seq) if has_voice else 0.0
        zemo = _z(emo[i], emo)
        zrep = _z(rep_n[i], rep_n)
        zgift = _z(gift_n[i], gift_n)
        zcall = _z(call[i], call) if hero_name else 0.0
        if has_expr or has_voice:
            # 共振：主角先导信号（表情 0.40 / 声纹 0.35 / 音量 0.25）加权平均 × 弹幕响应
            num, den = 0.25 * zl, 0.25
            if has_expr:
                num += 0.40 * ze
                den += 0.40
            if has_voice:
                num += 0.35 * zv
                den += 0.35
            lead = min(1.0, max(0.0, (num / den) / 2))
            resp = min(1.0, max(0.0, zr / 2))
            res = 3.0 * lead * resp
            z = (0.24 * zr + 0.20 * zl + 0.16 * ze + 0.16 * zv + 0.10 * zemo
                 + 0.06 * zrep + 0.03 * zgift + 0.05 * zcall + 0.14 * res)
        else:
            z = (0.35 * zr + 0.30 * zl + 0.20 * zemo + 0.12 * zrep + 0.08 * zgift
                 + 0.12 * zcall)
        # 多样性惩罚：只有窗口里真有弹幕、且同一句话被刷满屏（水军/战队号复制话术）才打折
        if rate[i]:
            z *= 0.55 + 0.45 * min(1.0, div[i] / 0.7)
        if s < 3:
            continue
        dm_ok = rate[i] >= max(6, _med(rate) * 1.3)
        ex_ok = has_expr and ze >= 1.2
        v_ok = has_voice and zv >= 1.2
        ld_ok = zl >= 1.2
        if not (dm_ok or ex_ok or v_ok or ld_ok):
            continue
        bits = [f"弹幕{rate[i]}条/{win}s"]
        if call[i]:
            bits.append(f"点名{hero_name}×{call[i]}")
        if has_voice and zv >= 0.8:
            bits.append(f"主角声纹{v_seq[i]:.2f}({zv:+.1f})")
        if has_expr and ze >= 0.8:
            lb = ex_lbl[i] if i < len(ex_lbl) else ""
            bits.append(f"表情爆发{ze:+.1f}" + (f"({lb})" if lb else ""))
        if zl >= 1.0:
            bits.append(f"音量峰{zl:+.1f}")
        if emo[i]:
            bits.append(f"情绪词{emo[i]}")
        if rep_n[i] >= 3:
            bits.append(f"刷屏「{rep_txt[i][:10]}」×{rep_n[i]}")
        if gift_n[i]:
            bits.append(f"送礼进场{gift_n[i]}")
        if rate[i] and div[i] < 0.3:
            bits.append(f"话术重复(独句率{div[i]:.0%})")
        if not dm_ok:
            bits.append("弹幕滞后(先导信号)")
        rows.append({"start": s, "score": round(z * 10, 1), "rate": rate[i],
                     "rep": rep_n[i], "rep_text": rep_txt[i], "loud": loud[i],
                     "expr": ex_seq[i] if has_expr else 0,
                     "reason": " · ".join(bits)})
    rows.sort(key=lambda r: -r["score"])
    return rows


def pick_peaks(rows: list[dict], top: int, min_gap: int = 45, keep: float = 0.6):
    """只留够格的：分数不低于头名 60%，且两个热点至少隔 min_gap 秒。"""
    if not rows:
        return []
    floor = max(rows, key=lambda r: r["score"])["score"] * keep
    picked = []
    for r in rows:
        if r["score"] < floor:
            continue
        if any(abs(r["start"] - p["start"]) < min_gap for p in picked):
            continue
        picked.append(r)
        if len(picked) >= top:
            break
    return sorted(picked, key=lambda p: p["start"])
