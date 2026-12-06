from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "recover_exit"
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
for fraction in (1.,):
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


mask = np.ones(len(i),bool)
orig,new = book(paths["strength_close"],mask)
base = fees["strength_close"]
prior = pd.read_csv(docs/"prebreak_price/annual.csv").query("method == 'strength_close'").set_index("year")
recent = pd.read_csv(docs/"prebreak_price/11_trades.csv").set_index("i")
assert len(recent)==11 and recent.index.isin(i[new]).all()
modes = ("B","exit_now","wait1","wait2","wait3","walk")
choices = [("B",0,0)] + [(f"wait{w}_{p}",w,p) for w in range(4) for p in (0,1,2,4,8)]


def leg_net(entry,price):
    return 200*(price-entry-.35-(entry+price)*.00002)


def legs(k):
    en,entry = base["enter"][k],base["price"][k]
    last_bar = end[k]
    hit_stop = l[en:last_bar+1]<=protective[k]
    rows = []
    for divisor in (4,2):
        target = np.ceil(entry+drop[k]/divisor)
        crosses = h[en:last_bar+1]>target
        if o[en]>=strength_close[k]:
            crosses[0] = False
        hit = np.flatnonzero(crosses|hit_stop)
        if hit.size:
            p = int(hit[0])
            final = en+p
            price = min(o[final],protective[k])-5 if hit_stop[p] else target
        elif last_bar==i[k]+60:
            final,price = last_bar,c[last_bar]-5
        else:
            final,price = last_bar+1,o[last_bar+1]-5
        rows.append((final,price,target))
    return rows


def unrecovered(close, first, last, breach, reclaim, wait):
    pending = -1
    for bar in range(first,last+1):
        if pending>=0:
            if close[bar]>=reclaim:
                pending = -1
            elif bar-pending==wait:
                return bar
        elif close[bar]<breach:
            if wait==0:
                return bar
            pending = bar
    return -1


assert unrecovered([9,8,10,9,8,7],0,5,10,10,2)==5
assert unrecovered([9,10,9],0,2,10,10,1)==-1
assert unrecovered([9,8],0,1,10,10,1)==1
replays = []
for k in np.flatnonzero(new):
    en,entry = base["enter"][k],base["price"][k]
    original = legs(k)
    previous = sum(leg_net(entry,price) for _,price,_ in original)
    last_original = max(p for p,_,_ in original)
    np.testing.assert_allclose(previous,base["net"][k],atol=1e-8)
    assert last_original==base["final"][k]
    final_decision = min(end[k],last_original)-1
    for choice,wait,points in choices:
        alt = original.copy()
        level = first_low[k]-points if choice!="B" else np.nan
        signal_bar = unrecovered(c, en, final_decision, level, first_low[k], wait)
        changed = 0
        if signal_bar>=0:
            fire = signal_bar+1
            for slot,(final,price,target) in enumerate(original):
                if final>=fire and protective[k]<o[fire]<=target:
                    alt[slot] = (fire,o[fire]-5,target)
                    changed += 1
        final = max(p for p,_,_ in alt)
        net = sum(leg_net(entry,price) for _,price,_ in alt)
        assert final<=last_original
        replays.append(dict(i=i[k],year=year[k],entry_i=en,entry_time=times[en],
            rule=choice,threshold=level,signal_min=signal_bar-en if signal_bar>=0 else np.nan,
            signal_time=times[signal_bar] if signal_bar>=0 else pd.NaT,early_lots=changed,
            final=final,original_final=last_original,exit_year=times[last_original].year,
            base_net=previous,net=net,change=net-previous))
d = pd.DataFrame(replays)
assert len(d)==new.sum()*len(choices)
d.to_csv(out/"all_exit_replays.csv",index=False)
earlier = pd.read_csv(docs/"pullback_exit/all_exit_replays.csv")
for points in (0,1,2,4,8):
    p = d[d.rule.eq(f"wait0_{points}")].set_index("i").sort_index()
    q = earlier[earlier.rule.eq(f"break{points}")].set_index("i").sort_index()
    np.testing.assert_array_equal(p.index,q.index)
    np.testing.assert_allclose(p[["net","final","early_lots"]],q[["net","final","early_lots"]])
eleven = d[d.i.isin(recent.index)&d.rule.isin(["B","wait0_0","wait1_0","wait2_0","wait3_0"])]
eleven.to_csv(out/"11_trades.csv",index=False)
print(eleven.groupby("rule").agg(net=("net","sum"),wins=("net",lambda x:(x>0).sum())).to_string())
selection,training = {},[]
for y in ref.index:
    hist = d[(d.year<y)&(d.exit_year<y)]
    n = hist.rule.eq("B").sum()
    score = hist.groupby("rule").net.sum().to_dict()
    sets = {"B":["B"],"exit_now":["B",*[r for r,w,p in choices if r!="B" and w==0]],
            **{f"wait{j}":["B",*[r for r,w,p in choices if w==j]] for j in (1,2,3)},
            "walk":["B",*[r for r,w,p in choices if w>0]]}
    for mode,allowed in sets.items():
        rule = max(allowed,key=score.get) if n>=12 else "B"
        selection[y,mode] = rule
        training.append(dict(year=y,method=mode,rule=rule,train_n=n,train_net=score.get(rule,np.nan)))
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
annual = []
for y in ref.index:
    current = d[d.year.eq(y)]
    unchanged = orig&(year==y)
    for mode in modes:
        picked = selection[y,mode]
        alt = current[current.rule.eq(picked)]
        net = alt.net.to_numpy()
        old_net = alt.base_net.to_numpy()
        cash = np.r_[baseline["net"][unchanged],net]
        times_out = np.r_[baseline["final"][unchanged],alt.final.to_numpy()]
        seq = np.r_[0.,cash[np.argsort(times_out,kind="stable")].cumsum()]
        dd = (np.maximum.accumulate(seq)-seq).max()
        previous = prior.loc[y]
        if mode=="B":
            np.testing.assert_allclose([len(cash),cash.sum(),dd,net.sum()],
                                       [previous.booked,previous.net,previous.dd,previous.added_net])
        winners = old_net>0
        missed = np.maximum(0,old_net[winners]-np.maximum(0,net[winners])).sum()
        annual.append(dict(year=y,method=mode,rule=picked,candidates=previous.candidates,
            booked=len(cash),added=len(net),no_booked=previous.candidates-len(cash),
            early_trades=alt.early_lots.gt(0).sum(),early_lots=alt.early_lots.sum(),
            baseline_added=old_net.sum(),added_net=net.sum(),original_net=baseline["net"][unchanged].sum(),
            net=cash.sum(),dd=dd,net_change=(net-old_net).sum(),profits_missed=missed,
            winners_preserved=(winners&(net>0)).sum(), winners_harmed=(winners&(net<old_net-1e-7)).sum(),
            winners_flipped=(winners&(net<=0)).sum()))
a = pd.DataFrame(annual)
assert len(a)==162
a.to_csv(out/"annual.csv",index=False)
test = a.query("year>=2003")
summary = []
for period,f in (("2003-2026",test),("2003-2025",test.query("year<2026"))):
    s = f.groupby("method").agg(added=("added","sum"),early=("early_trades","sum"),
        added_net=("added_net","sum"),net=("net","sum"),dd=("dd","max"),
        missed=("profits_missed","sum"),preserved=("winners_preserved","sum"),flipped=("winners_flipped","sum"))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(test.query("year>=2025 and method in ['B','walk','exit_now','wait1','wait2','wait3']").round(2).to_string(index=False))
print(test.query("method=='walk'").groupby("rule").size().to_string())
fig,axes = plt.subplots(3,1,figsize=(11,8),sharex=True,layout="constrained")
for ax,metric,title in zip(axes,("net","dd","profits_missed"),
    ("Net after costs","Annual closed drawdown","Original positive profit lost")):
    for mode,g in test[test.method.isin(list(modes))].groupby("method"):
        ax.plot(g.year,g[metric]/1000,label=mode,linestyle="--" if mode=="walk" else "-")
    ax.set_title(title)
    ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0].legend()
fig.savefig(out/"annual.png",dpi=150)

