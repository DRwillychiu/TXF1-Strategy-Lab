"""MC 的日 K、週 K（從 1 分 K 重建），戳記照 MC 匯出檔。

規則同 L1 對話 11/23 對 MC 匯出「TXF1 1 日.txt」逐根核對的結果（`txfcore/modules/gates/l1_htf_bars.py`）；
這裡另放一份通用版給 L5 用，避免共用 L1 專屬檔。
  日 K  歸屬：前一晚夜盤＋當天日盤（NIGHT_FIRST）；週五夜盤自成一根（日期＝週六）。
        戳記：一律 (歸屬日, 13:45)，週六那根也是 13:45 —— 所以週五夜盤那根要到週一第一根 15 分 K 收盤才算收盤。
  週 K  日 K 依歸屬日的 ISO 週（週一到週日）合併，戳記＝該週最後一根日 K 的戳記。
L5 V1.1.0 對 MC 11/22 報表逐筆相同即用這組（`tests/test_port_l5_v110.py`）。
"""
from __future__ import annotations

from datetime import timedelta
from typing import Iterable

from txfcore.types.bar import Bar
from txfcore.types.mctime import date_to_mc_date, mc_date_to_date

STAMP = 1345


def _key(m: Bar):
    d = mc_date_to_date(m.mc_date)
    return d + timedelta(days=1) if m.mc_time >= 1500 else d


def build_daily(mins: Iterable[Bar]) -> list[Bar]:
    out: list[Bar] = []
    cur = None
    o = h = l = c = v = 0.0
    n = 0
    for m in mins:
        k = _key(m)
        if k != cur:
            if cur is not None:
                out.append(Bar(date_to_mc_date(cur), STAMP, o, h, l, c, v, n))
            cur, o, h, l, c, v, n = k, m.open, m.high, m.low, m.close, 0.0, 0
        h = max(h, m.high); l = min(l, m.low); c = m.close; v += m.volume; n += 1
    if cur is not None:
        out.append(Bar(date_to_mc_date(cur), STAMP, o, h, l, c, v, n))
    return out


def build_weekly(daily: list[Bar]) -> list[Bar]:
    out: list[Bar] = []
    grp: list[Bar] = []
    wk = None
    for b in daily:
        k = mc_date_to_date(b.mc_date).isocalendar()[:2]
        if k != wk and grp:
            out.append(_merge(grp))
            grp = []
        wk = k
        grp.append(b)
    if grp:
        out.append(_merge(grp))
    return out


def _merge(g: list[Bar]) -> Bar:
    return Bar(g[-1].mc_date, g[-1].mc_time, g[0].open, max(x.high for x in g),
               min(x.low for x in g), g[-1].close, sum(x.volume for x in g), len(g))
