"""L1 V1.1.0 的行情狀態與能不能做：45 分指標、日線閘門、週線濾網、連虧／當日連虧、再進場的趨勢狀態、
假日尾盤與登錄表到期、結算日。只算數字與布林，不下單（進場在 `entries/atr_breakout_long`，出場在 `exits/atr_trail_long`）。

V 是 .pla 的一般變數（名稱照抄）；盤中每個價格點從「上一根收盤時的值」重算，只有收盤那個點的結果留下
（由組裝檔複製一份給盤中點用）。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.gates.l1_htf_bars import HTF
from txfcore.types.bar import Bar
from txfcore.types.mctime import mc_date_to_date


@dataclass
class V:
    """一般變數（盤中回滾）。名稱照 .pla。"""
    maBase: float = 0.0
    maTrail: float = 0.0
    Breakout_Level: float = 0.0
    Current_ATR: float = 0.0
    Daily_ATR: float = 0.0
    Cond_Breakout: bool = False
    Exit_Price_ATR: float = 0.0
    Exit_Price_Cap: float = 0.0
    Exit_Price_Pct: float = 0.0
    v_SL_Locked: bool = False
    v_Frozen_SL: float = 0.0
    v_Holiday_Block: bool = False
    v_Registry_Expired: bool = False
    v_Weekly_MA_Fast: float = 0.0
    v_Weekly_MA_Slow: float = 0.0
    v_Weekly_Filter: bool = False
    v_Prev_MP: int = 0
    v_ReEntry_Armed: bool = False
    v_ReEntry_Price: float = 0.0
    v_IsReEntry: bool = False
    v_Last_EntryPrice: float = 0.0
    v_Frozen_Gap: float = 0.0
    v_Frozen_MABase: float = 0.0
    v_Frozen_SL_Orig: float = 0.0
    v_Wk_Entry_Fast: bool = False
    v_Wk_Entry_Slow: bool = False
    v_TrendRatio: float = 0.0
    v_Wk_Now_Fast: bool = False
    v_Wk_Now_Slow: bool = False
    v_Wk_Tier_OK: bool = False
    v_DT_OK: bool = True
    v_PrevTT: int = 0
    v_NP_Base: float = 0.0
    v_LossRun: int = 0
    v_SkipLeft: int = 0
    v_Guard_D: float = 0.0
    v_PrevDayKey: int = 0
    v_DayLossRun: int = 0
    v_DayBlock: bool = False


def precompute(b: list[Bar], daily: list[Bar], weekly: list[Bar], p: dict) -> list[dict]:
    """收盤指標（每根 45 分 K 一次，先算好）。"""
    n = len(b)
    cl = [x.close for x in b]
    tr = [b[0].high - b[0].low] + [max(y.high, x.close) - min(y.low, x.close) for x, y in zip(b, b[1:])]

    def sma(a, L, i):
        return sum(a[i - L + 1:i + 1]) / L if i - L + 1 >= 0 else None

    L60, L20, LA = int(p["Length60"]), int(p["Length20"]), int(p["ATR_Length"])
    D, W = HTF(daily), HTF(weekly)
    out = []
    for i in range(n):
        j = D.last_closed(b[i].mc_date, b[i].mc_time)
        w = W.last_closed(b[i].mc_date, b[i].mc_time)
        sN = int(p["DTrend_Slope_N"])
        out.append(dict(
            maBase=sma(cl, L60, i), maTrail=sma(cl, L20, i),
            atr=sma(tr, LA, i) if i >= LA else None,
            datr=D.atr(j, LA, 1) if j >= 0 else None,
            wf=W.sma_close(w, int(p["Weekly_MA_Fast"])) if w >= 0 else None,
            ws=W.sma_close(w, int(p["Weekly_MA_Slow"])) if w >= 0 else None,
            wc=W.close[w] if w >= 0 else None,
            dtf=D.sma_close(j, int(p["DTrend_Fast"]), 1) if j >= 0 else None,
            dts=D.sma_close(j, int(p["DTrend_Slow"]), 1) if j >= 0 else None,
            dtsa=D.sma_close(j, int(p["DTrend_Slow"]), 1 + sN) if j >= 0 else None,
        ))
    return out


def settlement_day(mc_date: int) -> bool:
    """.pla 的靜態結算日：每月第三個週三。"""
    d = mc_date_to_date(mc_date)
    return d.isoweekday() == 3 and 15 <= d.day <= 21


def close_bar_update(v: V, p: dict, ind: dict, close: float, prev_close: float, acct, mc_date: int,
                     mc_time: int, tails: set[int]) -> None:
    """收盤那個點（BarStatus = 2）才做的狀態更新（.pla 第 1 段）。"""
    # 1. 指標與突破
    prev_bl = v.Breakout_Level
    v.maBase, v.maTrail = ind["maBase"], ind["maTrail"]
    v.Current_ATR, v.Daily_ATR = ind["atr"], ind["datr"]
    v.Breakout_Level = v.maBase + v.Current_ATR * p["Entry_Multiplier"]
    v.Cond_Breakout = (close > v.Breakout_Level) and (prev_close <= prev_bl)
    # 1a. 週線濾網（OR）、日線閘門、交易日、連虧
    v.v_Weekly_MA_Fast, v.v_Weekly_MA_Slow = ind["wf"], ind["ws"]
    wc = ind["wc"]
    v.v_Weekly_Filter = (wc > v.v_Weekly_MA_Fast) or (wc > v.v_Weekly_MA_Slow)
    v.v_DT_OK = True
    if p["DTrend_Gate"] != 0:
        v.v_DT_OK = ind["dtf"] > ind["dts"]
        if p["DTrend_Slope_N"] > 0 and ind["dts"] > ind["dtsa"]:
            v.v_DT_OK = True
    dk = mc_date_to_date(mc_date).toordinal() + (1 if mc_time >= 1500 else 0)
    if dk != v.v_PrevDayKey:
        v.v_DayLossRun = 0
        v.v_DayBlock = False
    v.v_PrevDayKey = dk
    if acct.mp == 0:
        if acct.total_trades != v.v_PrevTT:
            last = acct.net_profit - v.v_NP_Base
            v.v_DayLossRun = v.v_DayLossRun + 1 if last < 0 else 0
            if p["Day_Loss_Stop_N"] > 0 and v.v_DayLossRun >= p["Day_Loss_Stop_N"]:
                v.v_DayBlock = True
            v.v_LossRun = v.v_LossRun + 1 if last < 0 else 0
            if p["Loss_Pause_N"] > 0 and v.v_LossRun >= p["Loss_Pause_N"]:
                v.v_SkipLeft = int(p["Loss_Pause_K"])
                v.v_LossRun = 0
        v.v_NP_Base = acct.net_profit
    v.v_PrevTT = acct.total_trades
    # 1b. 再進場用的趨勢狀態
    v.v_TrendRatio = (close - v.maBase) / v.v_Frozen_Gap if v.v_Frozen_Gap > 0 else 0.0
    v.v_Wk_Now_Fast = wc > v.v_Weekly_MA_Fast
    v.v_Wk_Now_Slow = wc > v.v_Weekly_MA_Slow
    v.v_Wk_Tier_OK = not ((v.v_Wk_Entry_Fast and not v.v_Wk_Now_Fast) or
                          (v.v_Wk_Entry_Slow and not v.v_Wk_Now_Slow))
    # 1c. 假日尾盤與登錄表到期
    v.v_Holiday_Block = mc_time <= 500 and mc_date in tails
    v.v_Registry_Expired = mc_date > p["Registry_Valid_Until"]
    if v.v_Registry_Expired:
        v.v_Holiday_Block = True
