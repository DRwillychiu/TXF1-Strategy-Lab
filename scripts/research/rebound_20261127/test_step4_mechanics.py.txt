"""第 4 步回測程式的機制測試（合成資料，不碰任何真實價格）。

測：時間點不前視、ETF 規模只取 t−1 日以前、保證金生效日、結算日、成本、Newey–West、安慰劑可重現。

執行：
  python -I -X utf8 -m pytest -q -p no:cacheprovider scripts/research/rebound_20261127/test_step4_mechanics.py
預期輸出：9 passed
"""
from __future__ import annotations

import datetime as dt
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import step4_backtest as S  # noqa: E402


def _days(n=40, start=dt.date(2020, 1, 1)):
    """合成交易日：每天日盤 08:46–13:45 價格固定 100+i，夜盤 15:01–21:00 價格 200+i。"""
    days, d = {}, start
    while len(days) < n:
        if d.weekday() < 5:
            i = len(days)
            day = [(hh * 100 + mm, 100 + i, 100 + i, 100 + i, 100 + i, 10.0)
                   for hh in range(8, 14) for mm in range(60)
                   if 846 <= hh * 100 + mm <= 1345]
            night = [(hh * 100 + mm, 200 + i, 200 + i, 200 + i, 200 + i, 1.0)
                     for hh in range(15, 22) for mm in range(60) if 1501 <= hh * 100 + mm <= 2100]
            days[d] = {"day": day, "night": night}
        d += dt.timedelta(days=1)
    return days


def test_third_wednesday():
    assert S.third_wednesday(2026, 11) == dt.date(2026, 11, 18)
    assert S.third_wednesday(2024, 5) == dt.date(2024, 5, 15)


def test_settlement_rolls_to_next_trading_day():
    tds = [dt.date(2026, 11, d) for d in (16, 17, 19, 20)]       # 18 日休市
    assert S.settlement_days(tds) == {dt.date(2026, 11, 19)}


def test_asof_strictly_before():
    dates = [dt.date(2020, 1, 1), dt.date(2020, 1, 3)]
    vals = [1.0, 2.0]
    assert S.asof_value(dates, vals, dt.date(2020, 1, 3), strict_before=True) == 1.0   # 當天的不能用
    assert S.asof_value(dates, vals, dt.date(2020, 1, 4), strict_before=True) == 2.0
    assert S.asof_value(dates, vals, dt.date(2020, 1, 1), strict_before=True) is None


def test_build_uses_etf_from_before_t():
    days = _days()
    tds = sorted(days)
    t = tds[30]
    etf = {"X": ([tds[29], t], [1e9, 9e12])}   # t 日當天的值不能被用到
    margin = ([tds[0]], [(300000, 230000)])
    recs = S.build(days, etf, margin, tds[25], tds[-1])
    r = next(x for x in recs if x["date"] == t.isoformat())
    assert r["A"] == 1e9


def test_margin_effective_after_close():
    days = _days()
    tds = sorted(days)
    E = tds[28]
    margin = ([tds[0], E], [(300000, 230000), (400000, 300000)])
    recs = S.build(days, {"X": ([tds[0]], [1e9])}, margin, tds[25], tds[-1])
    on_E = next(x for x in recs if x["date"] == E.isoformat())
    after = next(x for x in recs if x["date"] == tds[29].isoformat())
    assert on_E["margin_init"] == 300000          # 生效日當天日盤仍用舊保證金
    assert after["margin_init"] == 400000


def test_signal_and_entry_times():
    days = _days()
    tds = sorted(days)
    recs = S.build(days, {"X": ([tds[0]], [1e9])}, ([tds[0]], [(300000, 230000)]), tds[25], tds[-1])
    r = recs[0]
    i = tds.index(dt.date.fromisoformat(r["date"]))
    assert r["p1343"] == 100 + i and r["prev_close"] == 100 + i - 1
    assert r["exit_2100"] == 200 + i


def test_cost_points_txf():
    assert abs(S.cost_pts("TXF", 37854, 37854) - 11.834) < 0.01
    assert abs(S.cost_pts("TMF", 37854, 37854) - 13.914) < 0.01


def test_newey_west_lag0_equals_white():
    rng = np.random.default_rng(1)
    x = rng.normal(size=500)
    y = 0.5 * x + rng.normal(size=500) * (1 + np.abs(x))
    X = np.column_stack([np.ones_like(x), x])
    b, se, t = S.ols_nw(y, X, lag=0)
    u = y - X @ b
    inv = np.linalg.inv(X.T @ X)
    white = inv @ (X.T * u ** 2) @ X @ inv
    assert np.allclose(se, np.sqrt(np.diag(white)))


def test_placebo_reproducible():
    rows = [{"year": 2020 + (i % 2), "r": math.sin(i) / 50, "sigma": 0.01, "p1343": 10000.0, "V": 50000.0,
             "A": 1e11} for i in range(60)]
    y = np.array([math.cos(i) for i in range(60)])
    a = S.placebo(rows, y, reps=50)
    b = S.placebo(rows, y, reps=50)
    assert np.array_equal(a, b)
