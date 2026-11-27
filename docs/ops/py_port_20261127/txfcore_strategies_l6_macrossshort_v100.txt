"""L6_MACrossShort V1.0.0（上架版，2026-11-20 起；精簡版 Build 2611202，邏輯＝S16 v1.28.1 B）—— 組裝檔。

組裝檔只做三件事：算行情狀態 → 問進場模組 → 問出場模組。自己不寫任何規則、不直接下單。

  行情狀態   ZLEMA 交叉、ATR、斜率、K 棒型態 `signals/l6_signals`（型態代碼 `signals/kb_patterns`）
  能不能做   行事曆、時段、跳空、尾盤、同時段波動門檻 `gates/l6_session`
  進場模組   `entries/ma_cross_short`        SE_MA_DeathCross（市價）、SE_MA_ReEntry（賣出停損）＋引擎停損
  出場模組   `exits/ma_cross_short_exit`     13 張（強制出場、快速停損、保本／結構、黃金交叉、% 停利、時間、停損）
  撮合       `signals/l6_engine`（5 分 K，MC12 傳統模式）

下單表：ORDER_TABLE（＝ 兩個模組的 ORDERS），考題逐列對上架 .pla。
參數：`config/strategies/L6_v1.0.0.toml`（59 個 input，載入時比對 .pla）。
資料：`txfcore/quotes/bars5.aggregate_5m`（1 分 K → 5 分 K）。
考題：`tests/test_port_l6_v100.py`（MC 11/22 報表 145 筆逐筆相同）。
舊單檔 `s16_s_v1_26.py` 保留給 S16 研究與舊考題。
"""
from __future__ import annotations

import re
from pathlib import Path

from txfcore.config.loader import ROOT, load_strategy
from txfcore.modules.entries import ma_cross_short as entry
from txfcore.modules.exits import ma_cross_short_exit as exits
from txfcore.modules.gates.l6_session import Session, TodGate, calendar
from txfcore.modules.orders import check_split
from txfcore.modules.signals.l6_engine import Result, run_short
from txfcore.modules.signals.l6_signals import BullPattern, ZlemaCross, atr, slope_pass

STRATEGY_NAME = "L6_MACrossShort"
VERSION = "V1.0.0"
CFG_KEY = "L6_v1.0.0"
CONFIG = load_strategy(CFG_KEY, check=False)
ENTRY_ORDERS, EXIT_ORDERS = entry.ORDERS, exits.ORDERS
ORDER_TABLE = ENTRY_ORDERS + EXIT_ORDERS
check_split(ENTRY_ORDERS, EXIT_ORDERS)


def load_params() -> dict:
    return {k: (float(v) if not isinstance(v, bool) else v) for k, v in load_strategy(CFG_KEY)["params"].items()}


def calendar_tables(pla: str | Path) -> tuple[set[int], tuple[set[int], set[int]]]:
    """.pla 的假日尾盤表、結算日遞延表（第 3 週三休市要取消的日, 順延後的結算日）。"""
    txt = (ROOT / pla).read_text(encoding="utf-8", errors="replace")
    tails = {int(d) for d in re.findall(r"Holiday_Tail\[\d+\]\s*=\s*(\d+)\s*;", txt)}
    skip = {int(d) for d in re.findall(r"if Date = (\d+) then v_Settlement_Day = False;", txt)}
    add = {int(d) for d in re.findall(r"if Date = (\d+) then v_Settlement_Day = True;", txt)}
    return tails, (skip, add)


class L6Script:
    def __init__(self, bars, p: dict, holidays: set[int], settle_shift: tuple[set[int], set[int]]) -> None:
        self.bars, self.p, self.holidays, self.shift = bars, p, holidays, settle_shift
        self.O = [b.o for b in bars]; self.H = [b.h for b in bars]
        self.L = [b.l for b in bars]; self.C = [b.c for b in bars]
        self.z, self.sess, self.tod, self.kb = ZlemaCross(), Session(), TodGate(), BullPattern()
        self.re, self.xit = entry.ReEntry(), exits.ShortExit()
        self.prev_mp = 0

    def on_bar(self, i: int, cb: int, mp: int, entry_px: float):
        p, b, C = self.p, self.bars[i], self.C
        t = b.mc_time
        # 1. 能不能做與行情狀態
        registry_expired, holiday, settle = calendar(b, p, self.holidays, self.shift)
        self.z.update(C, i, p["ZLEMA_Fast"], p["ZLEMA_Slow"])
        self.sess.update(self.bars, i, cb, p)
        gap_block, last_block = self.sess.gap_block(p), self.sess.last_block(p)
        tail_ok = self.sess.tail_ok(t, p)
        death, golden = self.z.death, self.z.golden
        self.re.update(self.prev_mp, mp, golden, not self.z.fast_below, death)
        a = atr(self.H, self.L, C, i, int(p["ATR_Len"]))
        if mp == -1:
            self.re.last_entry = entry_px
        self.xit.on_bar(mp, entry_px, a, cb, self.re.is_reentry, p)
        guard = entry.guard_distance(a, C[i], p) if mp >= 0 else None
        sp = slope_pass(self.bars, C, i, cb, p["MinSlope_Rate"])
        bull = self.kb.bull_now(p, self.O, self.H, self.L, C, i, self.sess.bars_in_sess)
        dc_gate = (not bull) and death and sp
        kill = bool(p["Manual_Kill_Switch"])
        common = (tail_ok and not settle and not holiday and not registry_expired
                  and not kill and not gap_block and not last_block)
        tod_ok = self.tod.check_and_store(t, a, C[i], mp == 0 and dc_gate, p)
        # 2. 進場模組
        orders = self.re.entry_orders(p, mp, dc_gate, common, tod_ok, self.z.fast_below, sp, not bull, C[i])
        # 3. 出場模組
        if mp == -1:
            orders += self.xit.exit_orders(p, entry_px=entry_px, C=C, i=i, cb=cb, t=t, kill=kill,
                                           registry_expired=registry_expired, holiday=holiday, settle=settle,
                                           golden=golden)
        self.sess.end_bar()
        self.prev_mp = mp
        return orders, guard


def run(bars, params: dict | None = None) -> Result:
    """bars：`txfcore.quotes.bars5.aggregate_5m` 產生的 5 分 K（需含指標暖機段）。"""
    p = params or load_params()
    holidays, shift = calendar_tables(CONFIG["pla"])
    return run_short(bars, L6Script(bars, p, holidays, shift))
