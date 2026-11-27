"""本週（11/23 起）L1-L6 上架版在 Python 移植引擎上的交易／持倉。
Usage: python -X utf8 scripts/research/week_check_20261125/week_trades.py <TXF1 1 分鐘.txt>
"""
import datetime as dt, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3])); sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests"))
from txfcore.quotes import fast
from txfcore.profiles import mc_compat
from txfcore.types.mctime import mc_date_to_date
P = sys.argv[1]; END = (1261125, 2359); WEEK = "2026-11-23"
ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")
out = {}
m = fast.load_minutes(P)
print("data last bar:", m.to_list()[-1] if hasattr(m, "to_list") else "")
def show(name, trades, pos=None):
    rec = [x for x in trades if x[0] >= WEEK or x[3] >= WEEK]
    print(f"== {name}: total {len(trades)} trades, last entry {trades[-1][0] if trades else '-'}; this week {len(rec)}")
    for r in rec: print("   ", r)
    if pos is not None: print("    open position at end:", pos)
from txfcore.strategies.l2_trendshort_v110 import L2TrendShortV110
from txfcore.strategies.l3_consollong_v110 import L3ConsolLongV110
from txfcore.strategies.l4_consolshort_v110 import L4ConsolShortV110
from txfcore.strategies.l5_breakoutlong_v110 import L5BreakoutLongV110
def std(res):
    return [(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts(t.exit_date, t.exit_time) if t.exit_date else "OPEN", t.exit_label, t.exit_price) for t in res.trades]
SKIP=True
for name, start, mk in ([] if SKIP else [
    ("L2", 1180910, lambda s: mc_compat.single_runner(L2TrendShortV110()).run(s.bars(60).to_list())),
    ("L3", 1170103, lambda s: mc_compat.multi_runner(L3ConsolLongV110()).run(s.bars(15).to_list(), s.bars(60).to_list(), s.daily("last").to_list())),
    ("L4", 1190102, lambda s: mc_compat.multi_runner(L4ConsolShortV110()).run(s.bars(15).to_list(), s.bars(60).to_list(), s.daily("last").to_list())),
    ("L5", 1170103, lambda s: mc_compat.multi_runner(L5BreakoutLongV110()).run(s.bars(15).to_list(), s.daily().to_list(), s.weekly().to_list())),
]):
    res = mk(m.between(start, END))
    show(name, std(res), getattr(res, "open_position", None) or getattr(res, "final_position", None))
from txfcore.quotes.history import MC12MinuteSource
from txfcore.quotes.bars import aggregate_bars
from txfcore.strategies import l1_trendlong_v110 as L1
import test_port_l1_v110 as T1
mins = [x for x in MC12MinuteSource(P).stream() if T1.LOAD_FROM <= x.mc_date]
acct = None and L1.run(list(aggregate_bars(mins, 45)), mins)
0 and show("L1", [(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts(t.exit_date, t.exit_time) if t.exit_date else "OPEN", t.exit_label, t.exit_price) for t in acct.trades], getattr(acct, "position", None))
from txfcore.strategies import s16_s_v1_26 as s16
import test_port_l6_v100 as T6
bars = s16.aggregate_5m(MC12MinuteSource(P, validate=False).stream(), dt.datetime(2019, 1, 1), dt.datetime(2026, 11, 26, 5, 0))
r6 = s16.run(bars, T6._params(), s16.holiday_tail(T6.LIVE), settle_shift=s16.settle_shift(T6.LIVE))
print(r6.trades[-1]); print(type(r6), dir(r6)[-12:]); show("L6", [(t.entry_dt.strftime("%Y-%m-%d %H:%M"), t.entry_label, getattr(t,'entry_px',None), t.exit_dt.strftime("%Y-%m-%d %H:%M") if t.exit_dt else "OPEN", t.exit_label, getattr(t,'exit_px',None)) for t in r6.trades], getattr(r6, "position", None))
