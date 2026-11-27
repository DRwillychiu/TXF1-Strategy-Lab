"""出場模組：趨勢空單的出場鏈（L2 V1.1.0 ＝ v5.12）。

這個模組只管「持倉時掛什麼出場單」；進場一律在 `modules/entries/channel_crash_short.py`。
順序（照 .pla 679–777 行，再加 v5.12 三張極端日單，TS_HardSL 放最後）：
  1. 強制出場（Kill／登錄表到期／休市前／結算日）
  2. 暴跌單：時間到（市價）或暴跌停損（停損單）；暴跌單不走空頭單的鏈
  3. 空頭單鏈（擇一）：週五週線出場 ＞ 結構停利 ＞ 回抽停利 ＞ 峰值回吐 ＞ 日盤停損單 ＞ 夜盤收盤破停損市價
  4. 極端日：分級保留浮盈（停損單）、跌停先走（限價）、回升保本（停損單，預設關）
  5. 450 點硬停損（鏈外，每根都掛）
"""
from __future__ import annotations

from txfcore.modules.exits.core import forced_exit, structure_tp_short, time_exit, weekly_exit_short
from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.stops.core import hard_stop_short
from txfcore.types.orders import OrderType, Side

PREFIX = "TS"

ORDERS = (
    OrderRow("TS_Kill", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、手動停機開關開啟"),
    OrderRow("TS_RegistryEnd", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、假日登錄表到期"),
    OrderRow("TS_Holiday", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、休市前最後一盤 03:00 起"),
    OrderRow("TS_Settlement", "BuyToCover", "Market", "下一根開盤", "全部", "持倉、結算日 12:30 起"),
    OrderRow("CR_Time", "BuyToCover", "Market", "下一根開盤", "全部", "暴跌單、持有滿 Crash_Time_Bars 根"),
    OrderRow("CR_Stop", "BuyToCover", "Stop", "暴跌單停損：進場價 ＋ 距離，跌出新低後改最低價 ＋ ATR × 倍數（只降不升）",
             "全部", "暴跌單、時間未到"),
    OrderRow("TS_WeeklyExit", "BuyToCover", "Market", "下一根開盤", "全部", "空頭單、週五取樣時收盤站上週線 SMA"),
    OrderRow("TS_StructureTP", "BuyToCover", "Market", "下一根開盤", "全部", "空頭單、收盤高於前 TP_N 根最高收盤"),
    OrderRow("TS_TTP", "BuyToCover", "Market", "下一根開盤", "全部", "空頭單、浮盈 ≥ ATR 門檻後從最低收盤反彈 ≥ %"),
    OrderRow("TS_StopProfit", "BuyToCover", "Stop", "峰值回吐價（浮盈達門檻後保留 %）", "全部", "空頭單、峰值回吐價已成立"),
    OrderRow("TS_TSL_D", "BuyToCover", "Stop", "追蹤停損價（450 點上限）", "全部", "空頭單、日盤、追蹤停損已啟動"),
    OrderRow("TS_InitSL_D", "BuyToCover", "Stop", "初始停損價（450 點上限）", "全部", "空頭單、日盤、追蹤停損未啟動"),
    OrderRow("TS_TSL_N", "BuyToCover", "Market", "下一根開盤", "全部", "空頭單、夜盤、收盤高於追蹤停損"),
    OrderRow("TS_InitSL_N", "BuyToCover", "Market", "下一根開盤", "全部", "空頭單、夜盤、收盤高於初始停損"),
    OrderRow("TS_SPTier", "BuyToCover", "Stop", "進場價 − 最大浮盈 × SP_Tier_Keep%", "全部", "持倉、最大浮盈 ≥ SP_Tier_Pts"),
    OrderRow("TS_LimitDn", "BuyToCover", "Limit", "前一個 13:45 收盤 ×（1 − LimitDn_Pct%）（四捨五入）", "全部",
             "持倉、開關開、參考價已有、跌停價低於進場價"),
    OrderRow("TS_Rebound", "BuyToCover", "Stop", "前一個 13:45 收盤 ×（1 − Reb_Pct%）", "全部",
             "持倉、開關開（預設關）、當日曾碰到回升線、低於進場價"),
    OrderRow("TS_HardSL", "BuyToCover", "Stop", "進場價 ＋ SL_Max_Pts", "全部", "持倉、硬停損開關開（每根都掛）"),
)


def _mkt(lbl: str) -> OrderSpec:
    return OrderSpec(lbl, Side.BUY_TO_COVER, OrderType.MARKET)


def _stp(lbl: str, px: float) -> OrderSpec:
    return OrderSpec(lbl, Side.BUY_TO_COVER, OrderType.STOP, px)


def exit_orders(p: dict, *, is_crash: bool, kill: bool, registry_expired: bool, holiday: bool, settle: bool,
                mc_date: int, t: int, close: float, closes, entry: float, bse: int, is_day: bool,
                wk_ready: bool, wk_sma: float, ttp_fire: bool, pg_price: float, active_sl: float, sl_src: int,
                crash_stop: float, tier: float, xd_ready: bool, limdn: float, xd_armed: bool,
                reb_line: float) -> list[OrderSpec]:
    """持倉時呼叫。回傳這一根要掛的出場單（順序 ＝ .pla）。"""
    out: list[OrderSpec] = []
    lbl = forced_exit(PREFIX, kill, registry_expired, holiday, settle, t,
                      p["Holiday_Flat_Time"], p["Settlement_Flat_Time"])
    fired = lbl is not None
    if fired:
        out.append(_mkt(lbl))
    if is_crash:
        if not fired:
            out.append(_mkt("CR_Time") if time_exit(bse, p["Crash_Time_Bars"]) else _stp("CR_Stop", crash_stop))
        fired = True
    if not fired:
        if weekly_exit_short(p["Wk_Exit_On"] != 0, mc_date, t, close, wk_ready, wk_sma):
            out.append(_mkt("TS_WeeklyExit"))
        elif structure_tp_short(close, closes, p["TP_N"]):
            out.append(_mkt("TS_StructureTP"))
        elif ttp_fire:
            out.append(_mkt("TS_TTP"))
        elif pg_price > 0:
            out.append(_stp("TS_StopProfit", pg_price))
        elif is_day and active_sl > 0:
            out.append(_stp("TS_TSL_D" if sl_src == 1 else "TS_InitSL_D", active_sl))
        elif not is_day and active_sl > 0 and close > active_sl:
            out.append(_mkt("TS_TSL_N" if sl_src == 1 else "TS_InitSL_N"))
    if tier > 0:
        out.append(_stp("TS_SPTier", tier))
    if p["LimitDn_On"] and xd_ready and 0 < limdn < entry:
        out.append(OrderSpec("TS_LimitDn", Side.BUY_TO_COVER, OrderType.LIMIT, float(limdn)))
    if p["Reb_On"] and xd_armed and 0 < reb_line < entry:
        out.append(_stp("TS_Rebound", reb_line))
    if p["Hard_Stop_On"] != 0 and p["SL_Max_Pts"] > 0:
        out.append(_stp("TS_HardSL", hard_stop_short(entry, p["SL_Max_Pts"])))
    return out
