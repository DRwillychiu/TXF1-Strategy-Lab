"""出場模組：ATR 停損＋ATR 停利＋日盤收盤強制出場（S7 研究版，未上架）。

停損 ＝ 進場價 − stop_atr × ATR、停利 ＝ 進場價 ＋ tgt_atr × ATR；ATR 用訊號根的值，持倉第一根鎖住
（原 .pla 每根用當下 ATR 重算，研究版改鎖住，避免停損隨波動漂移）。
優先序：強制出場（市價）＞ 停利限價與停損同時掛。
"""
from __future__ import annotations

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("LX_BP_TP", "Sell", "Limit", "進場價 ＋ tgt_atr × 訊號根 ATR", "全部", "持倉、沒有強制出場"),
    OrderRow("LX_BP_SL", "Sell", "Stop", "進場價 − stop_atr × 訊號根 ATR", "全部", "持倉、沒有強制出場"),
    OrderRow("LX_BP_EOD", "Sell", "Market", "日盤收盤", "全部", "持倉、日盤最後一根（13:45）"),
)


def levels(entry: float, atr: float, p) -> tuple[float, float]:
    """回傳（停損價, 停利價）。p 需有 stop_atr、tgt_atr。"""
    if atr <= 0:
        raise ValueError("ATR 必須 > 0")
    return entry - p["stop_atr"] * atr, entry + p["tgt_atr"] * atr


def exit_orders(forced: bool, sl: float, tp: float) -> list[OrderSpec]:
    if forced:
        return [OrderSpec("LX_BP_EOD", Side.SELL, OrderType.MARKET)]
    return [OrderSpec("LX_BP_TP", Side.SELL, OrderType.LIMIT, tp),
            OrderSpec("LX_BP_SL", Side.SELL, OrderType.STOP, sl)]


def walk_exit(o, h, l, c, sl: float, tp: float) -> tuple[int, float, str]:
    """在持倉期間的 1 分 K 上找出場：跳空越過用開盤價；同一分鐘兩邊都碰到算停損（保守）。
    都沒碰到 → 最後一根收盤（強制出場）。回傳（第幾根, 價格, 訊號名稱）。"""
    for i in range(len(o)):
        if o[i] <= sl:
            return i, o[i], "LX_BP_SL"
        if o[i] >= tp:
            return i, o[i], "LX_BP_TP"
        if l[i] <= sl:
            return i, sl, "LX_BP_SL"
        if h[i] >= tp:
            return i, tp, "LX_BP_TP"
    return len(o) - 1, c[-1], "LX_BP_EOD"
