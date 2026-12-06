from pathlib import Path
import runpy
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent
out = here.parents[2] / "docs/research/rebound_20261127"
sys.argv = [str(here / "hammer60_continuation.py"), "--supplement"]
base = runpy.run_path(sys.argv[0])
screen = runpy.run_path(str(here / "bullish_structure_screen.py"))
k = screen["k"].copy()
signals = screen["d"].copy()
t, ro, rh, rl, rc = (base[col] for col in ("time","ro","rh","rl","rc"))
assert t.equals(pd.DatetimeIndex(screen["raw"].stamp))
s, e = (t.get_indexer(k[col]) for col in ("start","end"))
assert (e-s==59).all()
wave_active = k.c.shift().lt(k.c.shift(5))
k["wave"] = (k.run.ne(k.run.shift()) | (wave_active & ~wave_active.shift(fill_value=False))).cumsum()
signals["wave"] = k.wave.reindex(signals.index)
signals["confirm_bar"] = signals.index
signals = signals.sort_values(["entry","pattern"])
missing = pd.read_csv(out/"hammer_mc_2025_missing.csv",parse_dates=["entry","signal_end"])
links = missing.merge(k[["end","wave"]],left_on="signal_end",right_on="end",how="left")
linked = links[["entry","wave"]].merge(signals[["entry","wave","pattern"]],on="wave",
                                       how="left",suffixes=("_hammer","_pattern"))
linked = linked[linked.entry_pattern.ge(linked.entry_hammer)].merge(
    links[["entry","wave"]].rename(columns={"entry":"entry_hammer"}),on=["entry_hammer","wave"],how="right")
linked["delay_minutes"] = (linked.entry_pattern-linked.entry_hammer).dt.total_seconds()/60
linked.to_csv(out/"bullish_structure_missing_links.csv",index=False)
ma = k.c.rolling(5).mean().to_numpy()
target = k.h.shift().rolling(5).max().to_numpy()
lo, close, run = (k[col].to_numpy() for col in ("l","c","run"))
last = np.searchsorted(run,run,side="right")-1
prices = np.column_stack((ro,rh,rl,rc))


def cash(entry, fill):
    return 200*(fill-entry-.35-(entry+fill)*.00002)


def trade(signal):
    j = signal + 1
    en = s[j]
    entry = ro[en]+5
    stop = np.floor(min(k.o.iloc[signal],close[signal]) -
                    (min(k.o.iloc[signal],close[signal])-lo[signal])/3)
    goal = target[signal]
    if ro[en] <= stop or goal <= entry:
        return None
    initial, moved, first, tail, pending = stop, False, True, True, ""
    fills = []
    for bar in range(j,last[j]+1):
        if pending == "half":
            fills.append((s[bar],ro[s[bar]]-5,True))
            first = False
        elif pending == "all":
            fills.extend([(s[bar],ro[s[bar]]-5,True)]*(int(first)+int(tail)))
            break
        for m in range(s[bar],e[bar]+1):
            if moved and rl[m] <= stop:
                fills.extend([(m,min(ro[m],stop)-5,False)]*(int(first)+int(tail)))
                break
            if not first and tail and rh[m] > goal:
                fills.append((m,goal,False))
                tail = False
                break
        if len(fills)==2:
            break
        pending = ""
        if close[bar] <= stop or (bar>j and close[bar]<=lo[bar-1]):
            pending = "all"
        elif first and close[bar] > ma[bar]:
            pending = "half"
        if bar==j+1 and pending!="all" and lo[bar]<=initial<close[bar]:
            stop, moved = lo[bar],True
    if len(fills)<2:
        after = last[j]+1
        final, fill = (s[after],ro[s[after]]-5) if after<len(s) else (e[-1],rc[e[-1]]-5)
        fills.extend([(final,fill,True)]*(2-len(fills)))
    final = max(x[0] for x in fills)
    ix = np.r_[np.arange(en,min(e[last[j]]+1,final+1)), final]
    ix = np.unique(ix)
    mark = np.zeros((len(ix),4))
    for end, fill, at_open in fills:
        net = cash(entry,fill)
        opened = (ix>end) | ((ix==end)&at_open)
        mark += np.where(opened[:,None],net,cash(entry,prices[ix]-5))
        mark[:,3] = mark[:,3] + ((ix==end)&~at_open)*(net-cash(entry,rc[ix]-5))
    return final, mark[-1,3], pd.DataFrame(mark,index=t[ix],columns=["open","high","low","close"])


patterns = tuple(screen["patterns"])
policies = (*patterns,"any")
cache, ledger = {}, []
for policy in policies:
    used = set()
    last_exit = -1
    pool = signals if policy=="any" else signals[signals.pattern.eq(policy)]
    for event in pool.itertuples():
        if event.wave in used or s[event.confirm_bar+1]<=last_exit:
            continue
        if event.confirm_bar not in cache:
            cache[event.confirm_bar] = trade(event.confirm_bar)
        result = cache[event.confirm_bar]
        if result is None:
            continue
        last_exit,net,_ = result
        used.add(event.wave)
        ledger.append(dict(policy=policy, pattern=event.pattern, wave=event.wave, entry=event.entry,
            year=event.year, exit=t[last_exit], net=net, key=event.confirm_bar))
d = pd.DataFrame(ledger)
d.to_csv(out/"bullish_structure_trade_candidates.csv",index=False)


def stream(frames):
    result, offset = [], 0.
    for frame in frames:
        result.append(frame+offset)
        offset += frame.close.iloc[-1]
    return pd.concat(result) if result else pd.DataFrame(columns=["open","high","low","close"], dtype=float)


def joint(left, right):
    idx = left.index.union(right.index).sort_values()
    p = []
    for frame in (left,right):
        view = frame.reindex(idx)
        p.append(view.fillna(pd.DataFrame({col:view.close.ffill().fillna(0) for col in view})))
    combined = p[0]+p[1]+2_000_000
    if combined.empty:
        return 0.,0.
    series = combined[["open","high","low","close"]].stack()
    peak = series.cummax().clip(lower=2_000_000)
    return ((peak-series).max(),(1-series/peak).max())


mc = pd.read_csv(out/"hammer_mc_minute_equity.csv",index_col="time",parse_dates=True)-2_000_000
recent_starts = pd.read_csv(out/"hammer60_supplement/selected_trades.csv",parse_dates=["entry_time"])
recent_starts = recent_starts[recent_starts.method.eq("walk")]
annual, training, picked = [], [], []
for year in range(2000,2027):
    choices = [(0.,"none")]
    for policy in policies:
        hist = d[d.policy.eq(policy) & d.year.lt(year) & d.exit.dt.year.lt(year)]
        n = len(hist)//2
        early,late = hist.net.iloc[:n].sum(),hist.net.iloc[n:].sum()
        ok = len(hist)>=20 and hist.year.nunique()>=3 and min(early,late)>0
        if ok:
            choices.append((-(early+late),policy))
        training.append((year,policy,len(hist),early,late,ok))
    selected = min(choices)[1]
    new = d[d.year.eq(year) & d.policy.eq(selected)]
    picked.append(new)
    overlay = stream([cache[key][2] for key in new.key])
    if year>=2025:
        original = mc[mc.index.year==year].copy()
        if year==2026:
            original += 29163.78
    else:
        frames = []
        for x in recent_starts[recent_starts.year.eq(year)].itertuples():
            ix,a,b,c,z = base["paths"][x.policy,x.entry]
            frames.append(pd.DataFrame(dict(open=a,high=c,low=z,close=b),index=t[ix]))
        original = stream(frames)
    orig_amount,orig_pct = joint(original,overlay.iloc[:0])
    dd,pct = joint(original,overlay)
    this_links = linked[linked.entry_hammer.dt.year.eq(year) & linked.entry_pattern.isin(new.entry)]
    annual.append(dict(year=year,selected=selected, added=len(new),increment=new.net.sum(),
                       original_dd=orig_amount,original_dd_pct=orig_pct,total_dd=dd,total_dd_pct=pct,
                       missed_waves_reached=this_links.entry_hammer.nunique(),
                       median_delay_minutes=this_links.delay_minutes.median()))
a = pd.DataFrame(annual)
a.to_csv(out/"bullish_structure_walk.csv",index=False)
pd.DataFrame(training,columns=["year","policy","n","early_net","late_net","eligible"]).to_csv(
    out/"bullish_structure_training.csv",index=False)
selected_trades = pd.concat(picked)
selected_trades.to_csv(out/"bullish_structure_selected.csv",index=False)
recent = selected_trades[selected_trades.year.ge(2025)]
addition = stream([cache[key][2] for key in recent.key])
dd,pct = joint(mc,addition)
net = mc.close.iloc[-1]+recent.net.sum()
print(a.tail().to_string(index=False))
print("linked", linked[linked.entry_pattern.notna()].to_string(index=False))
print("combined", net, (1+net/2e6)**(365/699)-1, dd,pct)
diagnostics = []
for policy, g in d.groupby("policy"):
    subset = g[g.year.ge(2025)]
    overlay = stream([cache[key][2] for key in subset.key])
    stress, ratio = joint(mc,overlay)
    added = subset.net.sum()
    diagnostics.append(dict(policy=policy, n_2025=sum(subset.year.eq(2025)),
        net_2025=subset.loc[subset.year.eq(2025),"net"].sum(), n_2026=sum(subset.year.eq(2026)),
        net_2026=subset.loc[subset.year.eq(2026),"net"].sum(), added_net=added,
        total_mdd=stress,total_mdd_pct=ratio,annual=(1+(mc.close.iloc[-1]+added)/2e6)**(365/699)-1))
checks = pd.DataFrame(diagnostics)
checks.to_csv(out/"bullish_structure_fixed_diagnostics.csv",index=False)
print(checks.round(4).to_string(index=False))
checks_link = linked.merge(d[["entry","policy","net"]],left_on="entry_pattern",right_on="entry",how="left")
checks_link.to_csv(out/"bullish_structure_missing_fills.csv",index=False)
fig, (top,bottom) = plt.subplots(2,1,figsize=(10,7),sharex=True,layout="constrained")
top.bar(a.year,a.increment/1000)
top.axhline(0,color="black",linewidth=.8)
top.set(ylabel="Incremental net (NTD thousands)")
bottom.plot(a.year,a.original_dd_pct*100,label="Hammer only")
bottom.plot(a.year,a.total_dd_pct*100,label="With additional reversal entries",linestyle="--")
bottom.set(ylabel="Intraminute stress drawdown (%)")
bottom.legend()
fig.savefig(out/"bullish_structure_walk.png",dpi=150)
