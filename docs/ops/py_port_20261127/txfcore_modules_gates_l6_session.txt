"""L6 V1.0.0 的能不能做：行事曆（假日尾盤、登錄表、結算日＋遞延表）、時段（第一根、最後一根、尾盤）、
跳空濾網、同時段波動門檻（TOD）。只算布林與數字，不下單。行號對照 `strategies/research/L6_MACrossShort/L6_v1.0.0/`。
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

BAR_MIN = 5
GAP_KB_GROUP_1 = (3, 4, 9, 10, 15)      # v1.0.0 固定 Gap_KB_Group ＝ 1


def _t2m(t: int) -> int:
    return (t // 100) * 60 + t % 100


def _m2t(m: int) -> int:
    m %= 1440
    return (m // 60) * 100 + m % 60


def calendar(b, p: dict, holidays: set[int], settle_shift: tuple[set[int], set[int]]) -> tuple[bool, bool, bool]:
    """（登錄表到期, 假日尾盤, 結算日）。假日含登錄表到期；結算日 ＝ 第三個週三，再套遞延表。"""
    dte, t = b.mc_date, b.mc_time
    registry_expired = dte > p["Registry_Valid_Until"]
    holiday = (t <= 500 and dte in holidays) or registry_expired
    settle = (b.dt.weekday() + 1) % 7 == 3 and 15 <= b.dt.day <= 21
    if dte in settle_shift[0]:
        settle = False
    if dte in settle_shift[1]:
        settle = True
    return registry_expired, holiday, settle


def first_bar_type(o: float, h: float, l: float, c: float, p: dict) -> int:
    """時段第一根 K 棒的 17 型分類（SECTION 4.5）。"""
    rng = h - l
    up = c > o
    if rng <= 0:
        return 0
    body = abs(c - o) / rng
    ush = (h - max(o, c)) / rng
    dsh = (min(o, c) - l) / rng
    sr = p["KB_Shadow_Ratio"]
    if body >= p["KB_Body_Long"]:
        return 1 if up else 2
    if body >= p["KB_Body_Mid"]:
        return (3 if up else 4) if dsh >= sr * ush else (5 if up else 6) if ush >= sr * dsh else (7 if up else 8)
    if body >= p["KB_Body_Small"]:
        return (9 if up else 10) if dsh >= sr * ush else (11 if up else 12) if ush >= sr * dsh else (13 if up else 14)
    return 15 if dsh >= sr * ush else 16 if ush >= sr * dsh else 17


@dataclass(slots=True)
class Session:
    """時段狀態（跨根保留）。"""
    in_day1: bool = False
    in_night1: bool = False
    bars_in_sess: int = 0
    gap_pct: float = 0.0
    first_rise: float = 0.0
    kb_type: int = 0
    in_day: bool = False
    in_night: bool = False
    sess_last: bool = False

    def update(self, bars, i: int, cb: int, p: dict) -> None:
        b = bars[i]
        t = b.mc_time
        self.in_day = 845 < t <= 1345
        self.in_night = t > 1500 or t <= 500
        gap_min = 0
        if cb > 1:
            gap_min = (b.dt.date() - bars[i - 1].dt.date()).days * 1440 + (_t2m(t) - _t2m(bars[i - 1].mc_time))
        gap_seen = p["Sess_GapReset_On"] != 0 and cb > 1 and gap_min > BAR_MIN
        day_first = night_first = False
        if cb > 1:
            day_first = self.in_day and (not self.in_day1 or gap_seen)
            night_first = self.in_night and (not self.in_night1 or gap_seen)
        first = day_first or night_first
        if first:
            self.bars_in_sess = 1
        elif self.in_day or self.in_night:
            self.bars_in_sess += 1
        else:
            self.bars_in_sess = 0
        self.sess_last = (self.in_day and t == p["Sess_Day_End"]) or (self.in_night and t == p["Sess_Night_End"])
        if first:
            prev_c = bars[i - 1].c
            self.gap_pct = (b.o - prev_c) / prev_c * 100 if prev_c > 0 else 0.0
            self.first_rise = (b.c - b.o) / b.o * 100 if b.o > 0 else 0.0
            self.kb_type = first_bar_type(b.o, b.h, b.l, b.c, p)

    def end_bar(self) -> None:
        self.in_day1, self.in_night1 = self.in_day, self.in_night

    def gap_block(self, p: dict) -> bool:
        """跳空濾網：開低後第一根反彈、或開低且第一根屬第 1 組型態，前幾根不進場。"""
        blk = False
        n = self.bars_in_sess
        if p["Gap_Filter_On"] != 0 and 1 <= n <= p["Gap_Scope_Bars"]:
            if (self.in_day and p["Gap_Day_On"] != 0) or (self.in_night and p["Gap_Night_On"] != 0):
                if self.gap_pct <= -p["Gap_Down_Min_Pct"] and self.first_rise >= p["Gap_Rise_Min_Pct"]:
                    blk = True
        if (p["Gap_KB_Gate_On"] != 0 and 1 <= n <= p["Gap_KB_Scope_Bars"]
                and self.gap_pct <= -p["Gap_Down_Min_Pct"] and self.kb_type in GAP_KB_GROUP_1):
            blk = True
        return blk

    def last_block(self, p: dict) -> bool:
        return p["Sess_LastBar_Block_On"] != 0 and self.sess_last

    def tail_ok(self, t: int, p: dict) -> bool:
        """尾盤不進場：訊號要比 Tail_NoEntry_From／Tail_DayNoEntry_From 早 Tail_Signal_Lead_Bars 根。"""
        lead = int(p["Tail_Signal_Lead_Bars"]) * BAR_MIN
        tail_cut = _m2t(_t2m(int(p["Tail_NoEntry_From"])) - lead)
        day_cut = _m2t(_t2m(int(p["Tail_DayNoEntry_From"])) - lead)
        return (self.in_day and t <= day_cut) or (self.in_night and (t <= tail_cut or t > 500))


@dataclass(slots=True)
class TodGate:
    """同時段波動門檻：同一個 HH:MM 過去 TOD_Gate_Days 天的 ATR%，這一根要 ≥ 第 TOD_Gate_Q 百分位。"""
    buf: dict = field(default_factory=dict)

    def check_and_store(self, t: int, atr: float, close: float, want: bool, p: dict) -> bool:
        days = int(min(p["TOD_Gate_Days"], 120))
        ok = True
        if days > 0 and close > 0:
            ap = atr / close * 100
            hist = self.buf.setdefault((t // 100) * 12 + (t % 100) // 5, deque(maxlen=days))
            if want and len(hist) >= days // 2:
                srt = sorted(hist)
                # MC 取「數學上的」IntPortion(N×Q)：90×0.70 浮點是 62.999…，MC 取 63（2026-11-19 實證），加 1e-9
                ok = ap >= srt[min(len(srt) - 1, int(len(srt) * p["TOD_Gate_Q"] + 1e-9))]
            hist.append(ap)
        return ok
