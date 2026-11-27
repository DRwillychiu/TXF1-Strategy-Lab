"""L1/L3/L5 本週（11/23-11/25）每根 K 棒的進場條件實際值（不改 txfcore，只包裝 on_bar/on_tick 讀值）。
Usage: python -X utf8 scripts/research/week_check_20261125/entry_conditions.py "<TXF1 1 分鐘.txt>"
"""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R)); sys.path.insert(0, str(R / "tests"))
from txfcore.quotes import fast
from txfcore.profiles import mc_compat
from txfcore.indicators.core import average, avg_true_range
from txfcore.modules.entries import box_bottom_long as E3
from txfcore.modules.gates.session_windows import opening_block, night_only_block, l5_entry_allowed
from txfcore.modules.gates.basic import calendar_flags
from txfcore.modules.signals.breakout_legs import leg_plan
from txfcore.modules.stops.day_range import prev_day_range_pct
from txfcore.types.orders import MarketPosition
P = sys.argv[1]; WK = 1261123; END = (1261125, 2359)
f = lambda x: "-" if x is None else (f"{x:.1f}" if isinstance(x, float) else str(x))

# ---------- L3 ----------
from txfcore.strategies.l3_consollong_v110 import L3ConsolLongV110 as L3C
rows3 = []
_o3 = L3C.on_bar
def on3(self, view, state):
    st, d = _o3(self, view, state)
    p, ps, d1, d2, d3 = self.config.params, state.per_session, view.data1, view.data2, view.data3
    if view.mc_date >= WK and d2 is not None and len(d1) >= 100:
        t = view.mc_time; c = d1.close[0]
        atr = avg_true_range(d1, int(p["ATR_Length"])); rp = prev_day_range_pct(d3.high[1], d3.low[1], d3.close[1])
        ma60 = average(d2.close, int(p["MA_Len"])); dmf = average(d3.close, 20); dms = average(d3.close, 60)
        b = ps.box; hol, _, stl = calendar_flags(view.mc_date, t, p["Registry_Valid_Until"], True)
        ok = stp = sup = None
        if b.valid:
            ok, stp = E3.plan(b.btm, b.top, rp, p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["Target_Room_Pct"], p["Min_RR"])
            sup = b.btm + (b.top - b.btm) * p["Entry_Zone_Pct"]
        rows3.append(dict(dt=f"{view.mc_date}-{t:04d}", c=c, box=b.valid, btm=b.btm if b.valid else None,
            top=b.top if b.valid else None, width=(b.top - b.btm) if b.valid else None, need=p["Qual_ATR_Mult"] * atr,
            ma60=d2.close[0], ma60v=ma60, trend=d2.close[0] > ma60,
            dc=d3.close[0], dmf=dmf, dms=dms, daily=d3.close[0] > dmf or d3.close[0] > dms,
            time=not opening_block(t, p["Open_Block_End"]) and not night_only_block(t) and not hol and not stl,
            plan=ok, stp=stp, sup=sup, flat=view.position.market_position is MarketPosition.FLAT))
    return st, d
L3C.on_bar = on3

# ---------- L5 ----------
from txfcore.strategies.l5_breakoutlong_v110 import L5BreakoutLongV110 as L5C
rows5 = []
_o5 = L5C.on_bar
def on5(self, view, state):
    st, d = _o5(self, view, state)
    p, ps, d1, d2, d3 = self.config.params, state.per_session, view.data1, view.data2, view.data3
    if view.mc_date >= WK and d2 is not None and d3 is not None and len(d2) > 60 and len(d3) > 60:
        t = view.mc_time; c = d1.close[0]
        atr = avg_true_range(d1, int(p["ATR_Length"])); buf = atr * p["ATR_Stop_Mult"]
        hol, _, stl = calendar_flags(view.mc_date, t, p["Registry_Valid_Until"], True)
        dma = average(d2.close, int(p["Daily_MA_Len"])); wf = average(d3.close, 20); ws = average(d3.close, 60)
        b = ps.box
        r = dict(dt=f"{view.mc_date}-{t:04d}", c=c, box=b.valid, dc=d2.close[0], dma=dma, trend=d2.close[0] > dma,
                 wc=d3.close[0], wf=wf, ws=ws, weekly=d3.close[0] > wf and d3.close[0] > ws,
                 allow=l5_entry_allowed(view.mc_date, t, False, False) and not (hol or stl), buf=buf,
                 flat=view.position.market_position is MarketPosition.FLAT)
        if b.valid:
            lp = leg_plan(b.top, b.btm, buf, ps.sig_rng_pct, p, d2.high[1] - d2.low[1], d3.high[1] - d3.low[1])
            okb, okm = ps.lm.legs_ok(p["LM_Mode"], p["LM_Alpha"], lp.plan_bot, lp.plan_mid)
            r.update(btm=b.btm, top=b.top, mid=(b.top + b.btm) / 2, rr=lp.rr_bot, okb=okb, okm=okm)
        rows5.append(r)
    return st, d
L5C.on_bar = on5

m = fast.load_minutes(P)
s3 = m.between(1170103, END)
mc_compat.multi_runner(L3C()).run(s3.bars(15).to_list(), s3.bars(60).to_list(), s3.daily("last").to_list())
mc_compat.multi_runner(L5C()).run(s3.bars(15).to_list(), s3.daily().to_list(), s3.weekly().to_list())

# ---------- L1 ----------
from txfcore.quotes.history import MC12MinuteSource
from txfcore.quotes.bars import aggregate_bars
from txfcore.strategies import l1_trendlong_v110 as L1
import test_port_l1_v110 as T1
rows1 = []
_o1 = L1.L1Script.on_tick
def on1(self, i, k, close, is_close, acct):
    mp0 = acct.mp
    out = _o1(self, i, k, close, is_close, acct)
    b = self.b[i]
    if is_close and i >= self.start and b.mc_date >= WK:
        v, ind = self.v, self.ind[i]
        prev_bl = self.ind[i - 1]["maBase"] + self.ind[i - 1]["atr"] * self.p["Entry_Multiplier"]
        rows1.append(dict(dt=f"{b.mc_date}-{b.mc_time:04d}", c=close, bl=v.Breakout_Level, pc=self.b[i - 1].close,
            pbl=prev_bl, brk=v.Cond_Breakout, wc=ind["wc"], wf=ind["wf"], ws=ind["ws"], wk=v.v_Weekly_Filter,
            dtf=ind["dtf"], dts=ind["dts"], dtsa=ind["dtsa"], dt_ok=v.v_DT_OK, hol=v.v_Holiday_Block,
            skip=v.v_SkipLeft, rearm=v.v_ReEntry_Armed, mp=mp0, orders=[o.label for o in out[0]]))
    return out
L1.L1Script.on_tick = on1
mins = [x for x in MC12MinuteSource(P).stream() if T1.LOAD_FROM <= x.mc_date]
L1.run(list(aggregate_bars(mins, 45)), mins)


def dump(name, rows, cols):
    print(f"\n===== {name}: {len(rows)} bars =====")
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(f(r.get(k)) for k in cols))


dump("L1 45m", rows1, ["dt", "mp", "c", "bl", "pc", "pbl", "brk", "wc", "wf", "ws", "wk", "dtf", "dts", "dtsa", "dt_ok", "hol", "skip", "rearm", "orders"])
dump("L3 15m", rows3, ["dt", "flat", "c", "box", "btm", "top", "width", "need", "ma60", "ma60v", "trend", "dc", "dmf", "dms", "daily", "time", "plan", "stp", "sup"])
dump("L5 15m", rows5, ["dt", "flat", "c", "box", "btm", "mid", "top", "buf", "rr", "okb", "okm", "dc", "dma", "trend", "wc", "wf", "ws", "weekly", "allow"])

print("\n===== SUMMARY =====")
cnt = lambda rows, k: (sum(1 for r in rows if r.get(k)), len(rows))
print("L1 breakout", cnt(rows1, "brk"), "weekly", cnt(rows1, "wk"), "DT_OK", cnt(rows1, "dt_ok"), "rearm", cnt(rows1, "rearm"), "flat", sum(r["mp"] == 0 for r in rows1))
g = min(rows1, key=lambda r: r["bl"] - r["c"]); print("  L1 closest close-BL:", g["dt"], g["c"], round(g["bl"], 1), "gap", round(g["bl"] - g["c"], 1))
g = rows1[-1]; print("  L1 last: wc", g["wc"], "wMA20", round(g["wf"], 1), "wMA60", round(g["ws"], 1), "| dMA20", round(g["dtf"], 1), "dMA60", round(g["dts"], 1), "dMA60[4 ago]", round(g["dtsa"], 1))
q = [r for r in rows3 if r["box"] and r["width"] >= r["need"]]
print("L3 box", cnt(rows3, "box"), "qualified", len(q), "trend", cnt(rows3, "trend"), "daily", cnt(rows3, "daily"), "time", cnt(rows3, "time"), "plan", cnt(rows3, "plan"))
bx = [r for r in rows3 if r["box"]]
if bx:
    g = max(bx, key=lambda r: r["width"] - r["need"]); print("  L3 best width vs need:", g["dt"], round(g["width"], 1), round(g["need"], 1))
g = min(rows3, key=lambda r: r["ma60v"] - r["ma60"]); print("  L3 closest 60m close vs MA12:", g["dt"], g["ma60"], round(g["ma60v"], 1))
g = rows3[-1]; print("  L3 daily last:", g["dc"], "MA20", round(g["dmf"], 1), "MA60", round(g["dms"], 1))
print("L5 box", cnt(rows5, "box"), "trend", cnt(rows5, "trend"), "weekly", cnt(rows5, "weekly"), "allow", cnt(rows5, "allow"))
g = rows5[-1]; print("  L5 last: daily", g["dc"], "dMA60", round(g["dma"], 1), "| weekly", g["wc"], "wMA20", round(g["wf"], 1), "wMA60", round(g["ws"], 1))
for r in [x for x in rows5 if x["box"]][:1] + [x for x in rows5 if x["box"]][-1:]:
    print("  L5 box:", r["dt"], r["c"], "btm", r["btm"], "mid", r["mid"], "top", r["top"], "buf", round(r["buf"], 1), "rr", round(r["rr"], 2), r["okb"], r["okm"])
