from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "reclaim3_exit"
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
drop = np.lib.stride_tricks.sliding_window_view(h, 14)[i - 14].max(axis=1) - l[i]
trades = pd.read_csv(docs/"reclaim3/trades.csv").sort_values("entry_i").reset_index(drop=True)
ref = pd.read_csv(docs/"reclaim3/annual.csv").query("method == 'original'").set_index("year")
idx = np.searchsorted(i,trades.i)
np.testing.assert_array_equal(i[idx],trades.i)
assert len(trades)==39 and ref.candidates.sum()==len(i)
specs = {"B":(1.,1.,60)}
specs.update({f"target_{p:g}":(p,1.,60) for p in (.25,.5,.75)})
specs.update({f"stop_{p:g}":(1.,p,60) for p in (.5,1.5,2.,3.)})
specs.update({f"timeout_{n}":(1.,1.,n) for n in (2,5,10,20)})


def cash(entry, prices):
    return 200*sum(p-entry-.35-(entry+p)*.00002 for p in prices)


def simulate(k, row, settings):
    target_factor, stop_factor, duration = settings
    entry, en = row.fill_price, row.entry_i
    limit = row.stop_price+row.planned_risk
    assert o[en]>=row.stop_price and l[en]<limit and entry==min(o[en],limit)
    open_fill = o[en]<limit
    targets = np.ceil(entry+drop[k]*target_factor/np.array([4,2]))
    if target_factor<1 and targets[0]==targets[1]:
        targets = np.ceil(entry+drop[k]/np.array([4,2]))
    protective = (row.stop_price if stop_factor==1 else
                  min(entry-1,np.floor(entry-stop_factor*(entry-row.stop_price))))
    deadline = min(i[k]+60,en+duration-1)
    last_bar = min(end[k],deadline)
    stopped = l[en:last_bar+1]<=protective
    legs = []
    for target in targets:
        hits = h[en:last_bar+1]>target
        if not open_fill:
            hits[0] = False
        matches = np.flatnonzero(stopped|hits)
        if matches.size:
            j = matches[0]
            if stopped[j]:
                legs.append((en+j,min(o[en+j],protective)-5,"stop"))
            else:
                legs.append((en+j,target,"target"))
        elif last_bar==deadline:
            legs.append((last_bar,c[last_bar]-5,"timeout"))
        else:
            legs.append((last_bar+1,o[last_bar+1]-5,"gap"))
    return (cash(entry,[leg[1] for leg in legs]),max(leg[0] for leg in legs),
            legs[0][2],legs[1][2],targets[0],targets[1],protective)


paths = {}
for name, settings in specs.items():
    paths[name] = pd.DataFrame([simulate(k,row,settings)
        for k,row in zip(idx,trades.itertuples(index=False))],
        columns=["net","exit","first","tail","tp1","tp2","stop"])
baseline = paths["B"]
np.testing.assert_allclose(baseline.net,trades.net,atol=1e-8)
np.testing.assert_array_equal(baseline.exit,trades.exit_i)
np.testing.assert_array_equal(baseline["first"].eq("stop"),trades.first_stop)
np.testing.assert_array_equal(baseline["first"].eq("target"),trades.tp1)
np.testing.assert_array_equal(baseline["tail"].eq("target"),trades.tp2)
latest = times[np.maximum.reduce([x.exit.to_numpy() for x in paths.values()])].year.to_numpy()
years = trades.year.to_numpy()
chosen = baseline.copy()
training, choice = [], {}
for y in ref.index:
    hist = (years<y)&(latest<y)
    scores = {name:x.net[hist].sum() for name,x in paths.items()}
    choice[y] = max(scores,key=scores.get) if hist.sum()>=12 else "B"
    chosen.loc[years==y] = paths[choice[y]].loc[years==y]
    for name,value in scores.items():
        training.append(dict(year=y,rule=name,n=hist.sum(),train_net=value,selected=name==choice[y]))

annual = []
for mode, frame in (("B",baseline),("walk_exit",chosen)):
    take = np.zeros(len(trades),dtype=bool)
    blocked = -1
    for k,en in enumerate(trades.entry_i):
        if en>blocked:
            take[k] = True
            blocked = frame.exit.iloc[k]
    for y,row in ref.iterrows():
        mask = years==y
        fixed = frame[mask].sort_values("exit",kind="stable")
        actual = frame[mask&take].sort_values("exit",kind="stable")
        eq = np.r_[0.,fixed.net.to_numpy().cumsum()]
        dd = (np.maximum.accumulate(eq)-eq).max()
        equity = np.r_[0.,actual.net.to_numpy().cumsum()]
        actual_dd = (np.maximum.accumulate(equity)-equity).max()
        if mode=="B":
            np.testing.assert_allclose([len(fixed),fixed.net.sum(),dd],[row.fills,row.net,row.dd])
        annual.append(dict(year=y,method=mode,rule=choice[y] if mode=="walk_exit" else "B",
            candidates=row.candidates,fills=len(fixed),unfilled=row.candidates-len(fixed),
            overlap_skipped=len(fixed)-len(actual),net=fixed.net.sum(),dd=dd,
            nonoverlap_net=actual.net.sum(),nonoverlap_dd=actual_dd,
            stop1=fixed["first"].eq("stop").sum(),tp1=fixed["first"].eq("target").sum(),
            tp2=fixed["tail"].eq("target").sum()))
a = pd.DataFrame(annual)
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
results = pd.concat([pd.concat([trades[["i","year","entry_i","fill_price"]],result],axis=1)
                   .assign(rule=name) for name,result in paths.items()])
results.to_csv(out/"variants.csv",index=False)

recent, bars_out = [], []
fig, axes = plt.subplots(1,3,figsize=(14,4),layout="constrained")
for ax, k in zip(axes,np.flatnonzero(years==2025)):
    row = trades.iloc[k]
    entry, en, final = row.fill_price,int(row.entry_i),end[idx[k]]
    first_stop = int(baseline.exit.iloc[k])
    assert baseline["first"].iloc[k]=="stop" and baseline["tail"].iloc[k]=="stop"
    follow = np.arange(en+1,final+1)
    peak = follow[np.argmax(h[follow])]
    trough = follow[np.argmin(l[follow])]
    close_best = follow[np.argmax(c[follow])]
    before_stop = follow[follow<first_stop]
    close_upper = cash(entry,[c[close_best]-5]*2)
    upper_pre = (max(cash(entry,[c[j]-5]*2) for j in before_stop) if len(before_stop) else np.nan)
    tp1, tp2 = baseline.loc[k,["tp1","tp2"]]
    relative = np.arange(final-en+1)
    for j in range(en,final+1):
        bars_out.append(dict(i=row.i,time=times[j],minute=j-en,open=o[j]-entry,high=h[j]-entry,
                             low=l[j]-entry,close=c[j]-entry))
    recent.append(dict(i=row.i,entry_time=times[en],entry=entry,stop_pts=row.stop_price-entry,
        fill_bar_low=l[en]-entry,fill_bar_high=h[en]-entry,stop_min=first_stop-en,
        stop_bar_tp1_cross=h[first_stop]>tp1,stop_bar_tp2_cross=h[first_stop]>tp2,
        stop_bar_order_unknown=(row.stop_price<o[first_stop]<=tp1 and h[first_stop]>tp1 and
            (first_stop>en or o[en]<row.stop_price+row.planned_risk)),
        peak_min=peak-en,peak_pts=h[peak]-entry,trough_min=trough-en,trough_pts=l[trough]-entry,
        draw_before_peak=min(0,l[en+1:peak].min()-entry) if peak>en+1 else np.nan,
        best_close_min=close_best-en,best_close_pts=c[close_best]-entry,best_close_net=close_upper,
        best_close_before_original_stop_net=upper_pre,orig_tp1_pts=tp1-entry,orig_tp2_pts=tp2-entry,
        original_net=row.net,selected=choice[2025],selected_net=chosen.net.iloc[k],
        best_tested_exit_net=max(x.net.iloc[k] for x in paths.values())))
    ax.fill_between(relative,l[en:final+1]-entry,h[en:final+1]-entry,alpha=.2,color="#4d8fbb")
    ax.plot(relative,c[en:final+1]-entry,color="#335f4b",label="Close")
    ax.axhline(0,color="black",linewidth=.8)
    ax.axhline(row.stop_price-entry,color="#9f4741",linestyle="--",label="Original stop")
    ax.axhline(tp1-entry,color="#517458",linestyle=":",label="Original TP1")
    ax.axvline(first_stop-en,color="#9f4741",alpha=.6)
    ax.set_title(str(times[en])[:16])
    ax.set_xlabel("Minutes after entry")
axes[0].set_ylabel("Points from fill")
axes[0].legend(fontsize=8)
fig.savefig(out/"paths_2025.png",dpi=150)
d = pd.DataFrame(recent)
d.to_csv(out/"paths_2025.csv",index=False)
pd.DataFrame(bars_out).to_csv(out/"bars_2025.csv",index=False)
fig, axes = plt.subplots(2,1,figsize=(10,6),sharex=True,layout="constrained")
for ax,metric in zip(axes,("net","dd")):
    for label,part in a.query("year >= 2003").groupby("method"):
        ax.plot(part.year,part[metric]/1000,label=label)
    ax.set_ylabel("NTD thousands")
    ax.set_title("Net after costs" if metric=="net" else "Annual closed drawdown")
    ax.grid(alpha=.2)
axes[0].legend()
fig.savefig(out/"annual.png",dpi=150)
summary = []
for period,part in (("2003-2026",a.query("year>=2003")),("2003-2025",a.query("2003<=year<=2025"))):
    s = part.groupby("method").agg(fills=("fills","sum"),net=("net","sum"),dd=("dd","max"),
        skipped=("overlap_skipped","sum"),positive=("net",lambda v:(v>0).sum()))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(d.round(2).to_string(index=False))
print(a.query("year>=2025").round(2).to_string(index=False))
print(a.query("method=='walk_exit' and year>=2003").groupby("rule").size().to_string())

