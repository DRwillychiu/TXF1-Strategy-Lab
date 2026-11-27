"""L5 雙腿（箱底 Bot、中線 Mid）的計畫停損、報酬風險比、進場那根的引擎停損、凍結停利價。"""
from __future__ import annotations

from dataclasses import dataclass

TICK = 1.0


@dataclass(frozen=True, slots=True)
class LegPlan:
    plan_bot: float
    plan_mid: float
    rr_bot: float
    rr_mid: float


def leg_plan(top: float, btm: float, buf: float, sig_rng_pct: float, p: dict,
             prev_day_pts: float, prev_wk_pts: float) -> LegPlan:
    mid, reward = (top + btm) / 2, (top - btm) / 2
    rr = reward / buf if buf > 0 else 0.0
    minpt = max(p["Stop_Min_Pts"], TICK)
    plan_bot = plan_mid = buf
    if p["Stop_Day_On"]:
        plan_bot = max(btm * sig_rng_pct * p["Stop_Day_Pct"] / 10000, minpt)
        plan_mid = max(mid * sig_rng_pct * p["Stop_Day_Pct"] / 10000, minpt)
    if p["SL_Pct"] > 0:
        plan_bot = min(plan_bot, btm * p["SL_Pct"] / 100)
        plan_mid = min(plan_mid, mid * p["SL_Pct"] / 100)
    rr_bot = rr_mid = rr
    if 1 <= p["RR_Mode"] <= 3:
        rb, rm = {1: (plan_bot, plan_mid), 2: (prev_day_pts, prev_day_pts)}.get(int(p["RR_Mode"]),
                                                                              (prev_wk_pts, prev_wk_pts))
        rr_bot = reward / rb if rb > 0 else 0.0
        rr_mid = reward / rm if rm > 0 else 0.0
    return LegPlan(plan_bot, plan_mid, rr_bot, rr_mid)


def entry_guard_distance(close: float, top: float, btm: float, buf: float, sig_rng_pct: float, p: dict) -> float:
    """進場那根的 SetStopLoss 距離：|收盤 −（箱底 − 4.5 ATR）|；日振幅模式與 % 上限照 .pla。"""
    g = abs(close - (btm - buf))
    if p["Stop_Day_On"]:
        g = max(top * sig_rng_pct * p["Stop_Day_Pct"] / 10000, max(p["Stop_Min_Pts"], TICK))
    if p["SL_Pct"] > 0:
        g = min(g, (top if p["Stop_Day_On"] else btm) * p["SL_Pct"] / 100)
    return g


def frozen_tp(entry: float, top: float, btm: float, sig_rng_pct: float, p: dict) -> tuple[float, float]:
    """持倉第一根鎖住的停利價（Bot, Mid）。TP_Mode 1 ＝ 空間 %；2 ＝ 日振幅 %；不高於進場就用 前跑價。"""
    mid = (top + btm) / 2
    tb = tm = 0.0
    if p["TP_Mode"] == 1:
        tb = entry + (mid - entry) * p["TP_Room_Pct"] / 100
        tm = entry + (top - entry) * p["TP_Room_Pct"] / 100
    elif p["TP_Mode"] == 2:
        tb = tm = entry + entry * sig_rng_pct * p["TP_Day_Pct"] / 10000
    if tb <= entry:
        tb = mid - p["FrontRun_Ticks"] * TICK
    if tm <= entry:
        tm = top - p["FrontRun_Ticks"] * TICK
    return tb, tm
