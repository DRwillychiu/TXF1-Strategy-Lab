"""L6 長週期「放大尺度」與「同時間尺度」兩組對應參數的 Python 預期值（MC 對帳用，不是判決）。
Usage: python -X utf8 scripts/research/l6_timeframe_20261202/l6_tf_scaled_preview.py "<TXF1 1 分鐘.txt>"
放大尺度：根數參數不變（在 MC 直接換週期），% 類出場 × √(N/5)，斜率門檻 × √(5/N)。
同時間尺度：根數參數 × 5/N（含快慢線），% 類不變，斜率門檻 × √(5/N)。
"""
import datetime as dt, math, statistics as st, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT))
from txfcore.quotes import fast
from txfcore.types.bar5 import Bar5
from txfcore.modules.gates import l6_session
from txfcore.strategies import l6_macrossshort_v100 as m

BAR = ["ZLEMA_Fast", "ZLEMA_Slow", "QuickStop_MaxBars", "MaxHoldingBars", "Struct_Lookback", "ATR_Len", "Gap_Scope_Bars", "Gap_KB_Scope_Bars"]
PCT = ["SL_Pct", "QS_MaxLoss_Pct", "BE_Trigger_Pct", "Struct_Trigger_Pct", "MaxHold_Pct"]
EPOCH, START = dt.datetime(1970, 1, 1), dt.datetime(2020, 1, 1)
mins = fast.load_minutes(sys.argv[1]).between(1190101)


def params(n, fam):
    p = m.load_params()
    p["MinSlope_Rate"] = round(p["MinSlope_Rate"] * math.sqrt(5 / n), 4)
    if fam == "放大":
        for k in PCT: p[k] = round(p[k] * math.sqrt(n / 5), 2)
    else:
        for k in BAR: p[k] = float(max(2 if k == "ATR_Len" else 1, round(p[k] * 5 / n)))
    return p


for n in (10, 15, 30, 60):
    b = mins.bars(n)
    bars = [Bar5(EPOCH + dt.timedelta(minutes=int(t)), o, h, l, c, v) for t, o, h, l, c, v in zip(b.ts.tolist(), b.o.tolist(), b.h.tolist(), b.l.tolist(), b.c.tolist(), b.v.tolist())]
    l6_session.BAR_MIN = n
    for fam in ("放大", "同時間"):
        tr = [t for t in m.run(bars, params(n, fam)).trades if t.exit_dt and t.entry_dt >= START]
        x = [t.net_ntd for t in tr]
        eq = pk = mdd = 0.0
        for v in x: eq += v; pk = max(pk, eq); mdd = max(mdd, pk - eq)
        e = sum(t.net_ntd for t in tr if t.entry_dt.year < 2025); l = eq - e
        tv = st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 and st.stdev(x) > 0 else 0
        print(f"{n}K {fam:3} 筆數 {len(x):4d}｜淨利 {eq:11,.0f}｜2020–24 {e:11,.0f}｜2025起 {l:11,.0f}｜回撤 {mdd:10,.0f}｜t {tv:5.2f}")
