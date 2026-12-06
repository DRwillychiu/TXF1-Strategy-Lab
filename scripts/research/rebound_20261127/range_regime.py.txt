from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "range_regime"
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
immediate = fills_for(confirm,active,c[safe],protective)
all_mask = np.ones(len(i),dtype=bool)
orig = schedule(baseline["fill"],baseline["enter"],baseline["final"])
confirmed = np.flatnonzero(active)
times_confirmed = times[confirm[confirmed]].values
cluster = np.full(len(i),-1,dtype=int)
cluster[confirmed] = np.cumsum(np.r_[True,np.diff(times_confirmed)>=np.timedelta64(60,"m")])
first = np.r_[True,cluster[confirmed][1:]!=cluster[confirmed][:-1]]
first_signal = confirmed[first]
first_mask = np.zeros(len(i),dtype=bool)
first_mask[first_signal] = True
spread = h[safe]-l[safe]
history_high = np.lib.stride_tricks.sliding_window_view(h,14)[i-14]
peak = history_high.max(axis=1)
age = 14-history_high.argmax(axis=1)
history_range = np.lib.stride_tricks.sliding_window_view(h-l,14)[i-14].mean(axis=1)
history_volume = np.median(np.lib.stride_tricks.sliding_window_view(volume,14)[i-14],axis=1)
indexes = np.minimum(i[:,None]+np.arange(4),len(raw)-1)
post = indexes[:,1:]
changes = np.diff(c[indexes],axis=1)
path_length = np.abs(changes).sum(axis=1)
post_peak = h[post].max(axis=1)


def ratio(top,bottom):
    return np.divide(top,bottom,out=np.full(len(i),np.nan),where=bottom>0)


confirm_features = pd.DataFrame({
    "selloff_pct_per_min":ratio(100*(peak-l[i]),peak*age),
    "selloff_pts_per_min":(peak-l[i])/age,
    "prior_range_rel_price":ratio(100*history_range,c[i]),
    "signal_range_ratio":source.amplitude.to_numpy(),
    "confirm_range_ratio":ratio((h[post]-l[post]).mean(axis=1),history_range),
    "signal_volume_ratio":source.volume.to_numpy(),
    "confirm_volume_ratio":ratio(volume[post].mean(axis=1),history_volume),
    "rebound_up_closes":(changes>0).sum(axis=1),
    "rebound_efficiency":ratio(c[safe]-c[i],path_length),
    "rebound_giveback_ratio":ratio(post_peak-c[safe],post_peak-l[i]),
    "rebound_recovery":recovery})


def first_by_group(eligible):
    possible = np.flatnonzero(eligible & active)
    _, loc = np.unique(cluster[possible],return_index=True)
    return possible[loc]


def book(mask, immediate_signals):
    old = np.flatnonzero(mask&baseline["fill"])
    send = first_by_group(immediate_signals&mask)
    new = send[immediate["fill"][send]]
    keys = np.r_[old,new]
    is_new = np.r_[np.zeros(len(old),dtype=bool),np.ones(len(new),dtype=bool)]
    entry = np.r_[baseline["enter"][old],immediate["enter"][new]]
    final = np.r_[baseline["final"][old],immediate["final"][new]]
    order = np.lexsort((keys,is_new,entry))
    taken, added = np.zeros(len(i),dtype=bool),np.zeros(len(i),dtype=bool)
    occupied = -1
    for k in order:
        event = keys[k]
        if entry[k]>occupied and not added[event]:
            (added if is_new[k] else taken)[event] = True
            occupied = final[k]
    return taken,added


none = np.zeros(len(i),dtype=bool)
np.testing.assert_array_equal(book(all_mask,none)[0],orig)
ready = times[np.minimum(end+1,len(raw)-1)].year
selected = none.copy()
training, chosen = [], {}
for y in ref.index:
    hist = (year<y)&(ready<y)
    old = schedule(baseline["fill"]&hist,baseline["enter"],baseline["final"])
    old_net = baseline["net"][old].sum()
    winners = old&(baseline["net"]>0)
    best = 0.
    chosen[y] = "original"
    thresholds = [("all","",np.nan,first_mask)]
    for feature in confirm_features:
        values = confirm_features[feature].to_numpy()
        sample = values[first_mask&hist&np.isfinite(values)]
        if len(sample)>=10:
            for cut in np.unique(np.quantile(sample,[.25,.5,.75])):
                thresholds.extend((feature,side,cut,test) for side,test in
                                  (("le",first_mask & (values<=cut)),("ge",first_mask & (values>=cut))))
    for field,side,cut,eligible in thresholds:
        kept,added = book(hist,eligible)
        count = added.sum()
        added_net = immediate["net"][added].sum()
        gain = added_net+baseline["net"][kept].sum()-old_net
        lost = (winners&~kept).sum()
        valid = (count>=10 and added_net>0 and gain>0 and lost==0)
        rule = "all" if field=="all" else f"{field} {side} {cut:.12g}"
        training.append((y,rule,count,added_net,gain,lost,valid))
        if valid and gain>best:
            best = gain
            chosen[y] = rule
            selected[year==y] = eligible[year==y]

results = []
for mode,rule in (("original",none),("all_grouped",first_mask),("walk",selected)):
    kept,added = book(all_mask,rule)
    sends = first_by_group(rule)
    for y in ref.index:
        mask = year==y
        original_pnl = baseline["net"][mask&kept]
        added_pnl = immediate["net"][mask&added]
        cash = np.r_[original_pnl,added_pnl]
        exit_bar = np.r_[baseline["final"][mask&kept],immediate["final"][mask&added]]
        cum = np.r_[0.,cash[np.argsort(exit_bar,kind="stable")].cumsum()]
        drawdown = (np.maximum.accumulate(cum)-cum).max()
        dropped = mask&orig&~kept
        lost = dropped&(baseline["net"]>0)
        if mode=="original":
            r = protect_ref.loc[y]
            np.testing.assert_allclose([len(cash),cash.sum(),drawdown],[r.fills,r.net,r.dd])
        results.append(dict(year=y,method=mode,rule=chosen[y] if mode=="walk" else mode,
            candidates=mask.sum(),groups=(mask&first_mask).sum(),orders=mask[sends].sum(),
            immediate_unfilled=(mask[sends]&~immediate["fill"][sends]).sum(),
            booked=len(cash),added=len(added_pnl),added_winners=(added_pnl>0).sum(),
            added_net=added_pnl.sum(),original_net=original_pnl.sum(),displaced=dropped.sum(),
            displaced_winners=lost.sum(),displaced_winner_net=baseline["net"][lost].sum(),
            net=cash.sum(),dd=drawdown))

a = pd.DataFrame(results)
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training,columns=["year","rule","added","added_net","gain","winners_displaced","eligible"]
             ).to_csv(out/"training.csv",index=False)
panel = pd.read_csv(docs/"atlas_entry/80_signals.csv").query("immediate_close_within").reset_index(drop=True)
panel_index = np.searchsorted(i,panel.i)
np.testing.assert_array_equal(i[panel_index],panel.i)
np.testing.assert_allclose(immediate["net"][panel_index],panel.immediate_close_net)
assert len(panel)==64 and panel.immediate_close_net.gt(0).sum()==32
panel = pd.concat([panel,confirm_features.iloc[panel_index].reset_index(drop=True)],axis=1)
panel["group_head"] = first_mask[panel_index]
panel.to_csv(out/"64_trades.csv",index=False)
features = list(confirm_features.columns)
per_range = panel.groupby("range_id")[features].median()
counts = panel.groupby("range_id").immediate_close_net.agg(fills="size",
    wins=lambda x:(x>0).sum(),net="sum")
dominant = counts.fills.idxmax()
assert counts.loc[dominant,"fills"]==44 and len(counts)==8
others = per_range.drop(dominant)
comparison = pd.DataFrame(dict(dominant=per_range.loc[dominant],others_median=others.median(),
    others_min=others.min(),others_max=others.max(),
    others_below=others.lt(per_range.loc[dominant]).sum(),
    others_above=others.gt(per_range.loc[dominant]).sum()))
comparison.to_csv(out/"range_comparison.csv")
counts.join(per_range).to_csv(out/"8_ranges.csv")
print(comparison.round(4).to_string())
print(counts.to_string())
print("traded group heads by range",panel.groupby("range_id").group_head.sum().to_dict())
test = a.query("year>=2003")
summary = []
for period,frame in (("2003-2026",test),("2003-2025",test.query("year<2026"))):
    s = frame.groupby("method").agg(booked=("booked","sum"),added=("added","sum"),
        added_net=("added_net","sum"),displaced_winners=("displaced_winners","sum"),
        net=("net","sum"),dd=("dd","max"))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(test.query("year>=2025").round(2).to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,metric,title in zip(axes.flat,["net","dd","added_net","displaced_winners"],
    ["Net after costs","Annual closed drawdown","Added orders net","Original winners displaced"]):
    for name,g in test.groupby("method"):
        ax.plot(g.year,g[metric]/(1 if metric=="displaced_winners" else 1000),label=name,
                linestyle="--" if name=="walk" else "-")
    ax.set_title(title)
    if metric!="displaced_winners":
        ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,axes = plt.subplots(2,2,figsize=(11,6),layout="constrained")
for ax,field,title in zip(axes.flat,
    ("selloff_pct_per_min","confirm_range_ratio","confirm_volume_ratio","rebound_efficiency"),
    ("Selloff (% per minute)","Confirmation range / prior range","Confirmation volume / prior volume",
     "Rebound efficiency")):
    ax.bar(per_range.index.astype(str),per_range[field],
           color=["#a05347" if x==dominant else "#4d8fbb" for x in per_range.index])
    ax.set_title(title)
    ax.set_xlabel("2025 rebound interval")
fig.savefig(out/"8_ranges.png",dpi=150)

