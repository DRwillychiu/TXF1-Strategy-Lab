"""時段閘（訊號根收盤戳 → 下一根成交會不會落在禁區）。L3、L5 用。"""
from __future__ import annotations

from txfcore.types.mctime import DayOfWeek, day_of_week


def night_only_block(mc_time: int) -> bool:
    """只做夜盤：05:00 那根（→ 隔天 08:45 成交）與 09:00–13:45 擋。L3 Night_Only。"""
    return mc_time == 500 or 900 <= mc_time <= 1345


def opening_block(mc_time: int, end: int) -> bool:
    """開盤波動封鎖：05:00 那根與 09:00 ≤ t < end。end ≤ 0 ＝ 關。L3 Open_Block_End。"""
    return end > 0 and (mc_time == 500 or 900 <= mc_time < end)


def l5_entry_allowed(mc_date: int, mc_time: int, night_only: bool, no_fri_night: bool) -> bool:
    """L5 進場時段：04:00–05:00 擋、週六 13:30 起擋；可選只做夜盤、週五夜盤不進。"""
    dow = day_of_week(mc_date)
    if 400 <= mc_time <= 500:
        return False
    if dow is DayOfWeek.SAT and mc_time >= 1330:
        return False
    if night_only and 900 <= mc_time <= 1345:
        return False
    if no_fri_night and ((dow is DayOfWeek.FRI and mc_time > 1500) or dow is DayOfWeek.SAT):
        return False
    return True
