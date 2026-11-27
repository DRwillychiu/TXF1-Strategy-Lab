"""5 分 K（L6／S16 用）：1 分 K 依收盤戳記往上取整聚合；日盤 08:46–13:45、夜盤 15:01–05:00。

和 `strategies/s16_s_v1_26.py` 的 aggregate_5m 同一套邏輯（2026-11-27 複製；strategies 層不准 import quotes，所以 S16 研究單檔保留自己那份）。L6 模組化組裝檔的考題用這份。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable

BAR_MIN = 5


from txfcore.types.bar5 import Bar5  # noqa: E402


def _in_session(mins: int) -> bool:
    """1 分 K 收盤戳記（當日分鐘數）是否在交易時段：日盤 08:46–13:45、夜盤 15:01–05:00。"""
    return (526 <= mins <= 825) or mins >= 901 or mins <= 300


def aggregate_5m(minutes: Iterable, start: datetime | None = None,
                 end: datetime | None = None) -> list[Bar5]:
    """1 分 K（txfcore Bar）→ 5 分 K。收盤戳記往上取到 5 分；23:56–24:00 戳 隔日 00:00。

    與 txfcore.quotes.bars.aggregate_bars 同語意（半開半閉、以收盤戳記），只是用算術取格，
    一分鐘一次查表太慢（7 年 230 萬根）。tests 裡有一個月份的等價比對。
    """
    out: list[Bar5] = []
    cur_key = None
    for m in minutes:
        d = m.mc_date
        dd = date(1900 + d // 10000, d // 100 % 100, d % 100)
        t = m.mc_time
        mins = (t // 100) * 60 + t % 100
        if not _in_session(mins):
            continue
        dt = datetime(dd.year, dd.month, dd.day, t // 100, t % 100)
        if start and dt < start:
            continue
        if end and dt > end:
            break
        up = -(-mins // BAR_MIN) * BAR_MIN
        key = datetime(dd.year, dd.month, dd.day) + timedelta(minutes=up)
        if key != cur_key:
            out.append(Bar5(key, m.open, m.high, m.low, m.close, m.volume))
            cur_key = key
        else:
            b = out[-1]
            b.h = max(b.h, m.high)
            b.l = min(b.l, m.low)
            b.c = m.close
            b.v += m.volume
    return out


