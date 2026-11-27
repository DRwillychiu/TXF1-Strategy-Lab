"""L5 出場規則：MFE 分級追蹤、收盤峰值停利、跑單優先序。"""
from __future__ import annotations


def mfe_trail_mult(mfe: float, tier1: float, tier2: float, tier3: float) -> float:
    """最大浮盈超過 3／6／10 ATR → 追蹤倍數 2.0／1.5／0.8，否則 3.0。"""
    return 0.8 if mfe > tier3 else 1.5 if mfe > tier2 else 2.0 if mfe > tier1 else 3.0


def runner_stop(trail_active: bool, dyn: float, entry: float, sp_armed: bool, sp_floor: float) -> tuple[str, float]:
    """分批後的跑單：追蹤啟動時 Trail > 停利 > 保本（標籤 BL_Trail／BL_SP2T／BL_BE2T）；
    未啟動時 停利 > 保本（BL_SP2／BL_BE2）。回傳（標籤 stem, 價位）。"""
    if trail_active:
        if dyn > max(entry, sp_floor):
            return "BL_Trail", dyn
        if sp_armed and sp_floor > entry:
            return "BL_SP2T", sp_floor
        return "BL_BE2T", entry
    if sp_armed and sp_floor > entry:
        return "BL_SP2", sp_floor
    return "BL_BE2", entry


class ClosePeakStopProfit:
    """收盤峰值停利：浮盈（收盤－進場）峰值 ≥ trigger → 啟動，停利價 ＝ 進場 ＋ 峰值 ×（1 − retain%）。"""
    __slots__ = ("peak", "armed", "floor")

    def __init__(self) -> None:
        self.reset()

    def update(self, close: float, entry: float, trigger: float, retain_pct: float) -> None:
        if close - entry > self.peak:
            self.peak = close - entry
        if trigger > 0 and self.peak >= trigger:
            self.armed = True
        if self.armed:
            self.floor = entry + self.peak * (1 - retain_pct / 100)

    def reset(self) -> None:
        self.peak, self.armed, self.floor = 0.0, False, 0.0
