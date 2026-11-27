"""日線箱體（L5）：當根落在前 N 根區間內、且振幅 ≤ 該區間的 shrink 倍 → 成箱；
**High／Low 離開箱子才失效**（L3、L4 的 60 分箱是收盤離開）。"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.indicators.core import highest, lowest


@dataclass(slots=True)
class HighLowInvalidatedBox:
    active: bool = False
    top: float = 0.0
    btm: float = 0.0

    def update(self, bars, lookback: int, shrink: float) -> None:
        ref_hi, ref_lo = highest(bars.high, lookback, offset=1), lowest(bars.low, lookback, offset=1)
        rng = ref_hi - ref_lo
        if bars.high[0] <= ref_hi and bars.low[0] >= ref_lo:
            if rng > 0 and (bars.high[0] - bars.low[0]) / rng <= shrink:
                self.active, self.top, self.btm = True, ref_hi, ref_lo
        if self.active and (bars.high[0] > self.top or bars.low[0] < self.btm):
            self.active = False

    @property
    def valid(self) -> bool:
        return self.active and self.top > self.btm
