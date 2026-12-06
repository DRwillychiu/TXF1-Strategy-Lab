from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "prebreak_price"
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
active = baseline["confirmed"] & np.isfinite(limit)
head = np.zeros(len(i),dtype=bool)
ordered = np.flatnonzero(active)
head[ordered[np.r_[True,np.diff(times[confirm[ordered]].values)>=np.timedelta64(60,"m")]]] = True
scale = np.lib.stride_tricks.sliding_window_view(h-l,14)[i-14].mean(axis=1)
specs = {"signal_d1_1": ("signal", 1., 0.)}
decisions = {name:np.full(len(i),-1) for name in specs}
pulled = np.full(len(i),-1)
broken_out = np.zeros(len(i),bool)
trough = np.full(len(i),np.inf)
for step in range(1,11):
    j = np.minimum(confirm+step,len(raw)-1)
    observed = head & (confirm+step<=end)
    broken_out |= observed & (c[j]>h[safe])
    trough[observed] = np.minimum(trough[observed],l[j[observed]])
    down = observed & (pulled<0) & (c[j]<c[j-1])
    pulled[down] = j[down]
    speed = c[j]-c[j-1]
    previous_speed = c[j-1]-c[j-2]
    accel = speed-previous_speed
    previous_accel = previous_speed-(c[j-2]-c[j-3])
    valid = (observed & (j+1<=end) & (pulled>=0) & (j>pulled) & ~broken_out &
             (previous_speed<=0) & (speed>0) & (accel>0) & (accel>previous_accel))
    for name,(anchor,d1,d2) in specs.items():
        line = l[i] if anchor=="signal" else l[safe]
        choose = valid&(trough>line)&(decisions[name]<0)&(speed>=d1*scale)&(accel>=d2*scale)
        decisions[name][choose] = j[choose]

signal = decisions["signal_d1_1"]
first_low = l[np.maximum(pulled,0)]
strength_close = c[np.maximum(signal,0)]
valid = signal>=0
none = np.zeros(len(i),bool)
empty = dict(fill=none,order=none,enter=i.copy(),final=i.copy(),net=np.zeros(len(i)))
paths = {"original":empty}
fees = {}
for fraction in (.25,.5,.75,1.):
    name = "strength_close" if fraction==1 else f"pullback_{int(100*fraction)}"
    quote = np.maximum(first_low+1,np.floor(first_low+fraction*(strength_close-first_low)))
    eligible = valid & (strength_close>first_low)
    if fraction==1:
        quote,eligible = strength_close,valid
    path = fills_for(signal,eligible,quote,protective)
    assert np.all(path["enter"][path["fill"]]==signal[path["fill"]]+1)
    paths[name] = {key:path[key] for key in empty}
    fees[name] = path


def book(path,mask):
    old = np.flatnonzero(baseline["fill"]&mask)
    new = np.flatnonzero(path["fill"]&mask)
    key = np.r_[old,new]
    new_order = np.r_[np.zeros(len(old),bool),np.ones(len(new),bool)]
    enter = np.r_[baseline["enter"][old],path["enter"][new]]
    final = np.r_[baseline["final"][old],path["final"][new]]
    a,b = np.zeros(len(i),bool),np.zeros(len(i),bool)
    last_exit = -1
    for k in np.lexsort((key,new_order,enter)):
        j = key[k]
        if enter[k]>last_exit and not (a[j] or b[j]):
            (b if new_order[k] else a)[j] = True
            last_exit = final[k]
    return a,b


all_events = np.ones(len(i),bool)
orig,_ = book(empty,all_events)
ready = times[np.minimum(end+1,len(raw)-1)].year
choice,training = {},[]
walk = {key:value.copy() for key,value in empty.items()}
for y in ref.index:
    hist = (year<y)&(ready<y)
    old,_ = book(empty,hist)
    old_net = baseline["net"][old].sum()
    winners = old&(baseline["net"]>0)
    best = 0.
    choice[y] = "original"
    for name,path in paths.items():
        if name=="original":
            continue
        kept,new = book(path,hist)
        count,delta = new.sum(),path["net"][new].sum()
        gain = delta+baseline["net"][kept].sum()-old_net
        displaced = (winners&~kept).sum()
        eligible = count>=10 and delta>0 and gain>0 and displaced==0
        training.append(dict(year=y,rule=name,added=count,added_net=delta,gain=gain,
                             displaced_winners=displaced,eligible=eligible))
        if eligible and gain>best:
            best,choice[y] = gain,name
    for key,value in walk.items():
        value[year==y] = paths[choice[y]][key][year==y]
paths["walk"] = walk

fills = []
for name,path in paths.items():
    old,new = book(path,all_events)
    for y in ref.index:
        mask = year==y
        b,n = old&mask,new&mask
        cash = np.r_[baseline["net"][b],path["net"][n]]
        exit_bar = np.r_[baseline["final"][b],path["final"][n]]
        eq = np.r_[0.,cash[np.argsort(exit_bar,kind="stable")].cumsum()]
        dd = (np.maximum.accumulate(eq)-eq).max()
        lost = mask&orig&~old&(baseline["net"]>0)
        if name=="original":
            r = protect_ref.loc[y]
            np.testing.assert_allclose([len(cash),cash.sum(),dd],[r.fills,r.net,r.dd])
        annual.append(dict(year=y,method=name,rule=choice[y] if name=="walk" else name,
            candidates=mask.sum(),orders=(mask&path["order"]).sum(),
            fills=(mask&path["fill"]).sum(),booked=len(cash),no_booked=mask.sum()-len(cash),
            added=n.sum(),added_wins=(n&(path["net"]>0)).sum(),added_net=path["net"][n].sum(),
            original_net=baseline["net"][b].sum(),lost_winners=lost.sum(),
            lost_winner_net=baseline["net"][lost].sum(),net=cash.sum(),dd=dd))
    for k in np.flatnonzero(new):
        fills.append((name,year[k],i[k],times[path["enter"][k]],path["net"][k]))
a = pd.DataFrame(annual)
assert len(a)==162
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
pd.DataFrame(fills,columns=["method","year","i","entry_time","net"]).to_csv(out/"added_trades.csv",index=False)

prior = pd.read_csv(docs/"prebreak/added_trades.csv").query("method == 'early_walk' and year==2009")
original_close = fees["strength_close"]
_,close_booked = book(paths["strength_close"],year==2009)
np.testing.assert_array_equal(i[close_booked],np.sort(prior.i))
assert len(prior)==11
details = []
for x in prior.itertuples(index=False):
    k = np.searchsorted(i,x.i)
    en,final = original_close["enter"][k],original_close["final"][k]
    entry = original_close["price"][k]
    target = np.ceil(entry+drop[k]/np.array([4,2]))
    np.testing.assert_allclose(original_close["net"][k],x.net)
    assert times[en]==pd.Timestamp(x.entry_time)
    after = np.arange(en+1,end[k]+1)
    held = after[after<=final]
    held_break = held[l[held]<first_low[k]]
    before_exit = after[after<final]
    high = h[after].max() if len(after) else np.nan
    rec = dict(i=x.i,entry_time=x.entry_time,first_low=first_low[k],signal_price=strength_close[k],
        fill_price=entry,paid_above_low=entry-first_low[k],protective_distance=entry-protective[k],
        fill_bar_below_pullback=l[en]<first_low[k],held_broke_pullback=len(held_break)>0,
        break_min=held_break[0]-en if len(held_break) else np.nan,
        worst_held_pts=l[held].min()-entry if len(held) else np.nan,
        best_later_pts=high-entry, best_before_exit_pts=h[before_exit].max()-entry if len(before_exit) else np.nan,
        tp1_distance=target[0]-entry,tp2_distance=target[1]-entry,
        horizon_has_tp1_space=high>target[0],horizon_has_tp2_space=high>target[1],
        stop_first=original_close["stopped"][k],tp1=original_close["tp1"][k],
        tp2=original_close["tp2"][k],net=x.net)
    for name in ("pullback_25","pullback_50","pullback_75"):
        price_path = fees[name]
        rec[f"{name}_filled"] = price_path["fill"][k]
        rec[f"{name}_price"] = price_path["price"][k]
        rec[f"{name}_net"] = price_path["net"][k]
    details.append(rec)
d = pd.DataFrame(details)
d.to_csv(out/"11_trades.csv",index=False)
print(d[["i","net","paid_above_low","held_broke_pullback","fill_bar_below_pullback","worst_held_pts",
         "best_later_pts","tp1_distance","tp2_distance","stop_first","tp1","tp2"]].to_string(index=False))
print(d.select_dtypes("bool").sum().to_string())
print(d[["net","pullback_25_net","pullback_50_net","pullback_75_net"]].sum().to_string())
test = a.query("year>=2003")
summary = []
for period,f in (("2003-2026",test),("2003-2025",test.query("year<2026"))):
    s = f.groupby("method").agg(booked=("booked","sum"),added=("added","sum"),
        added_net=("added_net","sum"),lost_winners=("lost_winners","sum"),net=("net","sum"),dd=("dd","max"))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(test.query("year>=2025").round(2).to_string(index=False))
print(test.query("method=='walk' and rule!='original'")[["year","rule","added","added_net"]].to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,metric,title in zip(axes.flat,["net","dd","added_net","lost_winners"],
    ["Net after costs","Annual closed drawdown","New orders net","Original winners displaced"]):
    for name,g in test[test.method.isin(["original","strength_close","walk","pullback_50"])].groupby("method"):
        ax.plot(g.year,g[metric]/(1 if metric=="lost_winners" else 1000),label=name,
                linestyle="--" if name=="walk" else "-")
    ax.set_title(title)
    if metric!="lost_winners":
        ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,axes = plt.subplots(1,2,figsize=(12,4),layout="constrained")
d[["net","pullback_25_net","pullback_50_net","pullback_75_net"]].div(1000).plot.bar(ax=axes[0])
axes[0].set(title="2009: net by order price",xlabel="Original trade",ylabel="NTD thousands")
d[["paid_above_low","best_later_pts","tp1_distance"]].plot.bar(ax=axes[1])
axes[1].set(title="Entry premium and subsequent price room",xlabel="Original trade",ylabel="Index points")
fig.savefig(out/"11_trades.png",dpi=150)


