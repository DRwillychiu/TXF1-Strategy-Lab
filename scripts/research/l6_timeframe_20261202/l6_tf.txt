"""L6 MA 空改更長週期（標準：docs/research/l6_timeframe_20261202/L6_TF_criteria_20261202.md，先寫死）。
Usage: python -X utf8 scripts/research/l6_timeframe_20261202/l6_tf.py "<TXF1 1 分鐘.txt>"
做法：上架版組裝檔 txfcore/strategies/l6_macrossshort_v100 不改，只換 K 棒週期（fast.bars(N)）與 l6_session.BAR_MIN。
第 0 步先驗證：fast.bars(5) 轉成的 5 分 K 跑出的交易＝aggregate_5m 版（上架考題用的那份）逐筆相同。
"""
import datetime as dt
import hashlib
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.quotes import fast
from txfcore.quotes.bars5 import aggregate_5m
from txfcore.quotes.history import MC12MinuteSource
from txfcore.types.bar5 import Bar5
from txfcore.modules.gates import l6_session
from txfcore.strategies import l6_macrossshort_v100 as m

CRIT = ROOT / "docs/research/l6_timeframe_20261202/L6_TF_criteria_20261202.md"
assert hashlib.sha256(CRIT.read_bytes()).hexdigest().startswith("57672fa221ac2a39"), "標準檔被改過"
P = sys.argv[1]
START, Z = dt.datetime(2020, 1, 1), 2.50
EPOCH = dt.datetime(1970, 1, 1)
mins = fast.load_minutes(P).between(1190101)


def bars_n(n):
    b = mins.bars(n)
    return [Bar5(EPOCH + dt.timedelta(minutes=int(t)), o, h, l, c, v)
            for t, o, h, l, c, v in zip(b.ts.tolist(), b.o.tolist(), b.h.tolist(), b.l.tolist(), b.c.tolist(), b.v.tolist())]


def run(n, slope_scale=1.0):
    l6_session.BAR_MIN = n
    p = m.load_params(); p["MinSlope_Rate"] = p["MinSlope_Rate"] * slope_scale
    try:
        return [t for t in m.run(bars_n(n) if n != "ref" else REF, p).trades if t.exit_dt]
    finally:
        l6_session.BAR_MIN = 5


# 第 0 步：快速 K 棒路徑 ＝ 上架考題用的 aggregate_5m
REF = aggregate_5m(MC12MinuteSource(P, validate=False).stream(), dt.datetime(2019, 1, 1), dt.datetime(2026, 12, 31))
key = lambda t: (t.entry_dt, t.entry_label, t.exit_dt, t.exit_label, round(t.entry_px), round(t.exit_px))
ref_tr = run("ref") if False else [t for t in m.run(REF).trades if t.exit_dt]
f5 = run(5)
assert [key(t) for t in ref_tr] == [key(t) for t in f5], "fast.bars(5) 和 aggregate_5m 交易不同"
print(f"第 0 步：fast.bars(5) 與上架考題的 5 分 K 交易逐筆相同（{len(f5)} 筆）")


def stats(tr):
    tr = [t for t in tr if t.entry_dt >= START]
    x = [t.net_ntd for t in tr]
    eq = pk = mdd = 0.0
    yr = defaultdict(float); daily = defaultdict(float)
    for t in tr:
        eq += t.net_ntd; pk = max(pk, eq); mdd = max(mdd, pk - eq)
        yr[t.entry_dt.year] += t.net_ntd; daily[t.exit_dt.date()] += t.net_ntd
    n = len(x)
    tval = (st.mean(x) / (st.stdev(x) / math.sqrt(n))) if n > 2 and st.stdev(x) > 0 else 0.0
    early = sum(t.net_ntd for t in tr if t.entry_dt < dt.datetime(2025, 1, 1))
    late = sum(t.net_ntd for t in tr if t.entry_dt >= dt.datetime(2025, 1, 1))
    return dict(n=n, net=eq, mdd=mdd, t=tval, early=early, late=late, yr=yr, daily=daily,
                win=sum(1 for v in x if v > 0) / n if n else 0, avg=st.mean(x) if x else 0)
    # 0 筆時 t、勝率、每筆都記 0（判斷一律不通過）


def corr(a, b):
    ks = sorted(set(a) | set(b))
    if len(ks) < 3 or not a:
        return float("nan")
    try:
        return st.correlation([a.get(k, 0.0) for k in ks], [b.get(k, 0.0) for k in ks])
    except st.StatisticsError:            # 0 筆交易 → 常數序列
        return float("nan")


base = stats(f5)
years = range(2020, 2027)
print(f"資料到 {REF[-1].dt:%Y-%m-%d %H:%M}；統計 2020-01-01 起進場；金額＝大台 2 口（微台 2 口 ÷20）")
hdr = "版本            筆數  勝率   每筆     t     全期淨利    2020-24     2025起     最大回撤  淨利/回撤 正年數 " + " ".join(str(y) for y in years) + "  和5K相關"
print(hdr)


def line(name, s, judge=True):
    pos = sum(1 for y in years if s["yr"].get(y, 0) > 0)
    ratio = s["net"] / s["mdd"] if s["mdd"] > 0 else float("inf")
    ok = [s["t"] >= Z, s["early"] > 0 and s["late"] > 0, pos >= 4, ratio >= 2, s["n"] >= 30]
    c = corr(s["daily"], base["daily"])
    print(f"{name:14} {s['n']:5d} {s['win']*100:5.1f}% {s['avg']:8,.0f} {s['t']:5.2f} {s['net']:11,.0f} {s['early']:11,.0f} {s['late']:11,.0f} "
          f"{s['mdd']:10,.0f} {ratio:7.2f}   {pos}/7  " + " ".join(f"{s['yr'].get(y, 0):9,.0f}" for y in years) + f"  {c:5.2f}")
    if judge:
        print(f"{'':14} t≥{Z} {ok[0]}｜兩段皆正 {ok[1]}｜≥4 年正 {ok[2]}｜淨利/回撤≥2 {ok[3]}｜≥30 筆 {ok[4]} → {'通過' if all(ok) else '不通過'}")
    return all(ok)


line("5K 上架版(參考)", base, judge=False)
passed = []
for n in (10, 15, 30, 60):
    for lab, sc in (("A 原參數", 1.0), ("B 斜率×√(5/N)", math.sqrt(5 / n))):
        s = stats(run(n, sc))
        if line(f"{n}K {lab}", s):
            passed.append(f"{n}K {lab}")
print("\n通過：", passed or "無")
