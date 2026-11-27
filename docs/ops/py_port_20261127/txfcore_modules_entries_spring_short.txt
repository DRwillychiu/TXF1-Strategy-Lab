"""進場模組：箱頂誘多後跌回放空（L4 V1.1.0，S_Spring）。

這個模組只管「要不要進場、掛什麼單」。能不能交易（行事曆、時段、日線封鎖、60 分趨勢、冷卻、連虧跳過）
由組裝檔用 gates 判斷後傳進來；出場一律在 `modules/exits/box_chain_short.py`。
"""
from __future__ import annotations

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.signals.core import spring_trigger
from txfcore.modules.stops.core import engine_stop_distance
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("CS_Entry", "SellShort", "Market", "下一根開盤", "全部（2 口）",
             "空手、60 分箱體成立、冷卻滿、60 分收盤在 MA 下、日線沒封鎖、誘多區有效、"
             "收盤跌回箱頂 − 緩衝 × ATR 以下、非休市前／深夜／結算日／停機"),
    OrderRow("Stop Loss", "SetStopLoss", "EngineStop",
             "距離 ＝ |箱頂 ＋ ATR × 停損倍數 − 訊號根收盤|，再取 % 上限與點數上限中較小者",
             "全部（每口計）", "箱體成立且不是空單時，每根都帶"),
)


def guard_distance(box_top: float, atr: float, stop_mult: float, close: float,
                   sl_pct: float, sl_max_pts: float) -> float:
    """跟著進場單的引擎停損距離（每口點數）。"""
    return engine_stop_distance(box_top + atr * stop_mult, close, sl_pct, sl_max_pts)


def wants_entry(allowed: bool, trap_active: bool, close: float, box_top: float, atr: float,
                buffer_atr: float) -> bool:
    """進場條件成立（不管連虧跳過；跳過與否由組裝檔問 gates）。"""
    return allowed and trap_active and spring_trigger(close, box_top, atr, buffer_atr)


def entry_order() -> OrderSpec:
    """市價放空（下一根開盤）。"""
    return OrderSpec("CS_Entry", Side.SELL_SHORT, OrderType.MARKET)
