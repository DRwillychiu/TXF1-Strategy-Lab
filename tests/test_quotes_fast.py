"""高速報價模組（txfcore/quotes/fast.py）和舊合成結果逐根相同。慢測：設 TXF1_MIN_DATA。"""
import os

import numpy as np
import pytest

from txfcore.quotes import fast


def test_group_and_stamps_small():
    # 2026-11-18（週三，結算日 13:30 收）與一般日的 15 分網格：08:46 屬於 09:00 那根
    base = (np.datetime64("2026-11-17T08:46", "m").astype(np.int64))
    ts = base + np.arange(0, 20)
    one = np.ones(20)
    m = fast.Minutes(ts, one * 100, one * 101, one * 99, one * 100, one)
    b = m.bars(15)
    assert b.mc_time.tolist() == [900, 915] and b.n.tolist() == [15, 5]
    assert b.mc_date.tolist() == [1261117, 1261117]


@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_fast_equals_old_bar_by_bar():
    from txfcore.quotes.bars import aggregate_bars
    from txfcore.quotes.daily import NIGHT_FIRST, build
    from txfcore.quotes.history import MC12MinuteSource
    from txfcore.quotes.mc_htf import build_daily, build_weekly
    path = os.environ["TXF1_MIN_DATA"]
    m = fast.load_minutes(path, use_cache=False).between(1240102, (1261121, 500))
    mins = [x for x in MC12MinuteSource(path).stream() if x.mc_date >= 1240102 and (x.mc_date, x.mc_time) <= (1261121, 500)]
    key = lambda b: (b.mc_date, b.mc_time, b.open, b.high, b.low, b.close, b.volume)
    assert len(m) == len(mins)
    for p in (5, 15, 45, 60):
        assert [key(b) for b in m.bars(p, "session").to_list()] == [key(b) for b in aggregate_bars(mins, p)], p
    od = build_daily(mins)
    assert [key(b) for b in m.daily().to_list()] == [key(b) for b in od]
    k2 = lambda b: key(b)[2:]                    # 週 K 戳記：新版一律週六（照 MC），舊版是最後一根日 K
    assert [k2(b) for b in m.weekly().to_list()] == [k2(b) for b in build_weekly(od)]
    assert all(__import__("datetime").date(1900 + b.mc_date // 10000, b.mc_date // 100 % 100, b.mc_date % 100).weekday() == 5
               for b in m.weekly().to_list())
    assert [key(b) for b in m.daily("last").to_list()] == [key(b) for b in build(mins, NIGHT_FIRST)]
