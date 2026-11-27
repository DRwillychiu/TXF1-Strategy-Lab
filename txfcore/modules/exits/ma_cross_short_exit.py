"""出場模組：L6 V1.0.0 空單出場鏈。

這個模組只管「持倉時掛什麼出場單」與持倉中的停損位置；進場一律在 `modules/entries/ma_cross_short.py`。
順序（照 .pla SECTION 10）：停機 ＞ 登錄表到期 ＞ 假日尾盤 ＞ 結算日 ＞ 夜盤尾盤強平 ＞ 快速停損（虧損、時間）
＞ 保本／結構停損（停損單，和下面同時掛）＞ 黃金交叉 ＞ 2.3% 停利限價（同時掛）＋ 持有滿 48 根 ＞ 凍結停損。
v1.0.0 固定：Struct_UseClose ＝ 1（結構停損用收盤）、M8_Form ＝ 2（掛 % 停利限價）。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("SX_MA_Kill", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、手動停機開關開啟"),
    OrderRow("SX_MA_Registry", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、假日登錄表到期"),
    OrderRow("SX_MA_Holiday", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、休市前 04:15 起"),
    OrderRow("SX_MA_Settlement", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、結算日 12:30 起"),
    OrderRow("SX_MA_TailFlat", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、夜盤 04:30–05:00"),
    OrderRow("SX_MA_QuickStop_Loss", "BuyToCover", "Market", "下一根開盤", "全部",
             "持倉、還沒觸發過快速停損、浮虧 > 進場價 × QS_MaxLoss_Pct%"),
    OrderRow("SX_MA_QuickStop_Time", "BuyToCover", "Market", "下一根開盤", "全部",
             "持倉、還沒觸發過快速停損、持有 ≥ QuickStop_MaxBars 根且收盤 ≥ 進場價"),
    OrderRow("SX_MA_Struct", "BuyToCover", "Stop", "進場價 − 結構鎖利（最近 20 根最高收盤 ＋ 12 點，只降不升）", "全部",
             "最大浮盈 ≥ 進場價 × 0.6% 後、結構鎖利比保本多"),
    OrderRow("SX_MA_BE", "BuyToCover", "Stop", "進場價 − BE_Cost_Pts", "全部", "浮盈 ≥ 進場價 × 0.7% 後"),
    OrderRow("SX_MA_GoldenCross", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、ZLEMA 快線由下往上穿過慢線"),
    OrderRow("SX_MA_TimeStop_Pct", "BuyToCover", "Limit", "進場價 ×（1 − MaxHold_Pct%）", "全部", "持倉、沒有更前面的出場"),
    OrderRow("SX_MA_TimeStop", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、持有 ≥ MaxHoldingBars 根"),
    OrderRow("SX_MA_SL", "BuyToCover", "Stop", "進場價 ＋ 凍結 ATR × StopATRMult，上限進場價 × SL_Pct%", "全部",
             "持倉、上面都沒市價出場"),
)


def _mkt(lbl: str) -> OrderSpec:
    return OrderSpec(lbl, Side.BUY_TO_COVER, OrderType.MARKET)


def _stp(lbl: str, px: float) -> OrderSpec:
    return OrderSpec(lbl, Side.BUY_TO_COVER, OrderType.STOP, px)


@dataclass(slots=True)
class ShortExit:
    sl_locked: bool = False
    frozen_atr: float = 0.0
    orig_frozen_atr: float = 0.0
    sl_level: float = 0.0
    entry_bar: int = 0
    qs_fired: bool = False
    be_active: bool = False
    struct_active: bool = False
    max_profit: float = 0.0
    struct_lock: float = 0.0

    def on_bar(self, mp: int, entry_px: float, atr: float, cb: int, is_reentry: bool, p: dict) -> None:
        """每根都呼叫（SECTION 6–7）：持倉第一根凍結 ATR 停損；空手時重置。"""
        if mp == -1:
            if not self.sl_locked:
                if is_reentry and self.orig_frozen_atr > 0:
                    self.frozen_atr = self.orig_frozen_atr
                else:
                    self.frozen_atr = self.orig_frozen_atr = atr
                self.sl_level = entry_px + self.frozen_atr * p["StopATRMult"]
                if p["SL_Pct"] > 0:
                    self.sl_level = min(self.sl_level, entry_px + entry_px * p["SL_Pct"] / 100)
                self.sl_locked = True
                self.entry_bar = cb
                self.qs_fired = self.be_active = self.struct_active = False
                self.max_profit = self.struct_lock = 0.0
        else:
            self.sl_locked = False
            self.sl_level = 0.0
            self.entry_bar = 0
            self.qs_fired = self.be_active = self.struct_active = False
            self.max_profit = self.struct_lock = 0.0

    def exit_orders(self, p: dict, *, entry_px: float, C, i: int, cb: int, t: int, kill: bool,
                    registry_expired: bool, holiday: bool, settle: bool, golden: bool) -> list[OrderSpec]:
        """持倉時呼叫（SECTION 10，順序 ＝ .pla）。"""
        out: list[OrderSpec] = []
        fired = False
        bars_since = cb - self.entry_bar
        loss, profit = C[i] - entry_px, entry_px - C[i]
        if kill:
            out.append(_mkt("SX_MA_Kill")); fired = True
        if not fired and registry_expired:
            out.append(_mkt("SX_MA_Registry")); fired = True
        if not fired and holiday and t >= p["Holiday_Flat_Time"]:
            out.append(_mkt("SX_MA_Holiday")); fired = True
        if not fired and settle and t >= p["Settlement_Flat_Time"]:
            out.append(_mkt("SX_MA_Settlement")); fired = True
        if not fired and t >= p["Tail_ForceExit_Time"] and t <= 500:
            out.append(_mkt("SX_MA_TailFlat")); fired = True
        if not fired and p["QuickStop_On"] != 0 and not self.qs_fired:
            if p["QS_Loss_On"] != 0 and loss > entry_px * p["QS_MaxLoss_Pct"] / 100:
                out.append(_mkt("SX_MA_QuickStop_Loss"))
                self.qs_fired = fired = True
            if not fired and p["QS_Time_On"] != 0 and bars_since >= p["QuickStop_MaxBars"] and C[i] >= entry_px:
                out.append(_mkt("SX_MA_QuickStop_Time"))
                self.qs_fired = fired = True
        if profit > self.max_profit:
            self.max_profit = profit
        if p["BE_On"] != 0 and profit >= entry_px * p["BE_Trigger_Pct"] / 100:
            self.be_active = True
        if p["Struct_On"] != 0 and self.max_profit >= entry_px * p["Struct_Trigger_Pct"] / 100:
            self.struct_active = True
        protect, s_bind = 0.0, False
        if p["BE_On"] != 0 and self.be_active:
            protect = p["BE_Cost_Pts"]
        if p["Struct_On"] != 0 and self.struct_active:
            w = max(1, min(int(p["Struct_Lookback"]), bars_since + 1))
            raw = entry_px - (max(C[i - w + 1:i + 1]) + p["Struct_Buffer_Pts"])
            if raw > self.struct_lock:
                self.struct_lock = raw
            if self.struct_lock > protect:
                protect, s_bind = self.struct_lock, True
        if not fired and protect > 0:
            out.append(_stp("SX_MA_Struct" if s_bind else "SX_MA_BE", entry_px - protect))
        if not fired and golden:
            out.append(_mkt("SX_MA_GoldenCross")); fired = True
        if not fired and p["M8_On"] != 0:
            out.append(OrderSpec("SX_MA_TimeStop_Pct", Side.BUY_TO_COVER, OrderType.LIMIT,
                                 entry_px - entry_px * p["MaxHold_Pct"] / 100))
            if bars_since >= p["MaxHoldingBars"]:
                out.append(_mkt("SX_MA_TimeStop")); fired = True
        if not fired and self.sl_locked:
            out.append(_stp("SX_MA_SL", self.sl_level))
        return out
