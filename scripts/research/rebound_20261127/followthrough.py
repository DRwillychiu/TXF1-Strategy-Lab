from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "followthrough"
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
pull = np.full(len(i),-1)
breakout = np.full(len(i),-1)
failure = np.full(len(i),-1)
trough = np.full(len(i),np.inf)
for step in range(1,11):
    j = np.minimum(confirm+step,len(raw)-1)
    valid = active & (confirm+step<=end)
    first_down = valid & (pull<0) & (c[j]<c[j-1])
    pull[first_down] = j[first_down]
    hit = valid & (pull>=0) & (j>pull) & (breakout<0) & (c[j]>h[safe])
    in_path = valid & (breakout<0)
    trough[in_path] = np.minimum(trough[in_path],l[j[in_path]])
    failed = in_path & (failure<0) & (l[j]<l[i])
    failure[failed] = j[failed]
    breakout[hit] = j[hit]
has_break = breakout>=0
has_pull = pull>=0
z = np.maximum(breakout,14)
first = np.maximum(pull,0)
prior_range = np.lib.stride_tricks.sliding_window_view(h-l,14)[i-14].mean(axis=1)
vmed = np.median(np.lib.stride_tricks.sliding_window_view(volume,14)[z-14],axis=1)


def ratio(numerator,denominator,valid):
    return np.divide(numerator,denominator,out=np.full(len(i),np.nan),where=valid&(denominator>0))


velocity = c[z]-c[z-1]
acceleration = c[z]-2*c[z-1]+c[z-2]
features = pd.DataFrame(dict(
    pullback_minute=np.where(has_pull,pull-confirm,np.nan),
    first_pullback_pts=np.where(has_pull,np.maximum(0,c[safe]-l[first]),np.nan),
    trough_vs_signal_low=np.where(has_pull,trough-l[i],np.nan),
    broke_signal_low=failure>=0,
    higher_low_signal=has_break&(trough>l[i]),
    higher_low_confirm=has_break&(trough>l[safe]),
    breakout_minute=np.where(has_break,breakout-confirm,np.nan),
    volume_ratio=ratio(volume[z],vmed,has_break),
    d1_pts=np.where(has_break,velocity,np.nan),
    d2_pts=np.where(has_break,acceleration,np.nan),
    d1=ratio(velocity,prior_range,has_break),
    d2=ratio(acceleration,prior_range,has_break),
    d1_d2_min=ratio(np.minimum(velocity,acceleration),prior_range,has_break)))
ready_to_order = head&has_break&(breakout+1<=end)&features.higher_low_signal.to_numpy()
new_path = fills_for(breakout,ready_to_order,c[z],protective)
assert np.all(new_path["enter"][new_path["fill"]] == breakout[new_path["fill"]]+1)


def book(mask,signal):
    orig = np.flatnonzero(mask&baseline["fill"])
    added = np.flatnonzero(mask&signal&new_path["fill"])
    key = np.r_[orig,added]
    second = np.r_[np.zeros(len(orig),bool),np.ones(len(added),bool)]
    entry = np.r_[baseline["enter"][orig],new_path["enter"][added]]
    final = np.r_[baseline["final"][orig],new_path["final"][added]]
    a,b = np.zeros(len(i),bool),np.zeros(len(i),bool)
    blocked_until = -1
    for j in np.lexsort((key,second,entry)):
        k = key[j]
        if entry[j]>blocked_until and not (a[k] or b[k]):
            (b if second[j] else a)[k] = True
            blocked_until = final[j]
    return a,b


none = np.zeros(len(i),bool)
all_events = np.ones(len(i),bool)
original,_ = book(all_events,none)
ready = times[np.minimum(end+1,len(raw)-1)].year
chosen, training = {}, []
selected = none.copy()
strict = ready_to_order&features.higher_low_confirm.to_numpy()
for y in ref.index:
    hist = (year<y)&(ready<y)
    old,_ = book(hist,none)
    old_net = baseline["net"][old].sum()
    winners = old&(baseline["net"]>0)
    best = 0.
    chosen[y] = "original"
    for name,base_gate in (("signal_low",ready_to_order),("confirm_low",strict)):
        tests = [(name,base_gate)]
        for field in ("volume_ratio","d1","d2","d1_d2_min"):
            values = features[field].to_numpy()
            sample = values[hist&base_gate&np.isfinite(values)]
            if len(sample)>=10:
                for cut in np.unique(np.quantile(sample,[.25,.5,.75])):
                    tests.append((f"{name} {field} ge {cut:.12g}",base_gate&(values>=cut)))
        for label,gate in tests:
            orig,added = book(hist,gate)
            marginal = new_path["net"][added].sum()
            gain = marginal+baseline["net"][orig].sum()-old_net
            displaced = (winners&~orig).sum()
            valid = added.sum()>=10 and marginal>0 and gain>0 and displaced==0
            training.append(dict(year=y,rule=label,added=added.sum(),added_net=marginal,
                                 gain=gain,displaced=displaced,eligible=valid))
            if valid and gain>best:
                best,chosen[y] = gain,label
                selected[year==y] = gate[year==y]

for mode,gate in (("original",none),("signal_low",ready_to_order),("confirm_low",strict),("walk",selected)):
    orig,added = book(all_events,gate)
    for y in ref.index:
        g = year==y
        a,b = orig&g,added&g
        cash = np.r_[baseline["net"][a],new_path["net"][b]]
        endings = np.r_[baseline["final"][a],new_path["final"][b]]
        eq = np.r_[0.,cash[np.argsort(endings,kind="stable")].cumsum()]
        dd = (np.maximum.accumulate(eq)-eq).max()
        displaced = g&original&~orig
        if mode=="original":
            r = protect_ref.loc[y]
            np.testing.assert_allclose([len(cash),cash.sum(),dd],[r.fills,r.net,r.dd])
        annual.append(dict(year=y,method=mode,rule=chosen[y] if mode=="walk" else mode,
            candidates=g.sum(),orders=(g&gate).sum(),added_fills=(g&gate&new_path["fill"]).sum(),
            booked=len(cash),no_booked=g.sum()-len(cash),added=b.sum(),
            added_wins=(b&(new_path["net"]>0)).sum(),added_net=new_path["net"][b].sum(),
            original_net=baseline["net"][a].sum(),displaced=displaced.sum(),
            displaced_winners=(displaced&(baseline["net"]>0)).sum(),
            displaced_winner_net=baseline["net"][displaced&(baseline["net"]>0)].sum(),
            net=cash.sum(),dd=dd))
a = pd.DataFrame(annual)
assert len(a)==108
a.to_csv(out/"annual.csv",index=False)
t = pd.DataFrame(training)
t.to_csv(out/"training.csv",index=False)
panel = pd.read_csv(docs/"range_regime/64_trades.csv")
k = np.searchsorted(i,panel.i)
np.testing.assert_array_equal(i[k],panel.i)
panel = pd.concat([panel[["range_id","i","signal","confirm","immediate_close_net"]],
                   features.iloc[k].reset_index(drop=True)],axis=1)
panel["breakout_before_break_low"] = has_break[k] & ((failure[k]<0)|(breakout[k]<failure[k]))
panel["same_bar_broke_low_and_breakout"] = has_break[k] & (breakout[k]==failure[k])
panel.to_csv(out/"64_paths.csv",index=False)
diagnostic_fields = list(features.columns)+["breakout_before_break_low","same_bar_broke_low_and_breakout"]
counts = panel.groupby("range_id").size()
values = panel.groupby("range_id")[diagnostic_fields].median()
flags = ["broke_signal_low","higher_low_signal","higher_low_confirm",
         "breakout_before_break_low","same_bar_broke_low_and_breakout"]
values.loc[:,flags] = panel.groupby("range_id")[flags].mean()
values.insert(0,"n",counts)
values.to_csv(out/"8_ranges.csv")
dominant = counts.idxmax()
comparison = pd.DataFrame(dict(large=values.loc[dominant],others_median=values.drop(dominant).median(),
                               others_min=values.drop(dominant).min(),others_max=values.drop(dominant).max()))
comparison.to_csv(out/"comparison.csv")
print(comparison.round(4).to_string())
print(panel.groupby("range_id").agg(n=("i","size"),pull=("pullback_minute","count"),
    broke=("broke_signal_low","sum"),breakout=("breakout_minute","count"),
    higher=("higher_low_signal","sum"),same=("same_bar_broke_low_and_breakout","sum")).to_string())
test = a.query("year>=2003")
summary = []
for period,f in (("2003-2026",test),("2003-2025",test.query("year<2026"))):
    s = f.groupby("method").agg(booked=("booked","sum"),added=("added","sum"),added_net=("added_net","sum"),
            displaced_winners=("displaced_winners","sum"),net=("net","sum"),dd=("dd","max"))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(test.query("year>=2025").round(2).to_string(index=False))
print(test.query("method=='walk' and rule!='original'")[["year","rule","added","added_net"]].to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,field,title in zip(axes.flat,["net","dd","added_net","displaced_winners"],
    ["Net after costs","Annual closed drawdown","New orders net","Original winners displaced"]):
    for mode,g in test.groupby("method"):
        ax.plot(g.year,g[field]/(1 if field=="displaced_winners" else 1000),label=mode,
                linestyle="--" if mode=="walk" else "-")
    ax.set_title(title)
    if field!="displaced_winners":
        ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,axes = plt.subplots(2,3,figsize=(13,7),layout="constrained")
for ax,field,title in zip(axes.flat,
    ("first_pullback_pts","higher_low_signal","volume_ratio","d1_pts","d2_pts","broke_signal_low"),
    ("First pullback (points)","Higher low share","Breakout relative volume",
     "Breakout first difference (points)","Breakout second difference (points)","Signal low broke share")):
    ax.bar(values.index.astype(str),values[field],color=["#a05347" if x==dominant else "#4d8fbb"
           for x in values.index])
    ax.set_title(title)
    ax.set_xlabel("2025 rebound interval")
fig.savefig(out/"paths.png",dpi=150)



