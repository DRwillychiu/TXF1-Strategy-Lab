"""L6 V1.0.0 的行情狀態：ZLEMA 快慢線交叉、5 分 ATR、下殺斜率、K 棒型態是否偏多。只算數字，不下單。"""
from __future__ import annotations

from dataclasses import dataclass, field

from txfcore.modules.signals.kb_patterns import kb_code


@dataclass(slots=True)
class ZlemaCross:
    zf: float | None = None
    zs: float | None = None
    zf1: float = 0.0
    zs1: float = 0.0

    def update(self, C: list[float], i: int, fast: float, slow: float) -> None:
        fl, sl = int((fast - 1) / 2), int((slow - 1) / 2)
        kf, ks = 2.0 / (fast + 1), 2.0 / (slow + 1)
        pf, ps_ = 2 * C[i] - C[i - fl], 2 * C[i] - C[i - sl]
        self.zf1, self.zs1 = (self.zf if self.zf is not None else 0.0), (self.zs if self.zs is not None else 0.0)
        self.zf = pf if self.zf is None else self.zf + kf * (pf - self.zf)
        self.zs = ps_ if self.zs is None else self.zs + ks * (ps_ - self.zs)

    @property
    def death(self) -> bool:
        return self.zf1 >= self.zs1 and self.zf < self.zs

    @property
    def golden(self) -> bool:
        return self.zf1 <= self.zs1 and self.zf > self.zs

    @property
    def fast_below(self) -> bool:
        return self.zf < self.zs


def atr(H, L, C, i: int, n: int) -> float:
    s = 0.0
    for k in range(n):
        j = i - k
        s += max(H[j], C[j - 1]) - min(L[j], C[j - 1])
    return s / n


def slope_pass(bars, C, i: int, cb: int, min_rate: float) -> bool:
    """下殺斜率：（前一根收盤 − 這一根收盤）÷ 收盤 × 100 ÷ 經過分鐘 > MinSlope_Rate。"""
    if cb > 1:
        el = (bars[i].mc_time // 100 * 60 + bars[i].mc_time % 100) - (bars[i - 1].mc_time // 100 * 60 + bars[i - 1].mc_time % 100)
        if el <= 0:
            el += 1440
    else:
        el = 0
    rate = ((C[i - 1] - C[i]) / C[i] * 100) / el if (C[i] != 0 and el > 0) else 0.0
    return rate > min_rate


@dataclass(slots=True)
class BullPattern:
    """K 棒型態代碼（33 型）；偏多 ＝ 16–28 或缺口型 31–33（v1.0.0 固定 KB_Gap_Pat ＝ 1）。"""
    kb: dict = field(default_factory=lambda: dict(R2=0.0, B2=0.0, T2=0.0, M2=0.0, S2=0.0, N2=0.0, L2=False,
                                                  R3=0.0, R4=0.0, B3=0.0, B4=0.0, L3=False, L4=False))

    def bull_now(self, p: dict, O, H, L, C, i: int, bars_in_sess: int) -> bool:
        code = kb_code(p, True, O, H, L, C, i, bars_in_sess, self.kb)
        return (16 <= code <= 28) or (31 <= code <= 33)
