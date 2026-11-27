"""損失記憶與回撤防守（L5 v19.20）。平倉損益以「點數／口」計，只在空手根檢查。

一筆平倉虧損 ≥ trig_pts → 啟動（記住虧損大小與虧損前的平倉損益）；平倉損益回到虧損前水準 → 解除。
State_Start_Date 之前一律不啟動（只認實盤起的損益）。Def_DD_Pts > 0 時另有回撤防守（預設關）。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class LossMemory:
    ce_base: float = 0.0
    ce_peak: float = 0.0
    prev_tt: int = 0
    armed: bool = False
    ref: float = 0.0
    target: float = 0.0
    def_on: bool = False

    def update(self, flat: bool, total_trades: int, ce: float, mc_date: int, mode: float, trig_pts: float,
               def_dd_pts: float, manual_reset: bool, state_start: float) -> None:
        if flat:
            if total_trades != self.prev_tt:
                last = ce - self.ce_base
                if mode > 0 and last <= -trig_pts:
                    self.armed, self.ref, self.target = True, -last, self.ce_base
            self.ce_base = ce
        self.prev_tt = total_trades
        if self.armed and ce >= self.target:
            self.armed = False
        if mode == 0:
            self.armed = False
        self.ce_peak = max(self.ce_peak, ce)
        dd = self.ce_peak - ce
        if def_dd_pts > 0:
            if dd >= def_dd_pts:
                self.def_on = True
            elif self.def_on and dd <= def_dd_pts / 2:
                self.def_on = False
        else:
            self.def_on = False
        if manual_reset or (state_start > 0 and mc_date < state_start):
            self.armed = self.def_on = False
            self.ce_peak = ce

    def legs_ok(self, mode: float, alpha: float, plan_bot: float, plan_mid: float) -> tuple[bool, bool]:
        """啟動中：計畫停損 > alpha × 虧損 → 跳過該腿（mode 2 只管 Mid）；回撤防守中跳過 Mid。"""
        ok_bot = ok_mid = True
        if self.armed:
            if mode == 1 and plan_bot > alpha * self.ref:
                ok_bot = False
            if plan_mid > alpha * self.ref:
                ok_mid = False
        if self.def_on:
            ok_mid = False
        return ok_bot, ok_mid
