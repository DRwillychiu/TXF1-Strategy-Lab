"""前一日振幅停損（L3 v18 起）：距離 ＝ 價格 × 前日振幅% × N%，下限點數，再套 % 上限與點數上限。"""
from __future__ import annotations


def prev_day_range_pct(high1: float, low1: float, close1: float) -> float:
    """(High − Low) ÷ Close × 100；Close ≤ 0 回 0。"""
    return (high1 - low1) / close1 * 100 if close1 > 0 else 0.0


def day_range_stop_distance(price: float, rng_pct: float, day_pct: float, min_pts: float,
                            cap_pct: float = 0.0, cap_pts: float = 0.0) -> float:
    d = price * rng_pct * day_pct / 10000
    if d < min_pts:
        d = min_pts
    if cap_pct > 0:
        d = min(d, price * cap_pct / 100)
    if cap_pts > 0:
        d = min(d, cap_pts)
    return d
