"""出場模組：箱體空單的出場鏈（L4 V1.1.0）。

這個模組只管「持倉時掛什麼出場單」與持倉中的停損位置；進場一律在 `modules/entries/spring_short.py`。
優先序（照 .pla 378–508 行）：強制出場 ＞ 箱體向上失效 ＞ 時間出場（沒進追蹤時）＞
第一口停利限價（1 口）＋ 一張停損（保留利潤 SP ＞ 保本 BE ＞ 一般停損 SL，三選一）。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.exits.core import (
    box_break_exit_short, breakeven_floor_short, forced_exit, retain_floor_short, time_exit_raw, tp1_price_short,
)
from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.stops.core import cap_short, ratchet_lowest_low_short
from txfcore.types.orders import OrderType, Side

FLAT_STOP = 999999.0
PREFIX = "CS"

ORDERS = (
    OrderRow("CS_Kill", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、手動停機開關開啟"),
    OrderRow("CS_RegistryEnd", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、假日登錄表到期"),
    OrderRow("CS_Holiday", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、休市前最後一盤 04:15 起"),
    OrderRow("CS_Settlement", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、結算日 12:30 起"),
    OrderRow("CS_BreakExit", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、箱體結束且 60 分收盤高於鎖定箱頂"),
    OrderRow("CS_TimeExit", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、還沒進追蹤、持有滿 Time_Stop_Bars 根"),
    OrderRow("CS_TP1", "BuyToCover", "Limit", "進場價 −（進場價 − 鎖定箱底）× TP1_Room_Pct%", "1 口",
             "持倉 2 口以上且還沒分批"),
    OrderRow("CS_SP", "BuyToCover", "Stop", "進場價 − 最大浮盈 ×（1 − 保留%）", "全部",
             "浮盈達 SP_Trigger_Pts 後，且比一般停損更緊"),
    OrderRow("CS_BE", "BuyToCover", "Stop", "進場價 − BE_Offset_Pts", "全部",
             "第一口停利後（TP1_BE_On）或浮盈達 BE_Trigger_Pts，且比一般停損更緊"),
    OrderRow("CS_SL", "BuyToCover", "Stop",
             "沒追蹤：鎖定箱頂 ＋ 停損倍數 × ATR（凍結）；跌破箱底後：最低價 ＋ 追蹤倍數 × ATR（只降不升）；"
             "再套 % 與點數上限", "全部", "持倉、上面幾張都沒掛"),
)


@dataclass(slots=True)
class ShortChain:
    """持倉中的狀態；空手時 reset（鎖箱由 lock_box 在空手時更新）。"""
    locked_top: float = 0.0
    locked_btm: float = 0.0
    lowest_low: float = 999999.0
    trail: bool = False
    sl_locked: bool = False
    frozen_atr: float = 0.0
    frozen_top: float = 0.0
    stop_level: float = FLAT_STOP
    peak: float = 0.0
    be_armed: bool = False
    sp_armed: bool = False
    tp1_px: float = 0.0
    tp1_done: bool = False

    def lock_box(self, box_active: bool, top: float, btm: float) -> None:
        if box_active:
            self.locked_top, self.locked_btm = top, btm

    def reset(self) -> None:
        self.lowest_low, self.stop_level = 999999.0, FLAT_STOP
        self.trail = self.sl_locked = self.be_armed = self.sp_armed = self.tp1_done = False
        self.frozen_atr = self.frozen_top = self.peak = self.tp1_px = 0.0

    def exit_orders(self, p: dict, entry: float, low: float, close: float, atr: float, box_top: float,
                    box_active: bool, data2_close: float, bars_since_entry: int, max_contracts: int,
                    current_contracts: int, kill: bool, registry_expired: bool, holiday: bool, settle: bool,
                    t: int) -> list[OrderSpec]:
        """持倉時每根呼叫一次：先更新停損位置，再回傳這一根要掛的出場單（順序 ＝ .pla）。"""
        self.lowest_low = min(self.lowest_low, low)
        if self.lowest_low <= self.locked_btm:
            self.trail = True
        if p["Freeze_SL_On"] and not self.sl_locked:
            self.frozen_atr, self.frozen_top, self.sl_locked = atr, self.locked_top, True
        if self.trail:
            self.stop_level = ratchet_lowest_low_short(self.stop_level, self.lowest_low, atr, p["Trail_ATR_Mult"])
        elif p["Freeze_SL_On"]:
            self.stop_level = self.frozen_top + p["ATR_Stop_Mult"] * self.frozen_atr
        else:
            self.stop_level = self.locked_top + p["ATR_Stop_Mult"] * atr
            if 0 < box_top < self.locked_top:
                self.locked_top = box_top
        self.stop_level = cap_short(self.stop_level, entry, p["SL_Pct"], p["SL_Max_Pts"])

        self.peak = max(self.peak, entry - close)
        if self.tp1_px == 0:
            self.tp1_px = tp1_price_short(entry, self.locked_btm, p["TP1_Room_Pct"])
        if max_contracts > 1 and current_contracts < max_contracts:
            self.tp1_done = True
        if (p["TP1_BE_On"] and self.tp1_done) or (p["BE_Trigger_Pts"] > 0 and self.peak >= p["BE_Trigger_Pts"]):
            self.be_armed = True
        if p["SP_Trigger_Pts"] > 0 and self.peak >= p["SP_Trigger_Pts"]:
            self.sp_armed = True
        be_floor = breakeven_floor_short(entry, p["BE_Offset_Pts"]) if self.be_armed else 0.0
        sp_floor = retain_floor_short(entry, self.peak, p["SP_Retain_Pct"]) if self.sp_armed else 0.0

        mkt = lambda lbl: [OrderSpec(lbl, Side.BUY_TO_COVER, OrderType.MARKET)]
        lbl = forced_exit(PREFIX, kill, registry_expired, holiday, settle, t,
                          p["Holiday_Flat_Time"], p["Settlement_Flat_Time"])
        if lbl:
            return mkt(lbl)
        if box_break_exit_short(box_active, data2_close, self.locked_top):
            return mkt("CS_BreakExit")
        if not self.trail and time_exit_raw(bars_since_entry, p["Time_Stop_Bars"]):
            return mkt("CS_TimeExit")
        out: list[OrderSpec] = []
        if (p["TP1_Room_Pct"] > 0 and self.tp1_px > 0 and not self.tp1_done
                and max_contracts > 1 and current_contracts == max_contracts):
            out.append(OrderSpec("CS_TP1", Side.BUY_TO_COVER, OrderType.LIMIT, self.tp1_px, 1))
        eff = self.stop_level
        if self.sp_armed and 0 < sp_floor < eff:
            out.append(OrderSpec("CS_SP", Side.BUY_TO_COVER, OrderType.STOP, sp_floor))
        elif self.be_armed and 0 < be_floor < eff:
            out.append(OrderSpec("CS_BE", Side.BUY_TO_COVER, OrderType.STOP, be_floor))
        else:
            out.append(OrderSpec("CS_SL", Side.BUY_TO_COVER, OrderType.STOP, eff))
        return out
