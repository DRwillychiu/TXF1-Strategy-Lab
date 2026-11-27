"""L1 V1.1.0 的 Data2（日 K）與 Data3（週 K）：從 1 分 K 重建，戳記照 MC。

日 K（2026-11-23 對 MC 匯出的「TXF1 1 日.txt」逐根核對，見 docs/ops/py_port_20261123/L1_port_report_20261123.md）：
    歸屬  前一晚夜盤＋當天日盤（NIGHT_FIRST）；週五夜盤自成一根（日期＝週六）
    戳記  (歸屬日, 13:45)，週六那根也是 13:45（MC 日 K 檔如此）
週 K：日 K 依歸屬日的 ISO 週（週一到週日）合併，戳記＝該週最後一根日 K 的戳記。

對齊（MC 回測）：Data1 收盤戳記 >= 慢速 K 棒戳記，才算這根已收盤可讀（[0]）。
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterable

from txfcore.types.bar import Bar
from txfcore.types.mctime import date_to_mc_date, mc_date_to_date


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
                out.append(Bar(date_to_mc_date(cur), 1345, o, h, l, c, v, n))
            cur, o, h, l, c, v, n = k, m.open, m.high, m.low, m.close, m.volume, 0
        h = max(h, m.high); l = min(l, m.low); c = m.close; v += m.volume; n += 1
    if cur is not None:
        out.append(Bar(date_to_mc_date(cur), 1345, o, h, l, c, v, n))
    return out


def build_weekly(daily: list[Bar]) -> list[Bar]:
    out: list[Bar] = []
    grp: list[Bar] = []
    wk = None
    for b in daily:
        k = mc_date_to_date(b.mc_date).isocalendar()[:2]
        if k != wk and grp:
            out.append(_merge(grp)); grp = []
        wk = k
        grp.append(b)
    if grp:
        out.append(_merge(grp))
    return out


def _merge(g: list[Bar]) -> Bar:
    return Bar(g[-1].mc_date, g[-1].mc_time, g[0].open, max(x.high for x in g),
               min(x.low for x in g), g[-1].close, sum(x.volume for x in g), len(g))


@dataclass
class HTF:
    """一條較慢的序列，提供 MC 的 `X[n] of DataK` 讀法。"""
    bars: list[Bar]

    def __post_init__(self) -> None:
        self.keys = [(b.mc_date, b.mc_time) for b in self.bars]
        self.close = [b.close for b in self.bars]
        tr = [self.bars[0].high - self.bars[0].low]
        for p, b in zip(self.bars, self.bars[1:]):
            tr.append(max(b.high, p.close) - min(b.low, p.close))
        self.tr = tr

    def last_closed(self, mc_date: int, mc_time: int) -> int:
        """Data1 收盤 (date,time) 時，已收盤的最後一根索引（-1 ＝ 沒有）。"""
        return bisect_right(self.keys, (mc_date, mc_time)) - 1

    def sma_close(self, j: int, n: int, off: int = 0) -> float | None:
        e = j - off
        if e - n + 1 < 0:
            return None
        return sum(self.close[e - n + 1:e + 1]) / n

    def atr(self, j: int, n: int, off: int = 0) -> float | None:
        e = j - off
        if e - n + 1 < 1:
            return None
        return sum(self.tr[e - n + 1:e + 1]) / n
