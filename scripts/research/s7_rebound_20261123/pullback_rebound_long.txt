"""進場模組：多頭回檔搶反彈（S7 研究版，未上架）。

只管「要不要進場、掛什麼單」。條件全部由參數決定（參數放 TOML，不寫死在這裡）：
  1 日線多頭：最近一根已收的日 K 收盤 > 前一根日 K 的 MA(ma_len)
  2 15 分 RSI(rsi_len) < rsi_max
  3 最近 3 組相鄰收盤中「下跌」的組數 ≥ min_down（原 .pla 的算法，不要求連續）
  4 偏離：(MA(ma_len) − 收盤) / ATR(atr_len) ≥ dev_atr
  5 訊號根時間在 win_start–win_end（MC 戳記＝K 棒結束時間）
出場一律在 `modules/exits/atr_bracket_long.py`。
"""
from __future__ import annotations

import numpy as np

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("LE_BP_Long", "Buy", "Market", "下一根開盤", "全部（2 口）",
             "空手、日線多頭、RSI 低於門檻、近 3 根下跌組數夠、低於均線 ≥ dev_atr 倍 ATR、在進場時段內"),
)


def conditions(rsi, down_cnt, dev, trend, in_window, p) -> dict[str, np.ndarray]:
    """逐條件的布林陣列（也可傳純量）。p 需有 rsi_max、min_down、dev_atr。"""
    return {
        "trend": np.asarray(trend, dtype=bool),
        "rsi": np.asarray(rsi) < p["rsi_max"],
        "down": np.asarray(down_cnt) >= p["min_down"],
        "dev": np.asarray(dev) >= p["dev_atr"],
        "window": np.asarray(in_window, dtype=bool),
    }


def signal(rsi, down_cnt, dev, trend, in_window, p):
    c = conditions(rsi, down_cnt, dev, trend, in_window, p)
    out = c["trend"] & c["rsi"] & c["down"] & c["dev"] & c["window"]
    return out


def entry_order(flat: bool, rsi: float, down_cnt: int, dev: float, trend: bool, in_window: bool,
                p) -> OrderSpec | None:
    """空手時呼叫。條件成立 → 下一根開盤市價買進。"""
    if flat and bool(signal(rsi, down_cnt, dev, trend, in_window, p)):
        return OrderSpec("LE_BP_Long", Side.BUY, OrderType.MARKET)
    return None
