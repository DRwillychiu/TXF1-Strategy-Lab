"""出場模組：箱體多單的停利限價＋停損、箱體結束、強制出場（L3 V1.1.0）。

這個模組只管「持倉時掛什麼出場單」。進場一律在 `modules/entries/box_bottom_long.py`。
優先序：強制出場（一張市價）＞ 箱體結束（市價）＞ 停利限價與停損同時掛（一張成交、另一張作廢）。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.stops.day_range import day_range_stop_distance
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("CL_TP", "Sell", "Limit", "進場價 ＋（箱頂 − 進場價）× 90%，持倉第一根鎖住", "全部",
             "持倉、箱體還在、沒有強制出場"),
    OrderRow("CL_SL", "Sell", "Stop",
             "進場價 − 距離；距離 ＝ 進場價 × 前日振幅% × 30%，下限 60 點，上限 0.7% 與 450 點，持倉第一根鎖住",
             "全部", "持倉、箱體還在、沒有強制出場"),
    OrderRow("CL_BreakExit", "Sell", "Market", "下一根開盤", "全部", "持倉、60 分收盤離開箱體、沒有強制出場"),
    OrderRow("CL_Kill", "Sell", "Market", "下一根開盤", "全部", "持倉、手動停機開關開啟"),
    OrderRow("CL_RegistryEnd", "Sell", "Market", "下一根開盤", "全部", "持倉、假日登錄表到期"),
    OrderRow("CL_Holiday", "Sell", "Market", "下一根開盤", "全部", "持倉、休市前最後一盤 04:15 起"),
    OrderRow("CL_Settlement", "Sell", "Market", "下一根開盤", "全部", "持倉、結算日 12:30 起"),
)


def room_target(entry: float, top: float, room_pct: float) -> float:
    """目標 ＝ 進場 ＋（箱頂 − 進場）× room_pct%；不高於進場就用箱頂。"""
    tp = entry + (top - entry) * room_pct / 100
    return top if tp <= entry else tp


@dataclass(slots=True)
class FrozenBracketLong:
    """持倉第一根鎖住停損與目標；freeze=False 時每根重算。空手時 reset。"""
    locked: bool = False
    sl: float = 0.0
    tp: float = 0.0

    def levels(self, freeze: bool, entry: float, top: float, rng_pct: float, day_pct: float, min_pts: float,
               cap_pct: float, cap_pts: float, room_pct: float) -> tuple[float, float]:
        if freeze and self.locked:
            return self.sl, self.tp
        sl = entry - day_range_stop_distance(entry, rng_pct, day_pct, min_pts, cap_pct, cap_pts)
        tp = room_target(entry, top, room_pct)
        if freeze:
            self.locked, self.sl, self.tp = True, sl, tp
        return sl, tp

    def reset(self) -> None:
        self.locked, self.sl, self.tp = False, 0.0, 0.0


def exit_orders(box_active: bool, forced_label: str | None, sl: float, tp: float) -> list[OrderSpec]:
    """持倉時呼叫。回傳這一根要掛的出場單（順序 ＝ .pla）。sl／tp 只在箱體還在時使用。"""
    out: list[OrderSpec] = []
    if forced_label is None:
        if box_active:
            out.append(OrderSpec("CL_TP", Side.SELL, OrderType.LIMIT, tp))
            out.append(OrderSpec("CL_SL", Side.SELL, OrderType.STOP, sl))
        else:
            out.append(OrderSpec("CL_BreakExit", Side.SELL, OrderType.MARKET))
    else:
        out.append(OrderSpec(forced_label, Side.SELL, OrderType.MARKET))
    return out
