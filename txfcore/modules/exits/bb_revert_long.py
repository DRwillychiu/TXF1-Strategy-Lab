"""出場模組：布林搶反彈多單的停損、回中軌停利、持有上限、收盤前出場（S15 多方研究版，2026-11-23）。

只管「持倉時掛什麼出場單」。進場一律在 `modules/entries/bb_oversold_long.py`。
優先序：強制（收盤前／持有上限，市價）＞ 停利限價與停損同時掛（一張成交、另一張作廢）。
停損距離 ＝ sl_atr × ATR；freeze=True 進場後第一根鎖住，False 每根用當根 ATR 重算（原稿 S15 口徑）。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("BB_TP", "Sell", "Limit", "布林中軌（每根重算）", "全部", "持倉、沒有強制出場"),
    OrderRow("BB_SL", "Sell", "Stop", "進場價 − 停損倍數 × ATR", "全部", "持倉、沒有強制出場"),
    OrderRow("BB_Time", "Sell", "Market", "下一根開盤", "全部", "持倉滿 N 根"),
    OrderRow("BB_EOD", "Sell", "Market", "下一根開盤", "全部", "持倉、K 棒時間 ≥ 13:40（日盤最後一根）"),
)


@dataclass(slots=True)
class BBRevertLong:
    """持倉狀態：已持有幾根、鎖住的停損價。空手時 reset。"""
    bars_held: int = 0
    sl: float = 0.0
    locked: bool = False

    def on_bar(self, entry: float, atr_now: float, sl_atr: float, freeze: bool) -> float:
        self.bars_held += 1
        if freeze and self.locked:
            return self.sl
        self.sl = entry - sl_atr * atr_now
        self.locked = True
        return self.sl

    def reset(self) -> None:
        self.bars_held, self.sl, self.locked = 0, 0.0, False


def forced_label(bars_held: int, max_bars: int, mc_time: int, eod: str) -> str | None:
    """eod："orig" ＝ 原稿字面 Time >= 1340（60 分 K 上夜盤 15:00–23:59 也成立，等於夜盤進場隔根就出）；
    "day" ＝ 只在日盤最後一根（13:40–13:45）；"off" ＝ 不用。"""
    if max_bars > 0 and bars_held >= max_bars:
        return "BB_Time"
    if (eod == "orig" and mc_time >= 1340) or (eod == "day" and 1340 <= mc_time <= 1345):
        return "BB_EOD"
    return None


def exit_orders(forced: str | None, sl: float, tp: float) -> list[OrderSpec]:
    if forced is not None:
        return [OrderSpec(forced, Side.SELL, OrderType.MARKET)]
    return [OrderSpec("BB_TP", Side.SELL, OrderType.LIMIT, tp),
            OrderSpec("BB_SL", Side.SELL, OrderType.STOP, sl)]
