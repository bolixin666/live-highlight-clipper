from highlight_clipper.danmaku import clean_dm, room_verdict
from highlight_clipper.scoring import _z, pick_peaks, score_windows


def test_z_is_robust_and_capped():
    xs = [1, 2, 3, 4, 5]
    assert _z(100, xs) == 3.0
    assert _z(-100, xs) == -3.0


def test_clean_dm_filters_gifts_ui_and_keeps_real_chat():
    dm = [
        {"t": 1.0, "text": "小明：哈哈哈"},
        {"t": 2.0, "text": "张三 来了"},
        {"t": 3.0, "text": "李四送出 小心心"},
        {"t": 4.0, "text": "没有冒号的页面文案"},
        {"t": 5.0, "text": "王五：这操作绝了"},
    ]
    msgs, gifts = clean_dm(dm)
    assert [m["text"] for m in msgs] == ["哈哈哈", "这操作绝了"]
    assert len(gifts) == 2


def test_room_verdict_flags_cold_room():
    v = room_verdict([], [], 300)
    assert v["per_min"] == 0
    assert any("偏冷" in t for t in v["tips"])


def test_score_windows_picks_expression_burst_without_danmaku():
    seconds = 120
    env = [0.01] * 240
    expr = [0.0] * seconds
    # 50s 附近表情爆发 + 音量峰
    for i in range(50, 60):
        expr[i] = 1.6
    for i in range(100, 120):
        env[i] = 0.5
    rows = score_windows([], [], env, seconds, expr=expr, expr_lbl=[""] * seconds)
    assert rows, "应该至少有一个窗口达准入"
    top = rows[0]
    assert 42 <= top["start"] <= 52
    assert "表情爆发" in top["reason"]
    assert "弹幕滞后" in top["reason"]


def test_score_windows_respects_diversity_penalty():
    seconds = 60
    env = [0.01] * 120
    msgs = [{"t": 20 + i * 0.1, "text": "同一句刷屏"} for i in range(30)]
    rows = score_windows(msgs, [], env, seconds)
    assert rows
    assert "话术重复" in rows[0]["reason"]


def test_pick_peaks_floor_and_min_gap():
    rows = [
        {"start": 10, "score": 10.0, "reason": "a"},
        {"start": 20, "score": 9.0, "reason": "b"},   # 离 10 太近，跳过
        {"start": 100, "score": 8.0, "reason": "c"},
        {"start": 200, "score": 3.0, "reason": "d"},  # 低于头名 60%，淘汰
    ]
    picked = pick_peaks(rows, top=3, min_gap=45, keep=0.6)
    assert [p["start"] for p in picked] == [10, 100]


def test_pick_peaks_returns_empty_when_no_rows():
    assert pick_peaks([], top=3) == []
