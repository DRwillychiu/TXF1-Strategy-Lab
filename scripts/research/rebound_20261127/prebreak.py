from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "prebreak"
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
specs = {}
for anchor in ("signal","confirm"):
    specs[f"{anchor}_base"] = (anchor,0.,0.)
    for cut in (.25,.5,1.):
        for label,x,y in (("d1",cut,0.),("d2",0.,cut),("both",cut,cut)):
            specs[f"{anchor}_{label}_{cut:g}"] = (anchor,x,y)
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

none = np.zeros(len(i),bool)
orig = schedule(baseline["fill"],baseline["enter"],baseline["final"])
empty = dict(fill=none,order=none,enter=i.copy(),final=i.copy(),net=np.zeros(len(i)))
paths = {"original":empty}
for name,j in decisions.items():
    p = fills_for(j,j>=0,c[np.maximum(j,0)],protective)
    assert np.all(p["enter"][p["fill"]]==j[p["fill"]]+1)
    paths[name] = {key:p[key] for key in empty}


def book(path,mask):
    old = np.flatnonzero(baseline["fill"]&mask)
    new = np.flatnonzero(path["fill"]&mask)
    key = np.r_[old,new]
    is_new = np.r_[np.zeros(len(old),bool),np.ones(len(new),bool)]
    entering = np.r_[baseline["enter"][old],path["enter"][new]]
    ending = np.r_[baseline["final"][old],path["final"][new]]
    old_book,new_book = np.zeros(len(i),bool),np.zeros(len(i),bool)
    last_exit = -1
    for k in np.lexsort((key,is_new,entering)):
        event = key[k]
        if entering[k]>last_exit and not (old_book[event] or new_book[event]):
            (new_book if is_new[k] else old_book)[event] = True
            last_exit = ending[k]
    return old_book,new_book


all_events = np.ones(len(i),bool)
np.testing.assert_array_equal(book(empty,all_events)[0],orig)
ready = times[np.minimum(end+1,len(raw)-1)].year
training, choice = [], {}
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
        orig_kept,extra = book(path,hist)
        added = extra.sum()
        added_net = path["net"][extra].sum()
        gain = baseline["net"][orig_kept].sum()+added_net-old_net
        lost = (winners&~orig_kept).sum()
        eligible = added>=10 and added_net>0 and gain>0 and lost==0
        training.append(dict(year=y,rule=name,added=added,added_net=added_net,gain=gain,
                             lost_winners=lost,eligible=eligible))
        if eligible and gain>best:
            best,choice[y] = gain,name
    for key,value in walk.items():
        value[year==y] = paths[choice[y]][key][year==y]

fills = []
for name,path in (("original",empty),("early_signal",paths["signal_base"]),
                  ("early_confirm",paths["confirm_base"]),("early_walk",walk)):
    okeep,extra = book(path,all_events)
    for y in ref.index:
        g = year==y
        old,new = g&okeep,g&extra
        cash = np.r_[baseline["net"][old],path["net"][new]]
        exits_at = np.r_[baseline["final"][old],path["final"][new]]
        equity = np.r_[0.,cash[np.argsort(exits_at,kind="stable")].cumsum()]
        dd = (np.maximum.accumulate(equity)-equity).max()
        drop_old = g&orig&~okeep
        lost = drop_old&(baseline["net"]>0)
        if name=="original":
            r = protect_ref.loc[y]
            np.testing.assert_allclose([len(cash),cash.sum(),dd],[r.fills,r.net,r.dd])
        annual.append(dict(year=y,method=name,rule=choice[y] if name=="early_walk" else name,
            candidates=g.sum(),orders=(g&path["order"]).sum(),added_fills=(g&path["fill"]).sum(),
            booked=len(cash),no_booked=g.sum()-len(cash),added=new.sum(),
            added_wins=(new&(path["net"]>0)).sum(),added_net=path["net"][new].sum(),
            original_net=baseline["net"][old].sum(),displaced=drop_old.sum(),
            displaced_winners=lost.sum(),displaced_winner_net=baseline["net"][lost].sum(),
            net=cash.sum(),dd=dd))
    for k in np.flatnonzero(extra):
        fills.append((name,year[k],i[k],times[path["enter"][k]],path["net"][k]))
a = pd.DataFrame(annual)
old = pd.read_csv(docs/"followthrough/annual.csv")
columns = {"walk":"break_walk","signal_low":"break_signal","confirm_low":"break_confirm"}
old = old[old.method.isin(columns)].assign(method=lambda x:x.method.map(columns))
assert set(a.columns)==set(old.columns)
a = pd.concat([a,old],ignore_index=True)
assert len(a)==189
a.to_csv(out/"annual.csv",index=False)
t = pd.DataFrame(training)
t.to_csv(out/"training.csv",index=False)
pd.DataFrame(fills,columns=["method","year","i","entry_time","net"]).to_csv(out/"added_trades.csv",index=False)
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
print(test.query("method=='early_walk' and rule!='original'")[["year","rule","added","added_net"]].to_string(index=False))
print("TRAIN ELIGIBLE",t.eligible.sum())
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,key,title in zip(axes.flat,["net","dd","added_net","displaced_winners"],
    ["Net after costs","Annual closed drawdown","New orders net","Original winners displaced"]):
    for name,g in test[test.method.isin(["original","early_walk","break_walk"])].groupby("method"):
        ax.plot(g.year,g[key]/(1 if key=="displaced_winners" else 1000),label=name,
                linestyle="--" if name=="early_walk" else "-")
    ax.set_title(title)
    if key!="displaced_winners":
        ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,axes = plt.subplots(1,2,figsize=(12,4),layout="constrained")
for ax,y in zip(axes,(2025,2026)):
    g = test[test.year.eq(y)]
    ax.bar(g.method,g.net/1000)
    ax.set_title(str(y))
    ax.set_ylabel("Net after costs (NTD thousands)")
    ax.tick_params(axis="x",rotation=40)
fig.savefig(out/"recent.png",dpi=150)

