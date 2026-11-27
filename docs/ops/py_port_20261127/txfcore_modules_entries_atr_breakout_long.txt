"""進場模組：45 分 ATR 通道突破做多＋出場後回補再進場（L1 V1.1.0，IOG 逐 tick）。

這個模組只管「要不要進場、掛什麼單」與跟著進場單的引擎停損；狀態（V）由 `gates/l1_bar_state` 算好傳進來。
出場一律在 `modules/exits/atr_trail_long.py`。
"""
from __future__ import annotations

from txfcore.modules.orders import OrderRow
from txfcore.modules.signals.l1_iog_engine import Order

ORDERS = (
    OrderRow("TL_Entry", "Buy", "Market", "這個點成交", "全部（2 口）",
             "收盤點、空手、45 分收盤由下往上穿過 MA60 ＋ ATR × Entry_Multiplier、週線收盤 > MA20 或 > MA60、"
             "日線閘門過、當日沒連虧停手、非假日尾盤／結算日／停機、連虧暫停次數用完"),
    OrderRow("TL_ReEntry", "Buy", "Stop", "上一筆的進場價", "全部（2 口）",
             "收盤點、空手、上一筆多單剛出場且再進場已啟動、各再進場閘門（收盤、趨勢比、週線、MA60、週線分級）過、"
             "日線閘門與行事曆同上"),
    OrderRow("Stop Loss", "SetStopLoss", "EngineStop",
             "min(45 分 ATR × SL_Multiplier, 日 ATR × Daily_Cap_Multiplier, 收盤 × SL_Pct%, SL_Max_Pts)",
             "全部（每口計）", "空手時每個點重算；持倉時沿用（Guard_Persist）"),
)


def guard(v, p: dict, mp: int, close: float) -> float | None:
    """引擎停損距離（每口點數）；持倉且不沿用時回 None。"""
    if mp <= 0:
        g = min(v.Current_ATR * p["SL_Multiplier"], v.Daily_ATR * p["Daily_Cap_Multiplier"])
        if p["SL_Pct"] > 0:
            g = min(g, close * p["SL_Pct"] / 100)
        if p["SL_Max_Pts"] > 0:
            g = min(g, p["SL_Max_Pts"])
        v.v_Guard_D = g
        return g
    if p["Guard_Persist"] != 0:
        return v.v_Guard_D
    return None


def entry_orders(v, p: dict, mp: int, close: float, kill: bool, settlement: bool) -> list[Order]:
    """收盤那個點呼叫：再進場的啟動與取消、突破進場、回補再進場（.pla 第 2 段）。"""
    out: list[Order] = []
    if v.v_Prev_MP == 1 and mp == 0 and v.v_Frozen_Gap > 0:
        v.v_ReEntry_Armed = True
        v.v_ReEntry_Price = v.v_Last_EntryPrice
    if v.v_ReEntry_Armed:
        if (v.v_TrendRatio <= 0 or not v.v_Weekly_Filter or v.v_Holiday_Block
                or settlement or v.v_Registry_Expired or kill):
            v.v_ReEntry_Armed = False
            v.v_ReEntry_Price = 0.0
    if v.Cond_Breakout:
        v.v_ReEntry_Armed = False
        v.v_ReEntry_Price = 0.0
    common = (v.v_DT_OK and not v.v_DayBlock and not kill and not v.v_Holiday_Block and not settlement)
    if mp == 0 and v.Cond_Breakout and v.v_Weekly_Filter and common:
        if v.v_SkipLeft > 0:
            v.v_SkipLeft -= 1
        else:
            out.append(Order("TL_Entry", "buy", "market"))
            v.v_IsReEntry = False
    if (mp == 0 and p["ReEntry_On"] != 0 and v.v_ReEntry_Armed
            and (p["ReEntry_Close_Gate"] == 0 or close <= v.v_ReEntry_Price)
            and (p["ReEntry_Trend_Gate"] == 0 or v.v_TrendRatio >= p["ReEntry_Trend_Ratio"])
            and (p["ReEntry_Weekly_Gate"] == 0 or v.v_Weekly_Filter)
            and (p["ReEntry_MABase_Gate"] == 0 or v.maBase >= v.v_Frozen_MABase)
            and (p["ReEntry_WeeklyTier_Gate"] == 0 or v.v_Wk_Tier_OK)
            and common):
        if v.v_SkipLeft > 0:
            v.v_SkipLeft -= 1
            v.v_ReEntry_Armed = False
            v.v_ReEntry_Price = 0.0
        else:
            v.v_IsReEntry = True
            out.append(Order("TL_ReEntry", "buy", "stop", v.v_ReEntry_Price))
    return out
