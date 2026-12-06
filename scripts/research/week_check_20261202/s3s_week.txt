"""S3_S v0.1.0 進場條件逐根重算（60 分 K 收盤），2026-11-23..12-02（資料到 12/2 11:17）。未經 MC 逐筆驗證。
Usage: python -X utf8 scripts/research/week_check_20261202/s3s_week.py "<TXF1 1 分鐘.txt>"
簡化：假設 MarketPosition=0（列出全部訊號供人工判斷持倉）；不含 1M 出場造成的 Hunt 斷路器（Hunt_Max_Stops）。
"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from txfcore.quotes import fast

BBLen, BBStd, BWLookback, BWPctile = 45, 2.0, 120, 55
ATR_Len, Thrust = 14, 0.15
FastMA, SlowMA = 60, 160
Registry = 1270101
HOL = {1261024, 1261225, 1270101}

m = fast.load_minutes(sys.argv[1]).between(1250101)
h = m.bars(60); d3 = m.bars(240)
md, mt = h.mc_date, h.mc_time
c, hi, lo = h.c, h.h, h.l
prev_c = np.r_[np.nan, c[:-1]]
tr = np.maximum(hi, prev_c) - np.minimum(lo, prev_c); tr[0] = hi[0] - lo[0]

def dow(mc):  # mc date -> weekday Mon=1..Sun=7 (EL: Sun=0)
    import datetime as dt
    x = dt.date(1900 + mc // 10000, mc // 100 % 100, mc % 100)
    return x.isoweekday() % 7, x.day

bw_hist = []; hunt = False; hunt_low = 0.0
rows = []
for i in range(len(c)):
    if i < BBLen: continue
    w = c[i - BBLen + 1:i + 1]; mid = w.mean(); sd = w.std()  # population SD
    up, dn = mid + BBStd * sd, mid - BBStd * sd
    bw = (up - dn) / mid * 100
    cnt = sum(1 for x in bw_hist if x < bw); fill = len(bw_hist)
    rank = cnt / fill * 100 if fill else 100
    sq = rank <= BWPctile
    if cnt == 0 and fill >= 5: sq = False
    if sq:
        hunt = True; hunt_low = dn
    elif hunt and c[i] > mid:
        hunt = False; hunt_low = 0.0
    bw_hist.append(bw); bw_hist = bw_hist[-BWLookback:]
    atr = tr[i - ATR_Len + 1:i + 1].mean()
    # Data3 (240M): last completed bar at this time, then [1]
    k = np.searchsorted(d3.ts, h.ts[i], side="right") - 1
    if k - 1 >= SlowMA:
        fma = d3.c[k - FastMA:k].mean(); sma = d3.c[k - SlowMA:k].mean(); ratio = fma / sma
    else:
        ratio = 1.0
    regime_ok = not (0.98 <= ratio <= 1.02) and not (1.02 < ratio < 1.05)
    t = mt[i]; dd = md[i]
    hol = (t < 500 and dd in HOL) or dd > Registry
    wd, dom = dow(dd); settle = wd == 3 and 15 <= dom <= 21
    thr = hunt_low - Thrust * atr
    conds = dict(hunt=hunt, below_lower=c[i] < dn, thrust=hunt and c[i] < thr,
                 no_holiday=not hol, no_settle=not settle, regime=regime_ok)
    sig = all(conds.values())
    rows.append((dd, t, c[i], mid, dn, rank, sq, hunt, hunt_low, thr, atr, ratio, conds, sig))
    if hunt:  # Section 10.5 after entry check
        hunt_low = min(hunt_low, lo[i])

sigs = [r for r in rows if r[-1]]
print("signals since 2025-11:", [(r[0], r[1], r[2]) for r in sigs if r[0] >= 1251101])
print("date     time close   mid     lower   BWRank sq hunt huntLow  thrustLv  ATR   regime  blocked")
for r in rows:
    if r[0] >= 1261123:
        bad = [k for k, v in r[12].items() if not v]
        print(f"{r[0]} {r[1]:04d} {r[2]:6.0f} {r[3]:7.1f} {r[4]:7.1f} {r[5]:5.1f} {int(r[6])}  {int(r[7])}  {r[8]:7.1f} {r[9]:8.1f} {r[10]:5.1f} {r[11]:.4f} {'SIGNAL' if r[13] else ','.join(bad)}")

# ---- 簡化持倉模擬（從 2026-11-01 起）：SL(3.25ATR, 1.5% 上限)、TP 2ATR 限價、SP 追蹤、Mid、TimeStop。
# ---- 未含 1M 多因子出場（S-0）、ConfirmSL/夜盤放寬（預設關）。
mm = m.between(1261101)
M = list(zip(mm.ts.tolist(), mm.o.tolist(), mm.h.tolist(), mm.l.tolist(), mm.c.tolist()))
R = {int(h.ts[i0]): r for i0, r in zip(range(BBLen, len(c)), rows)}
hts = h.ts.tolist(); ts2i = {t: j for j, t in enumerate(hts)}
import datetime as _dt
fmt = lambda t: (_dt.datetime(1970, 1, 1) + _dt.timedelta(minutes=int(t))).strftime("%m-%d %H:%M")
pos = None; pending = False; last_atr = None; last_mid = None
for (t, o, hh, ll, cc) in M:
    if pending and pos is None:
        pos = dict(ep=o, et=t, ebar=None, peak=0, armed=False, atr=last_atr, bars=0, sl=None); pending = False
        pos["sl"] = min(o + last_atr * 3.25, o * 1.015); print("ENTRY", fmt(t), o, "SL", round(pos["sl"]), "TP", round(o - 2 * last_atr))
    if pos:
        ep = pos["ep"]
        if hh >= pos["sl"] and not pos["armed"]:
            print("EXIT SL", fmt(t), round(max(o, pos["sl"]))); pos = None
        elif ll <= ep - 2 * last_atr:
            print("EXIT TP", fmt(t), round(min(o, ep - 2 * last_atr))); pos = None
        else:
            pos["peak"] = max(pos["peak"], ep - ll)
            if pos["peak"] >= 2 * last_atr: pos["armed"] = True
            if pos["armed"]:
                p = pos["peak"]; ret = 90 if p >= 300 else 85 if p >= 200 else 80 if p >= 100 else 70
                floor = ep - p * ret / 100
                if cc >= floor: print("EXIT SP", fmt(t), cc); pos = None
    r = R.get(t)
    if r is not None:
        last_atr, last_mid = r[10], r[3]
        if pos:
            pos["bars"] += 1
            if pos["bars"] >= 2 and r[2] > last_mid: print("EXIT Mid(next bar mkt)", fmt(t), r[2]); pos = None
            elif pos["bars"] >= 35: print("EXIT Time", fmt(t)); pos = None
        elif r[-1]:
            pending = True
print("open position at data end:", pos)
