"""進場模組：通道跌破放空（空頭單）與暴跌腿放空（暴跌單）（L2 V1.1.0）。

這個模組只管「要不要進場、掛什麼單」。訊號（週線、ZLEMA、通道、暴跌腿）與能不能做（行事曆、停機、連虧跳過）
由組裝檔算好傳進來；出場一律在 `modules/exits/trend_chain_short.py`。空頭單優先於暴跌單。
"""
from __future__ import annotations

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.stops.core import engine_stop_distance
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("TS_Entry", "SellShort", "Market", "下一根開盤", "全部（2 口）",
             "空手、週線偏空（或關週線濾網）、收盤跌破 DC 通道下緣且跌幅 ≥ C0 × ATR、ZLEMA 下彎且在 EMA 下、"
             "非休市前／結算日／停機、連虧跳過放行"),
    OrderRow("CR_Entry", "SellShort", "Market", "下一根開盤", "全部（2 口）",
             "空手、週線不偏空、沒有空頭訊號、暴跌腿成立（跌幅、實體、ATR% 門檻）、非休市前／結算日／停機"),
    OrderRow("Stop Loss", "SetStopLoss", "EngineStop",
             "空頭單：|通道下緣 ＋ ATR × SL_ATR_Ratio − 收盤|，取 % 與點數上限較小者；暴跌單：暴跌腿算出的距離",
             "全部（每口計）", "不是空單時每根都帶"),
)


def guard_distance(dc_lower: float, atr: float, sl_atr_ratio: float, close: float, sl_pct: float,
                   sl_max_pts: float, crash_fire: bool, crash_dist: float) -> float:
    """跟著進場單的引擎停損距離（每口點數）。"""
    g = engine_stop_distance(dc_lower + atr * sl_atr_ratio, close, sl_pct, sl_max_pts)
    return crash_dist if crash_fire else g


def entry_orders(bear_entry: bool, crash_fire: bool) -> list[OrderSpec]:
    """空頭單優先；回傳 0 或 1 張單。"""
    if bear_entry:
        return [OrderSpec("TS_Entry", Side.SELL_SHORT, OrderType.MARKET)]
    if crash_fire:
        return [OrderSpec("CR_Entry", Side.SELL_SHORT, OrderType.MARKET)]
    return []


def entry_kind(bear_entry: bool, crash_fire: bool) -> str | None:
    """這一根掛的是哪種進場（給部位類型記錄用）：'bear'／'crash'／None。"""
    return "bear" if bear_entry else "crash" if crash_fire else None
