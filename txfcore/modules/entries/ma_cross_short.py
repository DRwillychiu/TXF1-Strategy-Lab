"""進場模組：ZLEMA 死亡交叉放空＋出場後回補再空（L6 V1.0.0）。

這個模組只管「要不要進場、掛什麼單」與跟著進場單的引擎停損；能不能做（行事曆、時段、跳空、尾盤、停機、TOD）
由組裝檔用 gates 算好傳進來。出場一律在 `modules/exits/ma_cross_short_exit.py`。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("SE_MA_DeathCross", "SellShort", "Market", "下一根開盤", "全部（2 口）",
             "空手、ZLEMA 快線由上往下穿過慢線、下殺斜率 > MinSlope_Rate、K 棒型態不偏多、"
             "非尾盤／結算日／假日尾盤／登錄表到期／停機／跳空濾網／時段最後一根、同時段波動門檻過"),
    OrderRow("SE_MA_ReEntry", "SellShort", "Stop", "上一筆的進場價", "全部（2 口）",
             "空手、上一筆空單剛出場且還沒出現黃金交叉／快線站上慢線、快線在慢線下、斜率過、K 棒型態不偏多、"
             "收盤 ≥ 上一筆進場價、行事曆與時段同上"),
    OrderRow("Stop Loss", "SetStopLoss", "EngineStop", "min(ATR × StopATRMult, 收盤 × SL_Pct%)",
             "全部（每口計）", "空手時每根重算；只在進場那根有效"),
)


def guard_distance(atr: float, close: float, p: dict) -> float:
    g = atr * p["StopATRMult"]
    if p["SL_Pct"] > 0:
        g = min(g, close * p["SL_Pct"] / 100)
    return g


@dataclass(slots=True)
class ReEntry:
    """再進場狀態：上一筆空單出場後啟動，黃金交叉、快線站上慢線或新死亡交叉時取消。"""
    armed: bool = False
    price: float = 0.0
    last_entry: float = 0.0
    is_reentry: bool = False

    def update(self, prev_mp: int, mp: int, golden: bool, fast_ge_slow: bool, death: bool) -> None:
        if prev_mp == -1 and mp == 0:
            self.armed, self.price = True, self.last_entry
        if self.armed and (golden or fast_ge_slow):
            self.armed, self.price = False, 0.0
        if death:
            self.armed, self.price = False, 0.0

    def entry_orders(self, p: dict, mp: int, dc_gate: bool, common: bool, tod_ok: bool, fast_below: bool,
                     slope_ok: bool, re_filt_ok: bool, close: float) -> list[OrderSpec]:
        out: list[OrderSpec] = []
        if mp == 0 and dc_gate and common and tod_ok:
            self.is_reentry = False
            out.append(OrderSpec("SE_MA_DeathCross", Side.SELL_SHORT, OrderType.MARKET))
        if (mp == 0 and p["ReEntry_On"] != 0 and self.armed
                and (p["ReEntry_Structure_Gate"] == 0 or fast_below)
                and (p["ReEntry_Slope_Gate"] == 0 or slope_ok)
                and re_filt_ok
                and (p["ReEntry_Close_Gate"] == 0 or close >= self.price)
                and common):
            self.is_reentry = True
            out.append(OrderSpec("SE_MA_ReEntry", Side.SELL_SHORT, OrderType.STOP, self.price))
        return out
