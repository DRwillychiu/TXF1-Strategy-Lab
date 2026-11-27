"""進場模組：箱底買進停損（L3 V1.1.0）。

這個模組只管「要不要進場、掛什麼單」。能不能交易（行事曆、時段、趨勢、日線）由 gates 判斷後
用 allowed 傳進來；出場一律在 `modules/exits/box_bracket_long.py`。
"""
from __future__ import annotations

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.stops.day_range import day_range_stop_distance
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("CL_Entry", "Buy", "Stop", "箱底（開盤已高於箱底就用開盤價成交）", "全部（2 口）",
             "空手、箱體合格、收盤在箱體下半部且高於計畫停損價、箱寬 ≥ 1 倍計畫停損"),
    OrderRow("Stop Loss", "SetStopLoss", "EngineStop",
             "進場價 − 距離；距離 ＝ 訊號根收盤 × 前日振幅% × 30%，下限 60 點，上限 0.7% 與 450 點",
             "全部（每口計）", "只在進場那一根有效"),
)


def plan(btm: float, top: float, rng_pct: float, day_pct: float, min_pts: float,
         room_pct: float, min_rr: float) -> tuple[bool, float]:
    """在箱底進場的計畫（不套 % 與點數上限）。回傳（計畫合格, 計畫停損價）。"""
    stop_dist = stop_px = target = 0.0
    ok = True
    if btm > 0:
        stop_dist = day_range_stop_distance(btm, rng_pct, day_pct, min_pts)
        stop_px = btm - stop_dist
        target = btm + (top - btm) * room_pct / 100
    if stop_dist <= 0 or target <= btm or target > top:
        ok = False
    if min_rr > 0 and stop_dist > 0 and (top - btm) < min_rr * stop_dist:
        ok = False
    return ok, stop_px


def entry_order(allowed: bool, qualified: bool, close: float, btm: float, top: float, zone_pct: float,
                rng_pct: float, day_pct: float, min_pts: float, room_pct: float, min_rr: float) -> OrderSpec | None:
    """空手時呼叫。條件成立 → 在箱底掛買進停損單。"""
    if not (allowed and qualified):
        return None
    ok, stop_px = plan(btm, top, rng_pct, day_pct, min_pts, room_pct, min_rr)
    support = btm + (top - btm) * zone_pct
    if ok and stop_px < close < support:
        return OrderSpec("CL_Entry", Side.BUY, OrderType.STOP, btm)
    return None


def engine_stop_distance(close: float, rng_pct: float, day_pct: float, min_pts: float,
                         cap_pct: float, cap_pts: float) -> float:
    """跟著進場單的引擎停損距離（每口點數），用訊號根收盤算。"""
    return day_range_stop_distance(close, rng_pct, day_pct, min_pts, cap_pct, cap_pts)
