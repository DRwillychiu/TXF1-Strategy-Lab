
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
out = root / "docs/research/rebound_20261127/hammer_minute"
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
fixed = pd.read_csv(source/"hammer/trades.csv").query(
    "(minutes==45 and variant=='color_up') or (minutes==60 and variant=='color_down')")
margin = pd.read_csv(source/"data/processed/tx_margin_history.csv")
margin["at"] = pd.to_datetime(margin.effective,format="%Y-%m-%d",errors="coerce")+pd.Timedelta(hours=13,minutes=46)
margin = margin.dropna(subset=["at","init_after"]).sort_values("at").drop_duplicates("at",keep="last")
raw_values = [raw[k].to_numpy(float) for k in ("Open","High","Low","Close")]
ro,rh,rl,rc = raw_values
trades,marks = [],{}


def leg(entry,exit_price):
    return 200*(exit_price-entry-.35-(entry+exit_price)*.00002)


for minutes,g in fixed.groupby("minutes"):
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
        if x.entry<=last_fill:
            raise AssertionError("Fixed entry overlaps finer replay")
        entry = o[en]+5
        upper = min(o[en-1],c[en-1])
        init = np.floor(upper-(upper-l[en-1])/3)
        assert np.isclose(entry-init,x.risk_pts)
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
                if moved and rl[j]<=stop:
                    for slot in (0,1):
                        if active[slot]:
                            close_leg(slot,j,min(ro[j],stop)-5,"moved_stop")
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
            if second and pending not in ("wick_close","prior_low_close") and l[bar]<=init<c[bar]:
                stop,moved = l[bar],True
        if any(active):
            final = min(stop_at[en]+1,len(k)-1)
            j = starts[final] if final>stop_at[en] else ends[final]
            price = (ro[j] if final>stop_at[en] else rc[j])-5
            for slot in (0,1):
                if active[slot]:
                    close_leg(slot,j,price,"gap")
        legs.sort()
        last_fill = max(q[1] for q in legs)
        net = sum(q[4] for q in legs)
        path.append((last_fill,net,net,net,net))
        marks[minutes,x.entry] = path
        a,b = legs
        trades.append(dict(minutes=minutes,year=x.year,entry=x.entry,entry_time=time[x.entry],
            entry_price=entry,exit=last_fill,exit_year=time[last_fill].year,net=net,old_net=x.net,
            first_time=time[a[1]],first_reason=a[3],first_net=a[4],
            tail_time=time[b[1]],tail_reason=b[3],tail_net=b[4]))
d = pd.DataFrame(trades)
assert len(d)==len(fixed)
d.to_csv(out/"trades.csv",index=False)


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
        for j,op,close,hi,lo in marks[row.minutes,row.entry]:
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
            risk_details.append(dict(minutes=row.minutes,year=row.year,entry=row.entry,
                                     entry_time=row.entry_time,equity_dd_stress=local,net=row.net))
        cash += row.net
    return dict(mark_dd=low_dd,stress_dd=high_dd,known_margin_excess=verified_breach,
                stress_margin_excess=possible_breach,**largest)


annual, risk_details, selected, ranked = [],[],[],[]
rank_busy = -1
for y in range(2000,2027):
    hist = d[(d.year<y)&(d.exit_year<y)]
    choices, ranks = [],[]
    for m,g in hist.groupby("minutes"):
        s = stats(g)
        if s["n"]>=30:
            ranks.append((s["net"],m))
        if s["n"]>=30 and s["net"]>0 and s["win"]>=.5 and s["pf"]>=1.5:
            choices.append((s["net"],m))
    best = max(choices)[1] if choices else 0
    rank = max(ranks)[1] if ranks else 0
    for mode,m in (("45_up",45),("60_down",60),("walk",best),("forced_rank",rank)):
        g = d[d.year.eq(y)&d.minutes.eq(m)].sort_values("entry")
        if mode=="forced_rank":
            keep = []
            for trade in g.itertuples():
                if trade.entry>rank_busy:
                    keep.append(trade.Index)
                    rank_busy = trade.exit
            g = g.loc[keep]
            ranked.append(g)
        row = dict(year=y,method=mode,selected=m,**stats(g),**risk(g))
        annual.append(row)
        if mode=="walk":
            selected.append(g)
a = pd.DataFrame(annual)
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(risk_details).drop_duplicates().to_csv(out/"recent_risk.csv",index=False)
d[d.year>=2025].groupby(["minutes","year","first_reason","tail_reason"]).net.agg(
    trades="size",net="sum",gross_loss=lambda s:s[s<0].sum()).to_csv(out/"recent_reasons.csv")
ranked_rows = pd.concat(ranked)
summary = []
for label,g in (("all",d),("ex2026",d[d.year<2026]),("walk",pd.concat(selected)),
                ("forced_rank",ranked_rows),("forced_rank_ex2026",ranked_rows[ranked_rows.year<2026])):
    if "rank" in label:
        s = stats(g.sort_values("entry"))
        print(label,s)
        summary.append(dict(period=label,minutes="mixed",**s))
        continue
    for m,r in g.groupby("minutes"):
        s = stats(r.sort_values("entry"))
        summary.append(dict(period=label,minutes=m,**s))
        print(label,m,s)
pd.DataFrame(summary).to_csv(out/"summary.csv",index=False)
print(a.query("year>=2025").round(3).to_string(index=False))
print(a.query("method=='walk' and selected>0").round(3).to_string(index=False))
fig,axes = plt.subplots(2,1,figsize=(11,6),sharex=True,layout="constrained")
for ax,metric in zip(axes,("net","stress_dd")):
    for label,g in a.groupby("method"):
        ax.plot(g.year,g[metric]/1000,label=label)
    ax.set_ylabel("NTD thousands")
    ax.set_title("Net after costs" if metric=="net" else "Minute OHLC stress drawdown")
axes[0].legend()
fig.savefig(out/"annual.png",dpi=150)



