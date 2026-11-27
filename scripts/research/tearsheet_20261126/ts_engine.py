"""體檢共用：用合併 1 分 K 跑 L1–L6 的 Python 移植版，回傳統一格式的逐筆交易。可帶參數覆寫（敏感度用）。
交易列：(entry_dt, entry_label, entry_px, exit_dt, exit_label, exit_px, qty, net_ntd)；時間 'YYYY-MM-DD HH:MM'（MC K 棒結束時間）。
金額：MC 口徑（大台、含滑價）。不改任何策略檔。
"""
from __future__ import annotations
import csv, datetime as dt, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
DATA = ROOT / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt"
OUT = Path(__file__).resolve().parent / "out"
END = (1261125, 2359)
MC_END = "2026-11-21 05:00"
DIR = {"L1": 1, "L2": -1, "L3": 1, "L4": -1, "L5": 1, "L6": -1, "S3_S": -1}
PERIOD = {"L1": 45, "L2": 60, "L3": 15, "L4": 15, "L5": 15, "L6": 5, "S3_S": 1}
FIX = {"L1": "L1_v110", "L2": "L2_v110", "L3": "L3_v110", "L4": "L4_v110", "L5": "L5_v110"}
import os
L1_FROM = int(os.environ.get("L1_FROM", "1220101"))

from txfcore.types.mctime import mc_date_to_date
_ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")


class Feed:
    """每支策略的 K 棒只聚合一次，敏感度重跑時共用。"""
    def __init__(self, name: str):
        self.name = name
        if name in ("L2", "L3", "L4", "L5"):
            from txfcore.quotes import fast
            start = {"L2": 1180910, "L3": 1170103, "L4": 1190102, "L5": 1170103}[name]
            m = fast.load_minutes(DATA).between(start, END)
            if name == "L2":
                self.args = (m.bars(60).to_list(),)
            elif name == "L5":
                self.args = (m.bars(15).to_list(), m.daily().to_list(), m.weekly().to_list())
            else:
                self.args = (m.bars(15).to_list(), m.bars(60).to_list(), m.daily("last").to_list())
        elif name == "L1":
            from txfcore.quotes.bars import aggregate_bars
            from txfcore.quotes.history import MC12MinuteSource
            self.mins = [x for x in MC12MinuteSource(DATA).stream() if x.mc_date >= L1_FROM]
            self.b45 = list(aggregate_bars(self.mins, 45))
        elif name == "L6":
            from txfcore.quotes.history import MC12MinuteSource
            from txfcore.strategies import s16_s_v1_26 as s16
            self.bars = s16.aggregate_5m(MC12MinuteSource(DATA, validate=False).stream(),
                                         dt.datetime(2019, 1, 1), dt.datetime(2026, 11, 26, 5, 0))

    def defaults(self) -> dict:
        n = self.name
        if n == "L1":
            from txfcore.strategies import l1_trendlong_v110 as m
            return dict(m.load_params())
        if n == "L6":
            import test_port_l6_v100 as T6
            return dict(T6._params())
        return dict(self._mod().DEFAULT_PARAMS)

    def _mod(self):
        import importlib
        return importlib.import_module({"L2": "txfcore.strategies.l2_trendshort_v110", "L3": "txfcore.strategies.l3_consollong_v110",
                                        "L4": "txfcore.strategies.l4_consolshort_v110", "L5": "txfcore.strategies.l5_breakoutlong_v110"}[self.name])

    def run(self, over: dict | None = None) -> list[tuple]:
        n, over = self.name, over or {}
        if n == "L1":
            from txfcore.strategies import l1_trendlong_v110 as m
            acct = m.run(self.b45, self.mins, params={**self.defaults(), **over})
            return [(_ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, _ts(t.exit_date, t.exit_time), t.exit_label,
                     t.exit_price, t.qty, t.net_ntd) for t in acct.trades if t.exit_date]
        if n == "L6":
            import test_port_l6_v100 as T6
            from txfcore.strategies import s16_s_v1_26 as s16
            r = s16.run(self.bars, {**self.defaults(), **over}, s16.holiday_tail(T6.LIVE), settle_shift=s16.settle_shift(T6.LIVE))
            f = "%Y-%m-%d %H:%M"
            return [(t.entry_dt.strftime(f), t.entry_label, t.entry_px, t.exit_dt.strftime(f), t.exit_label, t.exit_px, 2, t.net_ntd)
                    for t in r.trades if t.exit_dt]
        from txfcore.instruments.spec import TXF
        from txfcore.profiles import mc_compat
        mod = self._mod()
        keep = dict(mod.DEFAULT_PARAMS)
        try:
            mod.DEFAULT_PARAMS.update(over)
            cls = next(v for k, v in vars(mod).items() if isinstance(v, type) and k.endswith("V110"))
            runner = mc_compat.single_runner(cls()) if n == "L2" else mc_compat.multi_runner(cls())
            res = runner.run(*self.args)
        finally:
            mod.DEFAULT_PARAMS.clear(); mod.DEFAULT_PARAMS.update(keep)
        return [(_ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, _ts(t.exit_date, t.exit_time), t.exit_label,
                 t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades if t.exit_date]


def mc_fixture(name: str) -> list[dict]:
    f = ROOT / "tests/fixtures" / (f"mc_{FIX[name]}_20261122_trades.csv" if name != "L6" else "mc_L6_v100_20261122_trades.csv")
    return list(csv.DictReader(f.open(encoding="utf-8")))


def stats(tr: list[tuple]) -> dict:
    net = sum(t[7] for t in tr); gp = sum(t[7] for t in tr if t[7] > 0); gl = -sum(t[7] for t in tr if t[7] < 0)
    eq = peak = mdd = 0.0
    for t in tr:
        eq += t[7]; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"trades": len(tr), "net": round(net), "pf": round(gp / gl, 3) if gl else None, "mdd_closed": round(mdd),
            "win": round(sum(1 for t in tr if t[7] > 0) / len(tr), 3) if tr else None}


def save(name: str, tr: list[tuple], tag: str = "base") -> Path:
    p = OUT / f"trades_{name}_{tag}.csv"
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["entry_dt", "entry_label", "entry_px", "exit_dt", "exit_label", "exit_px", "qty", "net_ntd"]); w.writerows(tr)
    return p
