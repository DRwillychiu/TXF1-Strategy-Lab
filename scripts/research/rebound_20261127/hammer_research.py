from dataclasses import dataclass, replace
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
out = root / "docs/research/rebound_20261127/hammer"
out.mkdir(exist_ok=True)
raw = pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt",skipinitialspace=True)
raw.columns = raw.columns.str.strip(" <>")
time = pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
continuous = np.cumsum(np.r_[True,np.diff(time.values)!=np.timedelta64(1,"m")])
seq = np.arange(len(raw))
session_start = np.maximum.accumulate(np.where(np.r_[True,np.diff(continuous)!=0],seq,0))
raw["seq"] = seq
raw["run"] = continuous
raw["age"] = seq-session_start
periods = (1,3,5,15,30,45,60)


@dataclass(frozen=True)
class Spec:
    color: str = "both"
    wick_ratio: float = 2.
    volume_ratio: float = 1.5
    trend: str = "non_up"
    first_stop: str = "close"
    move: str = "low"
    ma: int = 5
    cap: int = 0


base = Spec()
specs = {"base":base}
for field,values in {
    "color":("up","down"), "wick_ratio":(3.,4.,5.), "volume_ratio":(2.,),
    "trend":("up","any"), "first_stop":("intrabar",), "move":("none","third","two_thirds"),
    "ma":(3,8), "cap":(10,25,50,100)
}.items():
    specs.update({f"{field}_{val}":replace(base,**{field:val}) for val in values})


def session_bars(minutes):
    if minutes==1:
        f = raw[["Open","High","Low","Close","TotalVolume","run","seq"]].copy()
        f["start"],f["end"] = seq,seq
        return f
    group = raw["run"]*(len(raw)+1)+raw["age"]//minutes
    f = raw.groupby(group,sort=False).agg(Open=("Open","first"),High=("High","max"),
        Low=("Low","min"),Close=("Close","last"),TotalVolume=("TotalVolume","sum"),
        run=("run","first"),start=("seq","first"),end=("seq","last"),count=("seq","size"))
    result = f[f["count"].eq(minutes)].reset_index(drop=True)
    assert (result.end-result.start+1==minutes).all()
    return result


def money(entry,price):
    return 200*(price-entry-.35-(entry+price)*.00002)


def stop_from_wick(top,low,part=1/3):
    return int(np.floor(top-part*(top-low)))


assert stop_from_wick(120,90)==110
assert stop_from_wick(120,90,2/3)==100


def drawdown(equity):
    series = np.r_[0,equity]
    return float((np.maximum.accumulate(series)-series).max())


def measure(g):
    pnl = g.net.to_numpy()
    gains, losses = np.maximum(pnl,0).sum(),-np.minimum(pnl,0).sum()
    closed = np.r_[0,pnl.cumsum()]
    peak, stress = 0.,0.
    for j,row in enumerate(g.itertuples(index=False)):
        stress = max(stress,row.stress_local,peak-closed[j]-row.stress_low)
        peak = max(peak,closed[j]+row.stress_high,closed[j+1])
    return dict(trades=len(pnl),net=pnl.sum(),wins=(pnl>0).sum(),
        win_rate=(pnl>0).mean() if len(pnl) else np.nan,
        pf=gains/losses if losses else (np.inf if gains else np.nan),
        closed_dd=drawdown(closed[1:]),stress_dd=stress,gross_wins=gains,gross_losses=losses,
        next_doji=g.next_doji.sum(),next_doji_net=g.loc[g.next_doji,"net"].sum(),
        margin_required=stress,margin_status="unverified")


def simulate(frame,minutes):
    o,h,l,c,v = (frame[key].to_numpy(float) for key in ["Open","High","Low","Close","TotalVolume"])
    run, start, finish = (frame[key].to_numpy(int) for key in ["run","start","end"])
    n = len(c)
    idx = np.arange(n)
    next_ok = np.r_[run[1:]==run[:-1],False]
    stop_at = np.minimum.accumulate(np.where(~next_ok,idx,n)[::-1])[::-1]
    body = np.abs(c-o)
    bottom = np.minimum(o,c)
    wick = bottom-l
    volume_base = pd.Series(v).shift().rolling(14).median().to_numpy()
    prior_close = pd.Series(c).shift()
    average = prior_close.rolling(20).mean()
    rising = average.gt(average.shift(5)).to_numpy()
    origin = pd.Series(h).shift().rolling(5).max().to_numpy()
    down = prior_close.lt(prior_close.shift(4)).to_numpy()
    wave = np.cumsum(down & ~np.r_[False,down[:-1]])
    has_trend_history = average.shift(5).notna().to_numpy()
    volume_ok = (volume_base>0)
    hard_gate = (body>0)&down&volume_ok&next_ok&has_trend_history
    averages = {n:pd.Series(c).rolling(n).mean().to_numpy() for n in (3,5,8)}
    rows = []
    for name,spec in specs.items():
        eligible = hard_gate & (wick>=spec.wick_ratio*body) & (v>=spec.volume_ratio*volume_base)
        if spec.trend!="any":
            eligible &= rising if spec.trend=="up" else ~rising
        if spec.color!="both":
            eligible &= c>o if spec.color=="up" else c<o
        if spec.cap:
            eligible &= wick<=spec.cap
        ma = averages[spec.ma]
        booked_until, visited_wave = -1,-1
        for signal in np.flatnonzero(eligible):
            enter = signal+1
            if enter<=booked_until or wave[signal]==visited_wave:
                continue
            initial = stop_from_wick(bottom[signal],l[signal])
            if o[enter]<=initial:
                continue
            entry = o[enter]+5
            target = origin[signal]
            if target<=entry:
                continue
            visited_wave = wave[signal]
            stop = initial
            moved = False
            active = [True,True]
            pending = ""
            exits = []
            realized,mark_peak,mark_low,stress = 0.,0.,0.,0.
            for bar in range(enter,stop_at[enter]+1):
                first = bar==enter
                second = bar==enter+1
                if not first and pending:
                    slots = (0,1) if pending=="stop" else (0,)
                    for slot in slots:
                        if active[slot]:
                            active[slot] = False
                            realized += money(entry,o[bar]-5)
                            exits.append((bar,o[bar]-5))
                if not any(active):
                    break
                live_stop = (first and spec.first_stop=="intrabar") or (bar>=enter+2 and moved)
                if live_stop and l[bar]<=stop:
                    price = min(o[bar],stop)-5
                    # Stop-first convention within an OHLC bar.
                    marked = realized+sum(active)*money(entry,price)
                    mark_low = min(mark_low,marked)
                    stress = max(stress,mark_peak-marked)
                    for slot in (0,1):
                        if active[slot]:
                            active[slot] = False
                            realized += money(entry,price)
                            exits.append((bar,price))
                    break
                count = sum(active)
                hi_mark = realized+count*money(entry,h[bar]-5)
                lo_mark = realized+count*money(entry,l[bar]-5)
                mark_peak = max(mark_peak,hi_mark)
                mark_low = min(mark_low,lo_mark)
                stress = max(stress,mark_peak-lo_mark)
                if not active[0] and active[1] and h[bar]>target:
                    active[1] = False
                    realized += money(entry,target)
                    exits.append((bar,target))
                if not any(active):
                    break
                pending = ""
                if c[bar]<=stop or (not first and c[bar]<=l[bar-1]):
                    pending = "stop"
                elif active[0] and c[bar]>ma[bar]:
                    pending = "first_target"
                if second and pending!="stop" and l[bar]<=initial<c[bar] and spec.move!="none":
                    ratio = {"low":1.,"third":1/3,"two_thirds":2/3}[spec.move]
                    stop = stop_from_wick(bottom[bar],l[bar],ratio)
                    moved = True
            if any(active):
                final = min(stop_at[enter]+1,n-1)
                price = (o[final] if final>stop_at[enter] else c[final])-5
                for slot in (0,1):
                    if active[slot]:
                        realized += money(entry,price)
                        exits.append((final,price))
            booked_until = max(j for j,_ in exits)
            assert len(exits)==2 and booked_until>=enter
            mark_low = min(mark_low,realized)
            stress = max(stress,mark_peak-realized)
            rows.append((minutes,name,start[enter],finish[booked_until],realized,mark_low,mark_peak,stress,
                         bool(body[enter]<=.1*(h[enter]-l[enter])),
                         wick[signal],entry-initial))
    return rows


rows = []
for minutes in periods:
    frame = session_bars(minutes)
    segment = simulate(frame,minutes)
    print("period",minutes,"bars",len(frame),"trade rows",len(segment),flush=True)
    rows.extend(segment)
trades = pd.DataFrame(rows,columns=["minutes","variant","entry","exit","net","stress_low",
                                    "stress_high","stress_local","next_doji","wick_pts","risk_pts"])
trades["year"] = time[trades.entry].year
trades["exit_year"] = time[trades.exit].year
annual, summaries = [],[]
grouped = dict(tuple(trades.groupby(["minutes","variant"])))
for p in periods:
    for variant in specs:
        g = grouped.get((p,variant),trades.iloc[:0]).sort_values("entry")
        for y in range(2000,2027):
            annual.append(dict(minutes=p,variant=variant,year=y,**measure(g[g.year.eq(y)])))
        for label,x in (("all",g),("ex2026",g[g.year<2026]),("2025",g[g.year.eq(2025)]),
                        ("2026",g[g.year.eq(2026)])):
            summaries.append(dict(minutes=p,variant=variant,period=label,**measure(x)))
a = pd.DataFrame(annual)
s = pd.DataFrame(summaries)
a.to_csv(out/"annual.csv",index=False)
s.to_csv(out/"summary.csv",index=False)
trades.to_csv(out/"trades.csv",index=False)
walk = []
occupied = -1
for y in range(2000,2027):
    candidate, best = None,0.
    for key,g in grouped.items():
        hist = g[(g.year<y)&(g.exit_year<y)].sort_values("entry")
        if len(hist)<30:
            continue
        stat = measure(hist)
        if stat["win_rate"]>=.5 and stat["pf"]>=1.5 and stat["net"]>best:
            candidate,best = key,stat["net"]
    test = trades.iloc[:0]
    if candidate:
        test = grouped[candidate].query("year==@y").sort_values("entry")
        bucket = []
        for row in test.itertuples():
            if row.entry>occupied:
                bucket.append(row.Index)
                occupied = row.exit
        test = test.loc[bucket]
    p,variant = candidate if candidate else (np.nan,"none")
    walk.append(dict(year=y,minutes=p,variant=variant,**measure(test)))
w = pd.DataFrame(walk)
w.to_csv(out/"walk.csv",index=False)
all_s = s.query("period=='all'").copy()
eligible = all_s.query("win_rate>=.5 and pf>=1.5")
print("CONFIGS",len(all_s),"PASS WIN RATE AND PF",len(eligible))
print(all_s.sort_values("net",ascending=False).head(8).round(3).to_string(index=False))
print("WALK",w.query("variant!='none' or year>=2025").round(3).to_string(index=False))
fig,axes = plt.subplots(1,3,figsize=(13,4),layout="constrained")
for ax,(key,title) in zip(axes,[("net","Net after costs"),("win_rate","Win rate"),("pf","Profit factor")]):
    part = all_s[all_s.variant.eq("base")]
    ax.bar(part.minutes.astype(str),part[key])
    ax.set_title(title)
    ax.set_xlabel("Bar length in minutes")
fig.savefig(out/"periods.png",dpi=150)
