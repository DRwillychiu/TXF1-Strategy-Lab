"""5 分 K 的資料型別（L6／S16 共用）。收盤戳記 dt；mc_date／mc_time 照 MC 格式。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class Bar5:
    dt: datetime          # 收盤戳記
    o: float
    h: float
    l: float
    c: float
    v: float

    @property
    def mc_date(self) -> int:
        return (self.dt.year - 1900) * 10000 + self.dt.month * 100 + self.dt.day

    @property
    def mc_time(self) -> int:
        return self.dt.hour * 100 + self.dt.minute
