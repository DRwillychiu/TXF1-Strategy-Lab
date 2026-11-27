"""極端日出場（L2 v5.12 起，2026-11-16）：分級保留浮盈、跌停先走、回升保本。

參考價 ＝ 前一個 13:45 收盤。三個價位都只算數字，下單由組裝檔決定。
"""
from __future__ import annotations


class ExtremeDayRef:
    """13:45 收盤參考價與兩條線。.pla 順序：先用舊參考價判斷，再在 13:45 換參考價。"""

    __slots__ = ("ref", "ready", "armed", "reb_line", "limdn")

    def __init__(self) -> None:
        self.ref = 0.0
        self.ready = False
        self.armed = False
        self.reb_line = 0.0
        self.limdn = 0.0

    def _lines(self, limdn_pct: float, reb_pct: float) -> None:
        self.reb_line = self.ref * (1 - reb_pct / 100)
        self.limdn = round(self.ref * (1 - limdn_pct / 100))

    def update(self, mc_time: int, low: float, close: float, limdn_pct: float, reb_on: bool, reb_pct: float) -> None:
        if self.ready:
            self._lines(limdn_pct, reb_pct)
            if reb_on and low <= self.reb_line:
                self.armed = True
        if mc_time == 1345:
            self.ref, self.ready, self.armed = close, True, False
            self._lines(limdn_pct, reb_pct)


def peak_profit_short(prev_peak: float, entry_px: float, low: float, first_bar: bool) -> float:
    """空單最大浮盈點數（用 K 棒低點）；進場那根重算。"""
    return max(0.0, entry_px - low) if first_bar else max(prev_peak, entry_px - low)


def sp_tier_short(entry_px: float, peak: float, tier_pts: float, keep_pct: float) -> float:
    """浮盈達 tier_pts 後，保留 keep_pct% 的停利價（買回停損價）；未達回 0。"""
    if tier_pts > 0 and peak >= tier_pts:
        return entry_px - peak * keep_pct / 100
    return 0.0
