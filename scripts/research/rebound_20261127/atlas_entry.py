from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "atlas_entry"
out.mkdir(exist_ok=True)
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True)
raw.columns = raw.columns.str.strip(" <>")
times = pd.DatetimeIndex(pd.to_datetime(raw.Date + " " + raw.Time, format="mixed"))
o, h, l, c = (raw[col].to_numpy(float) for col in ["Open", "High", "Low", "Close"])
bars = np.arange(len(raw))
gap = np.r_[np.diff(times.values) > np.timedelta64(1, "m"), True]
last = np.minimum.accumulate(np.where(gap, bars, len(raw))[::-1])[::-1]
events = pd.read_csv(docs / "entry_execution/events.csv").query("method == 'limit'").sort_values("i")
i, year = events.i.to_numpy(), events.year.to_numpy()
assert len(i) == 273535 and np.all(i[1:] > i[:-1])
np.testing.assert_array_equal(times[i].year, year)
end = np.minimum(i + 60, last[i])
stop = np.floor(l[i]) - 1
drop = np.lib.stride_tricks.sliding_window_view(h, 14)[i - 14].max(axis=1) - l[i]
annual = []


def schedule(filled, enter, exit_bar):
    booked = np.zeros(len(i), dtype=bool)
    blocked = -1
    for k in np.flatnonzero(filled)[np.argsort(enter[filled], kind="stable")]:
        if enter[k] > blocked:
            booked[k] = True
            blocked = exit_bar[k]
    return booked


reference = pd.read_csv(docs / "confirm_price/annual.csv").query("method == 'original_limit'")
retest_ref = pd.read_csv(docs / "stop_retest/annual.csv")
reclaim_ref = pd.read_csv(docs / "reclaim_walk/annual.csv").query("method == 'reclaim_walk'")
diagnostic = []


def fills_for(trigger, can_order, limit, protective, market=False):
    fill = np.zeros(len(i), dtype=bool)
    touch = np.zeros(len(i), dtype=bool)
    stopped = np.zeros(len(i), dtype=bool)
    tp1 = np.zeros(len(i), dtype=bool)
    tp2 = np.zeros(len(i), dtype=bool)
    net = np.zeros(len(i))
    final = i.copy()
    price = np.full(len(i), np.nan)
    for k in np.flatnonzero(can_order):
        en = trigger[k]+1
        if market:
            entry = o[en]+5 if o[en] >= protective[k] else None
        else:
            status, entry = limit_entry(o[en], l[en], limit[k], protective[k])
            touch[k] = status == "touch_only"
        if entry is None:
            continue
        fill[k] = True
        price[k] = entry
        open_fill = market or o[en] < limit[k]
        value, final[k] = exits(o, h, l, c, en, end[k], protective[k], drop[k], entry,
                                open_fill, deadline=i[k]+60)
        net[k] = 200*value
        hit_stop = l[en:end[k]+1] <= protective[k]
        for divisor, target_hit in ((4, tp1), (2, tp2)):
            target = np.ceil(entry+drop[k]/divisor)
            hits = h[en:end[k]+1] > target
            if not open_fill:
                hits[0] = False
            first = np.flatnonzero(hit_stop | hits)
            if len(first):
                target_hit[k] = not hit_stop[first[0]]
                if divisor == 4:
                    stopped[k] = hit_stop[first[0]]
    assert np.isfinite(net).all()
    return dict(fill=fill, touch=touch, stopped=stopped, tp1=tp1, tp2=tp2, net=net,
                final=final, enter=trigger+1, order=can_order, price=price)


minute = 3
ref = reference[reference.minute.eq(minute)].set_index("year")
previous = reclaim_ref[reclaim_ref.minute.eq(minute)].set_index("year")
earlier = retest_ref.query("minute == @minute and method == 'retest_walk'").set_index("year")
protect_ref = pd.read_csv(docs/"reclaim3/annual.csv").query("method == 'protect'").set_index("year")
protect_rules = pd.read_csv(docs/"reclaim3/training.csv").set_index("year")
cols = ["volume","close_pos","amplitude","support","reclaim_close_pos","reclaim_range",
        "reclaim_buffer","reclaim_speed","pullback_depth","planned_risk","reclaim_volume"]
source = pd.read_csv(docs/"true_false_v2/events.csv",usecols=["i",*cols[:4]]).set_index("i").loc[i]
confirm = i+minute
safe = np.minimum(confirm,len(raw)-1)
height = h[i]-l[i]
recovery = np.divide(c[safe]-l[i],height,out=np.full(len(i),np.nan),where=height>0)
confirmation_cut = ref.cut.reindex(year).to_numpy()
limit = stop+earlier.depth.reindex(year).to_numpy()
protective = limit-(c[i]-stop)
retest_wait = earlier.wait.reindex(year).to_numpy()
offset = previous.reclaim_offset.reindex(year).to_numpy()
reclaim_wait = previous.reclaim_wait.reindex(year).to_numpy()
volume = raw.TotalVolume.to_numpy()
params = {"original":(1.,0,0,0,0)}
for label,axis,values in [("confirm_recovery",0,(.75,.5)),("confirm_low",1,(1,4)),
    ("pullback_wait",2,(2,5)),("reclaim_wait",3,(2,5)),("reclaim_offset",4,(2,4))]:
    for val in values:
        settings = list(params["original"])
        settings[axis] = val
        params[f"{label}_{val:g}"] = settings


def replay(settings):
    cut_factor, under, extra_pullback, extra_reclaim, lower_offset = settings
    in_session = (confirm+1<=end)&np.isfinite(confirmation_cut)
    allowed = in_session & (recovery>=confirmation_cut*cut_factor)
    for step in range(1,minute+1):
        allowed &= l[np.minimum(i+step,len(raw)-1)]>=l[i]-under
    pullback = np.full(len(i),-1)
    for step in range(1,int(np.nanmax(retest_wait))+extra_pullback+1):
        observed = confirm+step
        hit = (pullback<0)&allowed&(step<=retest_wait+extra_pullback)&(observed+1<=end)
        hit &= l[np.minimum(observed,len(raw)-1)]<=limit
        pullback[hit] = observed[hit]
    reclaimed = np.full(len(i),-1)
    for step in range(1,int(np.nanmax(reclaim_wait))+extra_reclaim+1):
        observed = pullback+step
        hit = (pullback>=0)&(reclaimed<0)&(step<=reclaim_wait+extra_reclaim)&(observed+1<=end)
        hit &= c[np.minimum(observed,len(raw)-1)]>=stop+np.maximum(0,offset-lower_offset)
        reclaimed[hit] = observed[hit]
    before = np.flatnonzero(reclaimed>=0)
    r,p = reclaimed[before],pullback[before]
    spread = h[r]-l[r]
    vmed = np.median(np.lib.stride_tricks.sliding_window_view(volume,14)[r-14],axis=1)
    signals = source.iloc[before].assign(
        reclaim_close_pos=np.divide(c[r]-l[r],spread,out=np.full(len(r),np.nan),where=spread>0),
        reclaim_range=spread,reclaim_buffer=c[r]-stop[before],
        reclaim_speed=(c[r]-l[p])/(r-p),pullback_depth=stop[before]-l[p],
        planned_risk=c[i[before]]-stop[before],
        reclaim_volume=np.divide(volume[r],vmed,out=np.full(len(r),np.nan),where=vmed>0))
    blocked = np.zeros(len(i),dtype=bool)
    for y,row in protect_rules.dropna(subset=["rule"]).iterrows():
        reject = year[before]==y
        for term in row.rule.split(" AND "):
            field,op,threshold = term.split()
            val = signals[field].to_numpy()
            cut = float(threshold)
            # The saved display cut is rounded; tolerance restores inclusive boundary comparisons.
            tol = abs(cut)*1e-11+1e-11
            reject &= val<=cut+tol if op=="le" else val>=cut-tol
        blocked[before[reject]] = True
    path = fills_for(reclaimed,(reclaimed>=0)&~blocked,limit,protective)
    path.update(confirmed=allowed,pullback=pullback>=0,reclaimed=reclaimed>=0,filtered=blocked)
    return path


baseline = replay(params["original"])
original = schedule(baseline["fill"],baseline["enter"],baseline["final"])
active = baseline["confirmed"] & np.isfinite(retest_wait) & np.isfinite(limit)
expiry = confirm+np.nan_to_num(retest_wait,nan=0).astype(int)
usable = active & ~baseline["pullback"] & (expiry+1<=end)


def alternatives(decision,allowed):
    mark = c[np.minimum(decision,len(raw)-1)]
    prices = {"close":mark,"mid":np.floor((mark+limit)/2),"market":mark}
    return {method:fills_for(decision,allowed,price,protective,market=method=="market")
            for method,price in prices.items()}


immediate = alternatives(confirm,active)
append = alternatives(expiry,usable)
fields = ["fill","enter","final","net"]
paths = {"original":{**{k:baseline[k] for k in fields},"added":np.zeros(len(i),dtype=bool)}}
for method,path in append.items():
    new = path["fill"]
    assert not np.any(new & baseline["fill"])
    paths[method] = {**{k:np.where(new,path[k],baseline[k]) for k in fields},"added":new}


def take(path,mask):
    candidates = np.flatnonzero(path["fill"]&mask)
    order = candidates[np.lexsort((candidates,path["added"][candidates],path["enter"][candidates]))]
    booked = np.zeros(len(i),dtype=bool)
    blocked = -1
    for k in order:
        if path["enter"][k]>blocked:
            booked[k] = True
            blocked = path["final"][k]
    return booked


all_events = np.ones(len(i),dtype=bool)
np.testing.assert_array_equal(original,take(paths["original"],all_events))
ready = times[np.minimum(end+1,len(raw)-1)].year
chosen = {k:v.copy() for k,v in paths["original"].items()}
selection, training = {}, []
for y in ref.index:
    train = (year<y)&(ready<y)
    orig = take(paths["original"],train)
    score = 0.
    selection[y] = "original"
    for method,path in paths.items():
        if method=="original":
            continue
        booked = take(path,train)
        added = booked&path["added"]
        n = added.sum()
        added_net = path["net"][added].sum()
        gain = path["net"][booked].sum()-baseline["net"][orig].sum()
        lost = (orig&~booked&(baseline["net"]>0)).sum()
        eligible = n>=10 and added_net>0 and gain>0 and lost==0
        training.append(dict(year=y,method=method,added=n,added_net=added_net,gain=gain,
                             winners_displaced=lost,eligible=eligible))
        if eligible and gain>score:
            score,selection[y] = gain,method
    for k,value in chosen.items():
        value[year==y] = paths[selection[y]][k][year==y]
paths["walk"] = chosen
ledger = []
for method,path in paths.items():
    booked = take(path,all_events)
    for y in ref.index:
        g = year==y
        b = np.flatnonzero(g&booked)
        b = b[np.argsort(path["final"][b],kind="stable")]
        cash = path["net"][b]
        equity = np.r_[0.,cash.cumsum()]
        dd = (np.maximum.accumulate(equity)-equity).max()
        added = g&booked&path["added"]
        existing = g&booked&~path["added"]
        lost = g&original&~booked
        assert not np.any(existing&~original) or method!="original"
        if method=="original":
            r = protect_ref.loc[y]
            np.testing.assert_allclose([len(b),cash.sum(),dd],[r.fills,r.net,r.dd])
        annual.append(dict(year=y,method=method,selected=selection[y] if method=="walk" else method,
            candidates=g.sum(),fills=(g&path["fill"]).sum(),unfilled=(g&~path["fill"]).sum(),
            booked=len(b),added=added.sum(),added_wins=(added&(path["net"]>0)).sum(),
            added_net=path["net"][added].sum(),original_net=path["net"][existing].sum(),
            displaced=lost.sum(),displaced_winners=(lost&(baseline["net"]>0)).sum(),
            displaced_net=baseline["net"][lost].sum(),net=cash.sum(),dd=dd))
    for k in np.flatnonzero(booked):
        ledger.append(dict(method=method,year=year[k],i=i[k],entry_time=times[path["enter"][k]],
                           net=path["net"][k],added=path["added"][k]))
a = pd.DataFrame(annual)
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
ed = pd.DataFrame(ledger)
ed.to_csv(out/"booked.csv",index=False)
assert len(a)==135 and (a.fills+a.unfilled==a.candidates).all()
atlas = pd.read_csv(docs/"entry_gate/atlas_coverage.csv").query("year==2025 and rule=='original'")
records, intervals = [], []
signal_times = times[i]
for number,row in enumerate(atlas.itertuples(index=False),start=1):
    low,peak = pd.Timestamp(row.low),pd.Timestamp(row.peak)
    members = np.flatnonzero((signal_times>=low)&(signal_times<=peak)&baseline["confirmed"])
    assert len(members)==row.confirmed_signals
    for k in members:
        observed = np.arange(confirm[k]+1,min(expiry[k],end[k])+1)
        after = np.arange(expiry[k]+1,end[k]+1)
        min_gap = l[observed].min()-limit[k] if observed.size else np.nan
        later = np.flatnonzero(l[after]<=limit[k])
        reason = ("reached_on_time" if baseline["pullback"][k] else "window_truncated" if expiry[k]+1>end[k]
                  else "late_touch" if later.size else "never_touched")
        record = dict(range_id=number,i=i[k],signal=signal_times[k],confirm=times[confirm[k]],
            limit=limit[k],confirmation_close=c[confirm[k]],min_gap_pts=min_gap,reason=reason,
            later_touch_min=int(after[later[0]]-confirm[k]) if later.size else np.nan,
            reclaim=baseline["reclaimed"][k])
        for stage,modes in (("immediate",immediate),("fallback",append)):
            for name,path in modes.items():
                tag = f"{stage}_{name}"
                record[f"{tag}_fill"] = path["fill"][k]
                record[f"{tag}_net"] = path["net"][k]
                record[f"{tag}_within"] = bool(path["fill"][k] and low<=times[path["enter"][k]]<=peak)
        records.append(record)
    r = ed[ed.entry_time.between(low,peak)]
    g = pd.DataFrame([v for v in records if v["range_id"]==number])
    intervals.append(dict(range_id=number,low=low,peak=peak,drop_pct=row.drop_pct,
        rebound_pct=row.rebound_pct,confirmed=len(members),pullbacks=baseline["pullback"][members].sum(),
        reclaimed=baseline["reclaimed"][members].sum(),
        original_booked=r.method.eq("original").sum(),walk_booked=r.method.eq("walk").sum(),
        **{f"{stage}_{mode}_wins": (g[f"{stage}_{mode}_within"]&(g[f"{stage}_{mode}_net"]>0)).sum()
           if len(g) else 0 for stage in ("immediate","fallback") for mode in ("close","mid","market")}))
d = pd.DataFrame(records)
q = pd.DataFrame(intervals)
assert len(q)==16 and len(d)==80
d.to_csv(out/"80_signals.csv",index=False)
q.to_csv(out/"16_ranges.csv",index=False)
print(d.groupby("reason").min_gap_pts.agg(["size","median"]).to_string())
print(q[["range_id","confirmed","pullbacks","reclaimed",*[k for k in q if k.endswith("_wins")]]].to_string(index=False))
print("WITHIN RANGE")
for stage in ("immediate","fallback"):
    for method in ("close","mid","market"):
        name = f"{stage}_{method}"
        scope = d[f"{name}_within"]
        x = d.loc[scope,f"{name}_net"]
        print(name,len(x),(x>0).sum(),round(x.sum(),2))
summary = []
for period,frame in (("2003-2026",a.query("year>=2003")),("2003-2025",a.query("2003<=year<=2025"))):
    s = frame.groupby("method").agg(booked=("booked","sum"),added=("added","sum"),
        added_net=("added_net","sum"),displaced_winners=("displaced_winners","sum"),
        net=("net","sum"),dd=("dd","max"))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(a.query("year>=2025").round(2).to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,key,title in zip(axes.flat,["net","dd","added_net","displaced_winners"],
    ["Net after costs","Annual closed drawdown","Added trades net","Original winners displaced"]):
    for method,g in a.query("year>=2003").groupby("method"):
        ax.plot(g.year,g[key]/(1 if key=="displaced_winners" else 1000),label=method,
                linestyle="--" if method=="walk" else "-")
    ax.set_title(title)
    if key!="displaced_winners":
        ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,axes = plt.subplots(2,1,figsize=(12,7),sharex=True,layout="constrained")
axes[0].bar(q.range_id,q.confirmed,label="Confirmed")
axes[0].bar(q.range_id,q.pullbacks,label="Original pullback")
axes[0].legend()
axes[0].set_ylabel("Signals")
axes[1].plot(q.range_id,q.immediate_close_wins,"o-",label="Immediate close limit")
axes[1].plot(q.range_id,q.fallback_close_wins,"s-",label="Fallback close limit")
axes[1].set_ylabel("Profitable fills")
axes[1].set_xlabel("2025 atlas range")
axes[1].set_xticks(q.range_id)
axes[1].legend()
fig.savefig(out/"2025_ranges.png",dpi=150)



