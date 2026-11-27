"""L1_TrendLong V1.1.0（＝V3.8 ＋ 2027 假日表）—— 逐 tick（IOG）組裝檔。

對象：strategies/live/L1_TrendLong/L1_TrendLong.pla（MC 載入名 WILLY_ATR_LONG_60M）。
參數：config/strategies/L1_v1.1.0.toml（載入時比對 .pla）。
答案卷：docs/ops/L1_mc_check_20261122/MC_L1_v1.1.0_report_20261122.xls。

組裝檔只做三件事：算行情狀態 → 問進場模組 → 問出場模組。自己不寫任何規則、不直接下單。

  行情狀態／能不能做   `gates/l1_bar_state`（45 分指標、日線閘門、週線濾網、連虧、再進場狀態、假日、結算日）
                       日 K／週 K 與 `of Data2/3`：`gates/l1_htf_bars`
  進場模組             `entries/atr_breakout_long`   TL_Entry（市價）、TL_ReEntry（買進停損）＋引擎停損
  出場模組             `exits/atr_trail_long`        TL_SL／TL_SP／TL_TP／TL_TSL、TL_SP_Gap／TL_SL_Gap、強制出場四張
  引擎                 `signals/l1_iog_engine`（每根 4 個價格點、撮合、引擎停損）

下單表：ORDER_TABLE（＝ 兩個模組的 ORDERS），考題逐列對上架 .pla。

MC 變數語意（照抄才對得上）：
    一般變數   盤中每個點都從「上一根收盤時的值」重算，只有收盤那個點的結果留下
    IntraBarPersist（posbleProfit_Long、stopProfitPrice_L、v_Trail_High）
               盤中每個點都留下，但收盤那個點回到上一根收盤值再算（ibp_mode="close_rollback"）。
               2026-11-23 實證：照 MC 文件「每點都留下」（"persist"）在第 6 筆就對不上
               （2025-09-08 09:30 那根高點 24674 讓 Python 鎖利 24520，MC 沒有）；
               "close_rollback" 與 "none"（完全不留）都 120／120 相同，這份資料分不出兩者。
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

from txfcore.config.loader import ROOT, load_strategy
from txfcore.modules.entries import atr_breakout_long as entry
from txfcore.modules.exits import atr_trail_long as exits
from txfcore.modules.gates.l1_bar_state import V, close_bar_update, precompute, settlement_day
from txfcore.modules.gates.l1_htf_bars import build_daily, build_weekly
from txfcore.modules.orders import check_split
from txfcore.modules.signals.l1_iog_engine import Account, Order, run_iog
from txfcore.types.bar import Bar

STRATEGY_NAME = "L1_TrendLong"
VERSION = "V1.1.0"
CFG_KEY = "L1_v1.1.0"
CONFIG = load_strategy(CFG_KEY, check=False)
ENTRY_ORDERS, EXIT_ORDERS = entry.ORDERS, exits.ORDERS
ORDER_TABLE = ENTRY_ORDERS + EXIT_ORDERS
check_split(ENTRY_ORDERS, EXIT_ORDERS)
__all__ = ["V", "L1Script", "run", "load_params", "holiday_tails"]


def load_params() -> dict:
    return dict(load_strategy(CFG_KEY)["params"])


def holiday_tails(pla: str | Path) -> set[int]:
    txt = (ROOT / pla).read_text(encoding="utf-8", errors="replace")
    return {int(v) for v in re.findall(r"Holiday_Tail\[\d+\]\s*=\s*(\d+)\s*;", txt)}


class L1Script:
    def __init__(self, b45: list[Bar], daily: list[Bar], weekly: list[Bar], p: dict,
                 tails: set[int], start_index: int, ibp_mode: str = "close_rollback") -> None:
        self.b, self.p, self.tails, self.start = b45, p, tails, start_index
        self.ibp_mode = ibp_mode
        self.v = V()
        self.ibp = exits.TrailIBP()
        self._ibp_close = (0.0, 0.0, 0.0)
        self.ind = precompute(b45, daily, weekly, p)

    def ready(self, i: int) -> bool:
        return all(x is not None for x in self.ind[i].values())

    # ---- 每個價格點一次 ----
    def on_tick(self, i: int, k: int, close: float, is_close: bool, acct: Account):
        if i < self.start:
            return [], None
        p, bar, ind = self.p, self.b[i], self.ind[i]
        v = self.v if is_close else copy.copy(self.v)
        if self.ibp_mode == "none" or (self.ibp_mode == "close_rollback" and is_close):
            self.ibp.restore(self._ibp_close)
        if is_close:
            close_bar_update(v, p, ind, close, self.b[i - 1].close, acct, bar.mc_date, bar.mc_time, self.tails)
        settlement = settlement_day(bar.mc_date)
        kill = bool(p["Manual_Kill_Switch"])
        mp = acct.mp

        orders: list[Order] = []
        stop_pts = entry.guard(v, p, mp, close)
        if is_close:
            orders += entry.entry_orders(v, p, mp, close, kill, settlement)
        orders += exits.exit_orders(v, self.ibp, p, mp, acct.entry_price, close, is_close, ind["wc"],
                                    bar.mc_time, settlement, kill)
        if is_close:
            v.v_Prev_MP = acct.mp
            self._ibp_close = self.ibp.snapshot()
        return orders, stop_pts

    # 舊名稱相容（研究腳本會讀）
    @property
    def posbleProfit_Long(self) -> float:
        return self.ibp.posbleProfit_Long

    @property
    def stopProfitPrice_L(self) -> float:
        return self.ibp.stopProfitPrice_L

    @property
    def v_Trail_High(self) -> float:
        return self.ibp.v_Trail_High


def run(b45: list[Bar], mins: list[Bar], start_date: int = 0,
        params: dict | None = None, qty: int = 2, ibp_mode: str = "close_rollback") -> Account:
    """b45：1 分 K 聚合的 45M（呼叫端用 quotes.bars.aggregate_bars(mins, 45)；策略層不碰報價）。
    mins：同一段 1 分 K，用來重建日 K、週 K。
    start_date：從這天起才開始計算；之前的 K 棒只供指標暖機。
    """
    daily = build_daily(mins)
    weekly = build_weekly(daily)
    p = params or load_params()
    tails = holiday_tails(CONFIG["pla"])
    sc = L1Script(b45, daily, weekly, p, tails, 0, ibp_mode)
    sc.start = next(i for i in range(len(b45)) if sc.ready(i) and b45[i].mc_date >= start_date)
    return run_iog(b45, sc, qty)
