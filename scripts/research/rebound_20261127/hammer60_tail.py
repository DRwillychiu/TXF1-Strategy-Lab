
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
out = root / "docs/research/rebound_20261127/hammer60_tail"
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

source = root/"docs/research/rebound_20261127"
fixed = pd.read_csv(source/"hammer60_exception/trades.csv").query("not base_skip or restored")
margin = pd.read_csv(source/"data/processed/tx_margin_history.csv")
margin["at"] = pd.to_datetime(margin.effective,format="%Y-%m-%d",errors="coerce")+pd.Timedelta(hours=13,minutes=46)
margin = margin.dropna(subset=["at","init_after"]).sort_values("at").drop_duplicates("at",keep="last")
raw_values = [raw[k].to_numpy(float) for k in ("Open","High","Low","Close")]
ro,rh,rl,rc = raw_values
trades,marks = [],{}


def leg(entry,exit_price):
    return 200*(exit_price-entry-.35-(entry+exit_price)*.00002)


policies = ("original",)
diagnosis, minute_rows = [], []
first_end, leg_fills = {}, {}
for policy in policies:
    minutes, g = 60, fixed
    keys = raw.run*(len(raw)+1)+raw.age//minutes
    k = raw.groupby(keys,sort=False).agg(run=("run","first"),start=("seq","first"),
        end=("seq","last"),n=("seq","size"),open=("Open","first"),high=("High","max"),
        low=("Low","min"),close=("Close","last"))
    k = k[k.n.eq(minutes)].reset_index(drop=True)
    starts,ends,runs,o,h,l,c = [k[f].to_numpy() for f in ("start","end","run","open","high","low","close")]
    ma = k.close.rolling(5).mean().to_numpy()
    target_at = k.high.shift().rolling(5).max().to_numpy()
    stop_at = np.minimum.accumulate(np.where(np.r_[runs[1:]!=runs[:-1],True],
                                            np.arange(len(k)),len(k))[::-1])[::-1]
    last_fill = -1
    for x in g.sort_values("entry").itertuples(index=False):
        en = int(np.searchsorted(starts,x.entry))
        assert starts[en]==x.entry and runs[en-1]==runs[en]
        overlap = x.entry<=last_fill
        entry = o[en]+5
        upper = min(o[en-1],c[en-1])
        init = np.floor(upper-(upper-l[en-1])/3)
        assert np.isclose(entry-init,x.fill_risk)
        stop, moved = init,False
        target = target_at[en-1]
        active = [True,True]
        legs,path = [],[]
        realized,pending = 0.,""
        def close_leg(slot,j,price,kind):
            active[slot] = False
            legs.append((slot,j,price,kind,leg(entry,price)))

        for bar in range(en,stop_at[en]+1):
            first,second = bar==en,bar==en+1
            if pending:
                for slot in ((0,) if pending=="short_ma" else (0,1)):
                    if active[slot]:
                        close_leg(slot,starts[bar],ro[starts[bar]]-5,pending)
                realized = sum(q[4] for q in legs)
            if not any(active):
                break
            for j in range(starts[bar],ends[bar]+1):
                n = sum(active)
                opening = realized+n*leg(entry,ro[j]-5)
                upper_mark = realized+n*leg(entry,rh[j]-5)
                lower = realized+n*leg(entry,rl[j]-5)
                if (moved or policy=="intrabar") and rl[j]<=stop:
                    for slot in (0,1):
                        if active[slot]:
                            close_leg(slot,j,min(ro[j],stop)-5,"moved_stop" if moved else "intrabar_stop")
                elif not active[0] and active[1] and rh[j]>target:
                    close_leg(1,j,target,"origin")
                realized = sum(q[4] for q in legs)
                closing = realized+sum(active)*leg(entry,rc[j]-5)
                path.append((j,opening,closing,upper_mark,lower))
                if not any(active):
                    break
            if not any(active):
                break
            pending = ""
            if c[bar]<=stop:
                pending = "wick_close"
            elif not first and c[bar]<=l[bar-1]:
                pending = "prior_low_close"
            elif active[0] and c[bar]>ma[bar]:
                pending = "short_ma"
            if second and policy in ("original","move_third","move_two_thirds") and pending not in (
                    "wick_close","prior_low_close") and l[bar]<=init<c[bar]:
                section = {"original":1.,"move_third":1/3,"move_two_thirds":2/3}[policy]
                bottom = min(o[bar],c[bar])
                stop,moved = np.floor(bottom-section*(bottom-l[bar])),True
        if any(active):
            final = min(stop_at[en]+1,len(k)-1)
            j = starts[final] if final>stop_at[en] else ends[final]
            price = (ro[j] if final>stop_at[en] else rc[j])-5
            for slot in (0,1):
                if active[slot]:
                    close_leg(slot,j,price,"gap")
        legs.sort()
        first_end[x.entry] = ends[en]
        leg_fills[x.entry] = legs.copy()
        final_fill = max(q[1] for q in legs)
        last_fill = max(last_fill,final_fill)
        net = sum(q[4] for q in legs)
        path.append((final_fill,net,net,net,net))
        marks[policy,x.entry] = path
        a,b = legs
        trades.append(dict(minutes=minutes,policy=policy,year=x.year,entry=x.entry,entry_time=time[x.entry], overlap=overlap,
            entry_price=entry,exit=final_fill,exit_year=time[final_fill].year,net=net,old_net=x.net,
            first_time=time[a[1]],first_reason=a[3],first_net=a[4],
            tail_time=time[b[1]],tail_reason=b[3],tail_net=b[4]))
        if policy=="original" and x.year==2025 and a[3]==b[3]=="wick_close":
            finish = int(ends[min(en+1,stop_at[en])])
            j = np.arange(x.entry,finish+1)
            hits = j[rl[j]<=init]
            touch = hits[0] if len(hits) else None
            pre_touch = j[j<touch] if touch is not None else j
            live = j[j<final_fill]
            peak = live[np.argmax(rh[live])] if len(live) else None
            diagnosis.append(dict(entry=x.entry,entry_time=time[x.entry],entry_price=entry,stop_price=init,
                first_touch_min=touch-x.entry if touch is not None else np.nan,
                first_60_close_pts=c[en]-entry,
                second_60_close_pts=c[en+1]-entry if en<stop_at[en] else np.nan,
                path_mfe_pts=rh[j].max()-entry,path_mae_pts=rl[j].min()-entry,
                mfe_before_touch_pts=rh[pre_touch].max()-entry if len(pre_touch) else np.nan,
                mfe_held_pts=rh[peak]-entry if peak is not None else np.nan,
                peak_held_min=peak-x.entry if peak is not None else np.nan,
                optimistic_peak_net=2*leg(entry,rh[peak]-5) if peak is not None else np.nan,
                first_exit_min=final_fill-x.entry,net=net))
            for z in j:
                minute_rows.append(dict(entry=x.entry,entry_time=time[x.entry],time=time[z],minute=z-x.entry,
                    open=ro[z]-entry,high=rh[z]-entry,low=rl[z]-entry,close=rc[z]-entry,
                    stop_pts=init-entry,held=z<final_fill))
d = pd.DataFrame(trades)
assert len(d)==len(fixed)*len(policies)



def stats(g):
    cash = g.net.to_numpy()
    pos,neg = cash[cash>0].sum(),-cash[cash<0].sum()
    equity = np.r_[0.,cash.cumsum()]
    dd = (np.maximum.accumulate(equity)-equity).max()
    return dict(n=len(cash),net=cash.sum(),win=(cash>0).mean() if len(cash) else np.nan,
                pf=pos/neg if neg else np.inf if pos else np.nan,closed_dd=dd)


margin_values = margin.init_after.to_numpy()
margin_times = margin["at"].to_numpy()


def risk(g):
    cash,peak,stress_peak = 0.,0.,0.
    low_dd,high_dd = 0.,0.
    verified_breach,possible_breach = 0.,0.
    largest = {}
    for row in g.itertuples(index=False):
        local = 0.
        path = mark_path(row)
        for j,op,close,hi,lo in path:
            peak = max(peak,cash+op)
            low_dd = max(low_dd,peak-cash-op,peak-cash-close)
            observed = max(peak-cash-op,peak-cash-close)
            peak = max(peak,cash+close)
            stress_peak = max(stress_peak,cash+hi,cash+op,cash+close)
            upper = max(stress_peak-cash-lo,stress_peak-cash-close)
            idx = np.searchsorted(margin_times,time[j].to_datetime64(),side="right")-1
            if upper>high_dd:
                high_dd = upper
                largest = dict(stress_time=time[j],stress_trade=row.entry,
                    stress_margin=margin_values[idx] if idx>=0 and time[j].year>=2020 else np.nan)
            if idx>=0 and time[j].year>=2020:
                m = margin_values[idx]
                verified_breach = max(verified_breach,observed-m)
                possible_breach = max(possible_breach,upper-m)
            local = max(local,upper)
        if row.year in (2025,2026):
            risk_details.append(dict(policy=row.policy,year=row.year,entry=row.entry,
                                     entry_time=row.entry_time,equity_dd_stress=local,net=row.net))
        cash += row.net
    return dict(mark_dd=low_dd,stress_dd=high_dd,known_margin_excess=verified_breach,
                stress_margin_excess=possible_breach,**largest)


base = d.sort_values("entry").set_index("entry")
assert len(base)==219 and not base.overlap.any()
np.testing.assert_allclose(base.net,base.old_net,atol=1e-7)
variants = {"original":(0,"",0),"q1_m3_net5":(3,"net5",1),"q2_m3_net5":(3,"net5",2)}
orders,results = {},[]
for trade in base.reset_index().itertuples(index=False):
    start = trade.entry
    entry = trade.entry_price
    original = leg_fills[start]
    j = np.arange(start,min(first_end[start],trade.exit)+1)
    for name,(window,threshold,size) in variants.items():
        legs = original.copy()
        observed = j[(j<start+window)&(j+1<=first_end[start])&(j<trade.exit)]
        closes = rc[observed]
        signal = np.array([],dtype=int)
        if size:
            signal = observed[(closes-entry>=1) if threshold=="gross1" else
                ((closes>entry)&(leg(entry,closes-5)>=200*int(threshold[3:])))]
        changed = 0
        fire = -1
        if signal.size:
            fire = signal[0]+1
            for slot,old in enumerate(original[:size]):
                assert old[0]==slot
                if old[1]>fire:
                    price = ro[fire]-5
                    legs[slot] = (slot,fire,price,"early",leg(entry,price))
                    changed += 1
        final = max(q[1] for q in legs)
        assert final<=trade.exit
        net = sum(q[4] for q in legs)
        orders[name,start] = legs
        results.append(dict(policy=name,year=trade.year,entry=start,entry_time=trade.entry_time,
             entry_price=entry,exit=final,net=net,original_net=trade.net,exit_year=trade.exit_year,
             early_lots=changed,early_min=fire-start if changed else np.nan))
results = pd.DataFrame(results)
results.to_csv(out/"all_trade_replays.csv",index=False)
paths = {k:x.sort_values("entry") for k,x in results.groupby("policy")}
assert len(results)==len(variants)*len(base)


def mark_path(row):
    legs = orders[row.policy,row.entry]
    if not row.early_lots:
        return marks["original",row.entry]
    path = []
    entry = row.entry_price
    for j in range(row.entry,row.exit+1):
        gone = sum(q[4] for q in legs if q[1]<j)
        before = [q for q in legs if q[1]>=j]
        opened = [q for q in before if q[1]==j and q[3] in
                  ("early","short_ma","wick_close","prior_low_close","gap")]
        settled = gone+sum(q[4] for q in opened)
        active = len(before)-len(opened)
        opening = settled+active*leg(entry,ro[j]-5)
        high,low = (settled+active*leg(entry,x-5) for x in (rh[j],rl[j]))
        ended = [q for q in before if q[1]==j]
        closing = gone+sum(q[4] for q in ended)+(len(before)-len(ended))*leg(entry,rc[j]-5)
        path.append((j,opening,closing,high,low))
    return path


one,two = "q1_m3_net5","q2_m3_net5"
configs = {f"points_{n}":("points",n) for n in (10,20,40,80)}
configs.update({f"fraction_{n}":("fraction",n/100) for n in (25,50,75)})
configs.update({f"weak_{n}":("weak",n) for n in (10,20,40)})
added_paths = []
for row in paths[one].itertuples(index=False):
    for name,(method,threshold) in configs.items():
        legs = orders[one,row.entry].copy()
        tail_fire = -1
        trigger = -1
        giveback = np.nan
        peak_at_signal = np.nan
        if row.early_lots:
            first,tail = legs
            opening,original_exit = first[1],tail[1]
            peak = max(row.entry_price,rc[opening-1])
            falling = 0
            for j in range(opening,original_exit-1):
                fire = j+1
                if continuous[fire]!=continuous[opening]:
                    break
                peak = max(peak,rc[j])
                falling = falling+1 if rc[j]<rc[j-1] else 0
                retrace = peak-rc[j]
                required = threshold*(peak-row.entry_price) if method=="fraction" else threshold
                if retrace>=required and retrace>0 and (method!="weak" or falling>=2):
                    price = ro[fire]-5
                    legs[1] = (1,fire,price,"early",leg(row.entry_price,price))
                    tail_fire,trigger = fire,j
                    giveback,peak_at_signal = retrace,peak
                    break
        orders[name,row.entry] = legs
        final = max(q[1] for q in legs)
        assert final<=row.exit
        added_paths.append(dict(policy=name,year=row.year,entry=row.entry,entry_time=row.entry_time,
            entry_price=row.entry_price,exit=final,net=sum(q[4] for q in legs),
            original_net=row.original_net,exit_year=row.exit_year,early_lots=row.early_lots+int(tail_fire>=0),
            early_min=row.early_min,tail_exited=tail_fire>=0,tail_exit_min=tail_fire-row.entry if tail_fire>=0 else np.nan,
            tail_signal_time=time[trigger] if trigger>=0 else pd.NaT,tail_giveback=giveback,peak_close=peak_at_signal))
results = pd.concat([results,pd.DataFrame(added_paths)],ignore_index=True)
results["tail_exited"] = results.tail_exited.eq(True)
results.to_csv(out/"trade_replays.csv",index=False)
paths = {k:g.sort_values("entry") for k,g in results.groupby("policy")}
ref = pd.read_csv(source/"hammer60_route/annual.csv")
ref_orig = ref.query("method=='original'").set_index("year")
triggered = paths[one].query("early_lots>0").entry
assert len(triggered)==19
actions = [one,*configs]
matrix = results.pivot(index="entry",columns="policy",values="net").sort_index()
annual,training,risk_details,picked = [],[],[],[]
for y,r in ref_orig.iterrows():
    hist = base[(base.year<y)&(base.exit_year<y)&base.index.isin(triggered)]
    main,guarded = one,"original"
    tested = matrix.loc[hist.index]
    best,best_guarded = 0.,0.
    if len(hist)>=6:
        mid = len(hist)//2
        for action in actions:
            diff = tested[action]-tested.original
            increment = (tested[action]-tested[one]).sum()
            first_half,last_half = diff.iloc[:mid].sum(),diff.iloc[mid:].sum()
            training.append(dict(year=y,policy=action,n=len(hist),gain_vs_one=increment,
                                 gain_vs_original=diff.sum(),first_half=first_half,last_half=last_half))
            if increment>best:
                best,main = increment,action
            if min(first_half,last_half)>0 and diff.sum()>best_guarded:
                best_guarded,guarded = diff.sum(),action
    for mode,policy in (("original","original"),("fixed_two",two),("fixed_one",one),
                        ("tail_walk",main),("guarded_walk",guarded)):
        g = paths[policy][paths[policy].year.eq(y)]
        s,bounds = stats(g),risk(g)
        assert len(g)==r.n
        if mode in ("original","fixed_one","fixed_two"):
            old = ref[(ref.year==y)&(ref.method==mode)].iloc[0]
            np.testing.assert_allclose([s["net"],s["closed_dd"],bounds["stress_dd"]],
                                       [old.net,old.closed_dd,old.stress_dd],atol=1e-7)
        wins = base[base.year.eq(y)&base.net.gt(0)].net
        new = g.set_index("entry").net.reindex(wins.index)
        missed = (wins-new.clip(lower=0)).clip(lower=0).sum()
        status = ("no_trade" if not len(g) else "unknown" if y<2020 else
                  "exceeded" if bounds["known_margin_excess"]>0 else
                  "inconclusive" if bounds["stress_margin_excess"]>0 else "within")
        annual.append(dict(year=y,method=mode,policy=policy,history_n=len(hist),
            tail_exits=g.tail_exited.sum(),missed=missed,winner_flips=(new<=0).sum(),
            margin_status=status,**s,**bounds))
        picked.append(g.assign(method=mode))
a = pd.DataFrame(annual)
assert len(a)==135
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
picked = pd.concat(picked)
picked.to_csv(out/"selected_trades.csv",index=False)
three = pd.read_csv(source/"hammer60_early/2025_three_selected.csv").entry.unique()
big = base.index[base.entry_time.eq("2026-11-06 09:46:00")]
assert len(three)==3 and len(big)==1
keepers = [*three,*big]
four = results[results.entry.isin(keepers)]
four.to_csv(out/"four_cases_all.csv",index=False)
picked[picked.entry.isin(keepers)].to_csv(out/"four_cases_selected.csv",index=False)
summary = []
for mode,g in picked.groupby("method"):
    for period,x in (("all",g),("ex2026",g[g.year<2026])):
        rows = a[a.method.eq(mode)&(a.year.lt(2026) if period=="ex2026" else True)]
        summary.append(dict(method=mode,period=period,missed=rows.missed.sum(),
                            annual_mdd=rows.stress_dd.max(),**stats(x)))
s = pd.DataFrame(summary)
s.to_csv(out/"summary.csv",index=False)
print(a.query("year>=2025").round(3).to_string(index=False))
print(picked[picked.entry.isin(keepers)][["entry_time","method","policy","net","tail_exit_min"]]
      .round(2).to_string(index=False))
print(four[four.entry.isin(big)][["policy","net","tail_exit_min"]].round(2).to_string(index=False))
print(s.round(3).to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,col,title in zip(axes.flat,["net","pf","stress_dd","missed"],
    ["Net after costs","Profit factor","Minute drawdown upper bound","Original profit lost"]):
    for mode,g in a.groupby("method"):
        ax.plot(g.year,g[col].replace(np.inf,np.nan),label=mode,
                linestyle="--" if mode=="tail_walk" else "-")
    ax.set_title(title)
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig,ax = plt.subplots(figsize=(12,5),layout="constrained")
g = picked[picked.entry.isin(keepers)].pivot(index="entry_time",columns="method",values="net")
g.div(1000).plot.bar(ax=ax)
ax.set_title("Three short rebounds and the November 2026 runner")
ax.set_ylabel("NTD thousands")
fig.savefig(out/"four_cases.png",dpi=150)



