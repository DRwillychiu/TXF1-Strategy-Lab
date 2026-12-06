
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
out = root / "docs/research/rebound_20261127/hammer60_route"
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


reference = pd.read_csv(source/"hammer60_early/annual.csv")
base_ref = reference.query("method=='original'").set_index("year")
fixed_ref = reference.query("method=='fixed_diagnostic'").set_index("year")
one,two = "q1_m3_net5","q2_m3_net5"
matrix = results.pivot(index="entry",columns="policy",values="net").loc[base.index]
events = paths[two].query("early_lots>0").copy()
v = raw.TotalVolume.to_numpy(float)
features = []
for row in events.itertuples(index=False):
    decision = row.entry+int(row.early_min)-1
    j = np.arange(row.entry,decision+1)
    preceding = np.arange(row.entry-14,row.entry)
    path = np.r_[row.entry_price,rc[j]]
    change = rc[decision]-row.entry_price
    distance = np.abs(np.diff(path)).sum()
    range_mean = np.mean(rh[preceding]-rl[preceding])
    volume_med = np.median(v[preceding])
    bar_range = rh[decision]-rl[decision]
    features.append(dict(entry=row.entry,year=row.year,exit_year=row.exit_year,
        entry_time=row.entry_time,decision_time=time[decision],early_min=row.early_min,
        speed=change/len(j),move_norm=change/range_mean if range_mean>0 else np.nan,
        close_pos=(rc[decision]-rl[decision])/bar_range if bar_range else np.nan,
        rebound_efficiency=change/distance if distance else np.nan,
        relative_volume=v[decision]/volume_med if volume_med else np.nan,
        adverse_norm=(row.entry_price-rl[j].min())/range_mean if range_mean>0 else np.nan,
        mean_volume_ratio=np.mean(v[j])/volume_med if volume_med else np.nan,
        terminal_net_pts=leg(row.entry_price,rc[decision]-5)/200))
f = pd.DataFrame(features).set_index("entry").sort_index().join(matrix)
f["two_delta"] = f[two]-f.original
f["one_delta"] = f[one]-f.original
f["outcome"] = np.select([f.two_delta.gt(1e-7),f.two_delta.lt(-1e-7)],
                         ["short_rebound","continuation"],default="same")
f.to_csv(out/"decision_events.csv")
columns = ["speed","move_norm","close_pos","rebound_efficiency","relative_volume",
           "adverse_norm","mean_volume_ratio","terminal_net_pts"]
f.groupby("outcome")[columns].agg(["median","count"]).to_csv(out/"feature_comparison.csv")
print(f.groupby("outcome")[columns].median().round(3).to_string())
print("2026 biggest leakage",f.query("year==2026").nsmallest(5,"two_delta")[
    ["entry_time","decision_time","original",one,two,"two_delta",*columns]].round(2).to_string(index=False))
loss_attribution = []
for label,part in (("2000-2024",f[f.year<2025]),("2025",f[f.year==2025]),("2026",f[f.year==2026]),
                   ("ex2026",f[f.year<2026]),("all",f)):
    pnl = part.two_delta
    loss_attribution.append(dict(period=label,n=len(part),gains=pnl.clip(lower=0).sum(),
        leakage=-pnl.clip(upper=0).sum(),net_delta=pnl.sum(),short=(pnl>0).sum(),
        continuation=(pnl<0).sum()))
decomp = pd.DataFrame(loss_attribution)
decomp.to_csv(out/"attribution.csv",index=False)
print(decomp.round(3).to_string(index=False))

annual,training,risk_details,selected_rows = [],[],[],[]
actions = ("original",one,two)


def fit(hist,now,profile,minimum,leaf_min,y):
    action_map = pd.Series("original",index=now.index,dtype=object)
    best,rule = 0.,"original"
    if len(hist)>=minimum:
        pnl = hist[list(actions)].to_numpy()
        delta = pnl-pnl[:,[0]]
        mid = len(hist)//2
        candidates = [("",np.nan,np.ones(len(hist),bool),j,j) for j in (1,2)]
        for feature in columns:
            v = hist[feature]
            for cut in np.unique(v.dropna().quantile([.25,.50,.75])):
                less = v.le(cut).to_numpy()
                if less.sum()<leaf_min or (~less).sum()<leaf_min:
                    continue
                candidates.extend((feature,cut,less,left,right) for left in range(3)
                                  for right in range(3) if left!=right)
        for feature,cut,mask,left,right in candidates:
            net = np.where(mask,delta[:,left],delta[:,right])
            total = net.sum()
            halves = (net[:mid].sum(),net[mid:].sum())
            valid = min(halves)>0
            training.append(dict(year=y,profile=profile,feature=feature,cut=cut,low=actions[left],high=actions[right],
                n=len(hist),gain=total,gain_first=halves[0],gain_last=halves[1],eligible=valid))
            if valid and total>best:
                best = total
                rule = (f"{feature} <= {cut:.8g}: {actions[left]}, else {actions[right]}"
                        if feature else actions[left])
                action_map[:] = np.where(now[feature].le(cut),actions[left],actions[right]) if feature else actions[left]
    return action_map,rule


for y,r in base_ref.iterrows():
    hist = f[(f.year<y)&(f.exit_year<y)]
    now = f[f.year.eq(y)]
    selected_ids = base.index[base.year==y]
    members = [(mode,paths[key].query("year==@y"),mode) for mode,key in
               (("original","original"),("fixed_one",one),("fixed_two",two))]
    for profile,minimum,leaf_min in (("walk",24,8),("small_sample",6,3)):
        action_map,rule = fit(hist,now,profile,minimum,leaf_min,y)
        chosen = action_map.reindex(selected_ids,fill_value="original")
        routed = pd.concat([paths[key][paths[key].entry.isin(chosen.index[chosen==key])]
                           for key in actions]).sort_values("entry")
        members.append((profile,routed,rule))
    for mode,g,rule in members:
        assert len(g)==r.n
        s,rr = stats(g),risk(g)
        compare = r if mode=="original" else fixed_ref.loc[y] if mode=="fixed_two" else None
        if compare is not None:
            np.testing.assert_allclose([s["net"],s["closed_dd"],rr["stress_dd"]],
                                       [compare.net,compare.closed_dd,compare.stress_dd],atol=1e-7)
        old = base[base.year.eq(y)&base.net.gt(0)].net
        current = g.set_index("entry").net.reindex(old.index)
        missed = (old-current.clip(lower=0)).clip(lower=0).sum()
        status = ("no_trade" if not len(g) else "unknown" if y<2020 else
            "exceeded" if rr["known_margin_excess"]>0 else
            "inconclusive" if rr["stress_margin_excess"]>0 else "within")
        annual.append(dict(year=y,method=mode,rule=rule,history_n=len(hist),
            early_one=g.early_lots.eq(1).sum(),early_two=g.early_lots.eq(2).sum(),
            missed=missed,winners_flipped=(current<=0).sum(),margin_status=status,**s,**rr))
        selected_rows.append(g.assign(method=mode))
a = pd.DataFrame(annual)
assert len(a)==135
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
selected = pd.concat(selected_rows)
selected.to_csv(out/"selected_trades.csv",index=False)
summary = []
for mode,g in selected.groupby("method"):
    for period,part in (("all",g),("ex2026",g[g.year<2026])):
        r = a[(a.method==mode)&(a.year.lt(2026) if period=="ex2026" else True)]
        summary.append(dict(period=period,method=mode,missed=r.missed.sum(),
            max_annual_stress_dd=r.stress_dd.max(),**stats(part)))
s = pd.DataFrame(summary)
s.to_csv(out/"summary.csv",index=False)
print(a.query("year>=2025").round(3).to_string(index=False))
print(s.round(3).to_string(index=False))
fig,axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,key,title in zip(axes.flat,["net","pf","stress_dd","missed"],
    ["Net after costs","Profit factor","Minute drawdown upper bound","Original profit lost"]):
    for mode,g in a.groupby("method"):
        ax.plot(g.year,g[key].replace(np.inf,np.nan),label=mode,ls="--" if mode=="walk" else "-")
    ax.set_title(title)
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
g = f[f.year.eq(2026)].sort_values("two_delta")
fig,ax = plt.subplots(figsize=(11,4),layout="constrained")
g.set_index(g.entry_time.dt.strftime("%m/%d %H:%M"))[["original",one,two]].div(1000).plot.bar(ax=ax)
ax.set_ylabel("NTD thousands")
ax.set_title("2026 trades reaching the early exit threshold")
fig.savefig(out/"2026_trades.png",dpi=150)



