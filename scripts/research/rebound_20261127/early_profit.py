from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "early_profit"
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
thresholds = ("gross1","net0","net2","net5","net10")


def leg_net(entry, price):
    return 200*(price-entry-.35-(entry+price)*.00002)


def baseline_legs(k,row):
    en, price, line = row.entry_i,row.fill_price,row.stop_price
    limit = line+row.planned_risk
    assert price==min(o[en],limit) and l[en]<limit and o[en]>=line
    last_bar = end[k]
    stops = l[en:last_bar+1]<=line
    legs = []
    for divisor in (4,2):
        target = np.ceil(price+drop[k]/divisor)
        crosses = h[en:last_bar+1]>target
        if o[en]>=limit:
            crosses[0] = False
        hits = np.flatnonzero(crosses|stops)
        if hits.size:
            j = int(hits[0])
            exit_bar = en+j
            filled = min(o[exit_bar],line)-5 if stops[j] else target
        elif last_bar==i[k]+60:
            exit_bar,filled = last_bar,c[last_bar]-5
        else:
            exit_bar,filled = last_bar+1,o[last_bar+1]-5
        legs.append((exit_bar,filled,target))
    return legs


rows = []
for k,row in zip(idx,trades.itertuples(index=False)):
    legs = baseline_legs(k,row)
    net = sum(leg_net(row.fill_price,price) for _,price,_ in legs)
    final = max(bar for bar,_,_ in legs)
    np.testing.assert_allclose(net,row.net,atol=1e-8)
    assert final==row.exit_i
    rows.append((row.i,row.year,row.entry_i,"B",net,final,0,0))
    for minute in (1,2,3):
        decision, scheduled = row.entry_i+minute,row.entry_i+minute+1
        for lots in (1,2):
            for threshold in thresholds:
                updated = legs.copy()
                eligible = scheduled<=end[k] and any(bar>=scheduled for bar,_,_ in legs[:lots])
                changed = 0
                signal = False
                if eligible:
                    mark = c[decision]
                    signal = (mark-row.fill_price>=1 if threshold=="gross1" else
                              mark>row.fill_price and leg_net(row.fill_price,mark-5)>=200*int(threshold[3:]))
                    if signal:
                        for j,(bar,price,target) in enumerate(legs[:lots]):
                            if bar<scheduled or o[scheduled]<=row.stop_price or o[scheduled]>target:
                                continue
                            updated[j] = (scheduled,o[scheduled]-5,target)
                            changed += 1
                alt_net = sum(leg_net(row.fill_price,price) for _,price,_ in updated)
                alt_final = max(bar for bar,_,_ in updated)
                assert alt_final<=final
                rows.append((row.i,row.year,row.entry_i,f"m{minute}_q{lots}_{threshold}",
                             alt_net,alt_final,int(signal),changed))
d = pd.DataFrame(rows,columns=["i","year","entry_i","rule","net","exit","signal","early_lots"])
assert len(d)==39*(1+6*len(thresholds))
d.to_csv(out/"variants.csv",index=False)
paths = {name:g.set_index("i").loc[trades.i] for name,g in d.groupby("rule",sort=False)}
latest = times[paths["B"].exit.to_numpy()].year
years = trades.year.to_numpy()
annual, training, picked = [], [], []
groups = {f"m{m}_q{q}":[n for n in paths if n.startswith(f"m{m}_q{q}_")]
          for m in (1,2,3) for q in (1,2)}
groups = {"B":[],**groups,"walk_best":[n for n in paths if n!="B"]}
for y,refrow in ref.iterrows():
    hist = (years<y)&(latest<y)
    mask = years==y
    totals = {name:g.net.to_numpy()[hist].sum() for name,g in paths.items()}
    for name,total in totals.items():
        training.append(dict(year=y,rule=name,n=hist.sum(),train_net=total))
    for mode, options in groups.items():
        selected = max(["B",*options],key=totals.get) if hist.sum()>=12 else "B"
        run = paths[selected][mask].sort_values("exit",kind="stable")
        assert len(run)==refrow.fills
        cash = run.net.to_numpy()
        equity = np.r_[0.,cash.cumsum()]
        dd = (np.maximum.accumulate(equity)-equity).max()
        if mode=="B":
            np.testing.assert_allclose([cash.sum(),dd],[refrow.net,refrow.dd])
        annual.append(dict(year=y,method=mode,selected=selected,candidates=refrow.candidates,
            fills=len(cash),unfilled=refrow.candidates-len(cash),signals=run.signal.sum(),
            early_lots=run.early_lots.sum(),changed_trades=run.early_lots.gt(0).sum(),
            net=cash.sum(),dd=dd))
        picked.append(run.assign(method=mode))
a = pd.DataFrame(annual)
assert len(a)==27*8
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
pd.concat(picked).to_csv(out/"selected_trades.csv")
test = a.query("year>=2003")
summary = []
for period,part in (("2003-2026",test),("2003-2025",test.query("year<2026"))):
    s = part.groupby("method").agg(fills=("fills","sum"),changed=("changed_trades","sum"),
        net=("net","sum"),dd=("dd","max"),positive=("net",lambda x:(x>0).sum()))
    s["period"] = period
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(test.query("year>=2025")[["year","method","selected","early_lots","net","dd"]].round(2).to_string(index=False))
print(d.query("year==2025 and early_lots>0")[["i","rule","net","early_lots"]].round(2).to_string(index=False))
fig, axes = plt.subplots(2,2,figsize=(14,8),sharex=True,layout="constrained")
for row,metric in enumerate(("net","dd")):
    for col,qty in enumerate((1,2)):
        ax = axes[row,col]
        visible = ["B","walk_best",*[f"m{k}_q{qty}" for k in (1,2,3)]]
        for label,g in test[test.method.isin(visible)].groupby("method"):
            ax.plot(g.year,g[metric]/1000,label=label.replace("_"," "),
                    linestyle="--" if label=="walk_best" else "-")
        what = "Net after costs" if metric=="net" else "Annual closed drawdown"
        ax.set_title(f"{what} | Early exit {qty} lot")
        ax.set_ylabel("NTD thousands")
        ax.grid(alpha=.2)
        if row==0:
            ax.legend(ncol=2)
fig.savefig(out/"annual.png",dpi=150)

