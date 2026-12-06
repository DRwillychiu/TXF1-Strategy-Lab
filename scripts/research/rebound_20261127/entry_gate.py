from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "entry_gate"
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


paths = {name:replay(settings) for name,settings in params.items()}
baseline = paths["original"]
baseline_booked = schedule(baseline["fill"],baseline["enter"],baseline["final"])
chosen = {k:v.copy() for k,v in baseline.items()}
ready_year = times[np.minimum(end+1,len(raw)-1)].year
training, selection = [], {}
for y in ref.index:
    train = (year<y)&(ready_year<y)
    orig = schedule(baseline["fill"]&train,baseline["enter"],baseline["final"])
    best = 0.
    selection[y] = "original"
    for name,path in paths.items():
        booked = schedule(path["fill"]&train,path["enter"],path["final"])
        added = booked & ~orig
        lost = orig & (baseline["net"]>0) & (~booked | (path["net"]<baseline["net"]-1e-7))
        added_net = path["net"][added].sum()
        gain = path["net"][booked].sum()-baseline["net"][orig].sum()
        eligible = added.sum()>=5 and added_net>0 and gain>0 and not lost.any()
        training.append(dict(year=y,rule=name,added=added.sum(),added_net=added_net,
                             gain=gain,winners_harmed=lost.sum(),eligible=eligible))
        if eligible and gain>best:
            best,selection[y] = gain,name
    for k,val in chosen.items():
        val[year==y] = paths[selection[y]][k][year==y]
paths["walk"] = chosen


def stages(path,mask):
    return [int((mask&x).sum()) for x in (path["confirmed"],path["pullback"],path["reclaimed"],
                                         path["filtered"],path["order"],path["fill"])]


for name,path in paths.items():
    booked = schedule(path["fill"],path["enter"],path["final"])
    for y in ref.index:
        g = year==y
        b = np.flatnonzero(g&booked)
        b = b[np.argsort(path["final"][b],kind="stable")]
        cash = path["net"][b]
        eq = np.r_[0.,cash.cumsum()]
        dd = (np.maximum.accumulate(eq)-eq).max()
        old = g & baseline_booked
        winners = old & (baseline["net"]>0)
        added = g & booked & ~baseline_booked
        lost = winners & ~booked
        eroded = winners & booked & (path["net"]<baseline["net"]-1e-7)
        if name=="original":
            r = protect_ref.loc[y]
            np.testing.assert_allclose([len(b),cash.sum(),dd],[r.fills,r.net,r.dd])
        confirmed,pullback,reclaimed,filtered,orders,fills = stages(path,g)
        annual.append(dict(year=y,rule=name,selected=selection[y] if name=="walk" else name,
            candidates=g.sum(),confirmed=confirmed,pullback=pullback,reclaimed=reclaimed,
            filtered=filtered,orders=orders,fills=fills,booked=len(b),
            added=added.sum(),added_winners=(added&(path["net"]>0)).sum(),
            added_net=path["net"][added].sum(),original_winners=winners.sum(),
            lost_winners=lost.sum(),lost_winner_net=baseline["net"][lost].sum(),
            eroded_winners=eroded.sum(),net=cash.sum(),dd=dd))
    for k in np.flatnonzero(booked):
        diagnostic.append((name,year[k],i[k],times[path["enter"][k]],path["net"][k],baseline_booked[k]))

a = pd.DataFrame(annual)
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
bookings = pd.DataFrame(diagnostic,columns=["rule","year","i","entry_time","net","base_booked"])
bookings.to_csv(out/"booked.csv",index=False)
test2025 = year==2025
gate = np.select([~baseline["confirmed"],~baseline["pullback"],~baseline["reclaimed"],
    baseline["filtered"],~baseline["fill"],~baseline_booked],
    ["confirm","pullback","reclaim","protect","no_fill","overlap"],default="booked")
opps = []
for name,path in paths.items():
    if name in ("original","walk"):
        continue
    profitable = test2025 & path["fill"] & (path["net"]>0) & ~baseline_booked
    for k in np.flatnonzero(profitable):
        opps.append((name,i[k],times[i[k]],times[path["enter"][k]],gate[k],path["net"][k]))
miss = pd.DataFrame(opps,columns=["rule","i","signal_time","entry_time","baseline_first_failed","net"])
miss.to_csv(out/"2025_missed.csv",index=False)
unique = miss.sort_values("net",ascending=False).drop_duplicates("i")
print("MISSED",unique.groupby("baseline_first_failed").net.agg(["count","sum"]).to_string())
print("Stage counts by variant",a.query("year==2025").to_string(index=False))
atlas = pd.read_csv(docs/"atlas2_out/legs_2.csv").query("speed_class == '急殺'").copy()
atlas["low_time"],atlas["peak_time"] = pd.to_datetime(atlas.low_time),pd.to_datetime(atlas.peak_time)
within = []
signal_times = times[i]
for row in atlas.itertuples(index=False):
    r = bookings[bookings.entry_time.between(row.low_time,row.peak_time)]
    window = (signal_times>=row.low_time)&(signal_times<=row.peak_time)
    missed_here = unique.entry_time.between(row.low_time,row.peak_time).sum()
    for mode in ("original","walk"):
        matches = r[r.rule.eq(mode)]
        state = stages(paths[mode],window)
        within.append(dict(year=row.year,low=row.low_time,peak=row.peak_time,drop_pct=row.drop_pct,
                           rebound_pct=row.reb_pct,rule=mode,booked=len(matches),
                           profitable=matches.net.gt(0).sum(),net=matches.net.sum(),
                           signals_in_range=window.sum(),confirmed_signals=state[0],
                           pulled_back_signals=state[1],reclaimed_signals=state[2],
                           filtered_signals=state[3],orders_from_signals=state[4],
                           profitable_2025_alternatives_filled_in_range=missed_here))
coverage = pd.DataFrame(within)
coverage.to_csv(out/"atlas_coverage.csv",index=False)
print("ATLAS",coverage.query("year>=2025").groupby(["year","rule"]).agg(
    ranges=("booked","size"),hit=("booked",lambda z:(z>0).sum()),wins=("profitable","sum")).to_string())
print("ATLAS STAGES 2025",coverage.query("year==2025 and rule=='original'").iloc[:,9:].sum().to_string())
summary = []
for period,sub in (("2003-2026",a.query("year>=2003")),("2003-2025",a.query("2003<=year<=2025"))):
    s = sub.groupby("rule").agg(booked=("booked","sum"),added=("added","sum"),
        added_net=("added_net","sum"),lost_winners=("lost_winners","sum"),
        net=("net","sum"),dd=("dd","max"))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print("FOCUS",a.query("year>=2025 and rule in ['original','walk']").to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,metric,title in zip(axes.flat,["net","dd","added_net","lost_winners"],
    ["Net after costs","Annual closed drawdown","New orders net after costs","Original winners lost"]):
    for mode,g in a.query("year>=2003 and rule in ['original','walk']").groupby("rule"):
        ax.plot(g.year,g[metric]/(1 if metric=="lost_winners" else 1000),label=mode,
                linestyle="--" if mode=="walk" else "-")
    ax.set_title(title)
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,axes = plt.subplots(1,2,figsize=(11,4),layout="constrained")
st = a.query("year==2025 and rule=='original'").iloc[0]
axes[0].bar(["Events","Confirm","Pullback","Reclaim","Order","Fill"],[st.candidates,st.confirmed,
    st.pullback,st.reclaimed,st.orders,st.fills])
axes[0].set_yscale("symlog",linthresh=1)
axes[0].set_title("2025 original entry stages")
axes[1].bar(unique.baseline_first_failed.value_counts().index,unique.baseline_first_failed.value_counts())
axes[1].set_title("2025 profitable trades found by single-gate alternatives")
fig.savefig(out/"2025_gates.png",dpi=150)



