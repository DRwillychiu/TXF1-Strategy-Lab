from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd



root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "reclaim_filter"
out.mkdir(exist_ok=True)
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True)
raw.columns = raw.columns.str.strip(" <>")
times = pd.DatetimeIndex(pd.to_datetime(raw.Date + " " + raw.Time, format="mixed"))
o, h, l, c = (raw[col].to_numpy(float) for col in ["Open", "High", "Low", "Close"])
base = pd.read_csv(docs/"reclaim_price/annual.csv").query("method == 'pullback_limit'")
all_events = pd.read_csv(docs/"entry_execution/events.csv", usecols=["i","year","method"]).query("method == 'limit'")
assert len(all_events)==273535 and all_events.i.is_unique
events = pd.read_csv(docs/"reclaim_price/fills.csv").query("method == 'pullback_limit' and booked").copy()
assert len(events)==86 and events.i.isin(all_events.i).all()
events = events.sort_values(["minute","entry_i"]).reset_index(drop=True)
i = events.i.to_numpy()
p, r, en, ex = (events[k].to_numpy() for k in ["pullback_i","reclaim_i","entry_i","exit_i"])
assert np.all((i < p) & (p < r) & (r+1 == en) & (en <= ex))
np.testing.assert_array_equal(times[i].year, events.year)
features = pd.read_csv(docs/"true_false_v2/events.csv",
    usecols=["i","volume","close_pos","amplitude","support"]).set_index("i").loc[i].reset_index(drop=True)
events = pd.concat([events, features], axis=1)
original_stop = np.floor(l[i])-1
reclaim_range = h[r]-l[r]
events["reclaim_close_pos"] = np.divide(c[r]-l[r],reclaim_range,
    out=np.full(len(r),np.nan),where=reclaim_range>0)
events["reclaim_range"] = reclaim_range
events["reclaim_buffer"] = c[r]-original_stop
events["reclaim_speed"] = (c[r]-l[p])/(r-p)
events["pullback_depth"] = original_stop-l[p]
events["planned_risk"] = c[i]-original_stop
volume = raw.TotalVolume.to_numpy()
median_volume = np.median(np.lib.stride_tricks.sliding_window_view(volume,14)[r-14],axis=1)
events["reclaim_volume"] = np.divide(volume[r],median_volume,
    out=np.full(len(r),np.nan),where=median_volume>0)
events["exit_year"] = times[ex].year
fields = list(features.columns)+["reclaim_close_pos","reclaim_range","reclaim_buffer","reclaim_speed",
                                "pullback_depth","planned_risk","reclaim_volume"]
events["outcome"] = np.select([events.net.gt(0),events.first_stop],
                              ["winner","first_stop"],default="other")
changes, rules = [], []
events["skip"] = False
for minute in (2,3,5):
    scope = events.minute.eq(minute)
    for rule in base[base.minute.eq(minute)].itertuples(index=False):
        year = rule.year
        hist = events[scope & events.year.lt(year) & events.exit_year.lt(year)]
        cur = events[scope & events.year.eq(year)]
        best_gain, field, side, cut = 0., "", "", np.nan
        if len(hist)>=12:
            for name in fields:
                values = hist[name]
                for threshold in np.unique(values.dropna().quantile([.25,.5,.75])):
                    for direction, remove in (("le",values<=threshold),("ge",values>=threshold)):
                        sample = hist[remove]
                        avoided = -sample.net.clip(upper=0).sum()
                        missed = sample.net.clip(lower=0).sum()
                        gain = avoided-missed
                        if (sample.first_stop.sum()>=3 and remove.sum()*2<=len(hist)
                                and missed<=avoided*.5 and gain>best_gain):
                            best_gain, field, side, cut = gain, name, direction, threshold
        if field:
            selection = cur[field]<=cut if side=="le" else cur[field]>=cut
            events.loc[cur.index[selection],"skip"] = True
        rules.append(dict(minute=minute, year=year, train=len(hist), field=field,
                          side=side, cut=cut, train_gain=best_gain))
        skipped = events.loc[cur.index,"skip"]
        kept = cur[~skipped]
        removed = cur[skipped]
        cash = kept.net.to_numpy()
        equity = np.r_[0.,cash.cumsum()]
        dd = (np.maximum.accumulate(equity)-equity).max()
        original = np.r_[0.,cur.net.to_numpy().cumsum()]
        np.testing.assert_allclose([len(cur),cur.net.sum(),(np.maximum.accumulate(original)-original).max()],
                                   [rule.booked,rule.net,rule.dd])
        avoided = -removed.net.clip(upper=0).sum()
        missed = removed.net.clip(lower=0).sum()
        np.testing.assert_allclose(cash.sum()-cur.net.sum(),avoided-missed,atol=1e-8)
        changes.append(dict(minute=minute,year=year,candidates=rule.candidates,baseline_fills=len(cur),
            fills=len(kept),skipped=len(removed),no_trade=rule.candidates-len(kept),
            first_stops_avoided=removed.first_stop.sum(),winners_missed=removed.net.gt(0).sum(),
            losses_avoided=avoided,profits_missed=missed,baseline_net=cur.net.sum(),net=cash.sum(),
            baseline_dd=rule.dd,dd=dd))

a = pd.DataFrame(changes).merge(pd.DataFrame(rules),on=["minute","year"],validate="one_to_one")
a.to_csv(out/"annual.csv",index=False)
events.to_csv(out/"trades.csv",index=False)
counts = events.groupby(["minute","outcome"]).agg(n=("net","size"),net=("net","sum"))
counts.to_csv(out/"loss_groups.csv")
diagnosis = events.groupby(["minute","outcome"])[fields].agg(
    ["count",lambda v:v.quantile(.25),"median",lambda v:v.quantile(.75)])
diagnosis.columns = [f"{x}_{dict(count='n',median='median').get(y, 'p25' if y=='<lambda_0>' else 'p75')}"
                     for x,y in diagnosis.columns]
diagnosis.to_csv(out/"features.csv")
print(counts.to_string())
print(events.groupby("outcome")[fields].median().round(3).to_string())
test = a.query("year >= 2003")
stats = []
for period, subset in (("2003-2026",test),("2003-2025",test.query("year < 2026")),
                       ("2025-2026",test.query("year >= 2025"))):
    s = subset.groupby("minute").agg(fills=("fills","sum"),skipped=("skipped","sum"),
        avoided=("losses_avoided","sum"),missed=("profits_missed","sum"),
        baseline=("baseline_net","sum"),net=("net","sum"),base_dd=("baseline_dd","max"),dd=("dd","max"))
    s["period"] = period
    stats.append(s)
    print(s.round(2).to_string())
pd.concat(stats).to_csv(out/"summary.csv")
print(a.query("year >= 2025").to_string(index=False))
fig, axes = plt.subplots(3,3,figsize=(14,8),sharex=True,layout="constrained")
for col, minute in enumerate((2,3,5)):
    f = test[test.minute.eq(minute)]
    for row, (title,cols) in enumerate([("Avoided losses and missed profits",("losses_avoided","profits_missed")),
            ("Net after costs",("baseline_net","net")),("Closed drawdown",("baseline_dd","dd"))]):
        ax = axes[row,col]
        for name in cols:
            ax.plot(f.year,f[name]/1000,label=name.replace("_"," "))
        ax.set_title(f"Minute {minute} | {title}")
        ax.grid(alpha=.2)
        if col==0:
            ax.set_ylabel("NTD thousands")
            ax.legend()
fig.savefig(out/"annual.png",dpi=150)
fig, axes = plt.subplots(2,3,figsize=(12,7),layout="constrained")
for ax, field in zip(axes.flat,["reclaim_close_pos","reclaim_volume","reclaim_range",
                               "reclaim_speed","planned_risk","support"]):
    ax.boxplot([events.loc[events.outcome.eq(x),field].dropna() for x in ("winner","first_stop")])
    ax.set_xticks([1,2],["Winner","First stop"])
    ax.set_title(field.replace("_"," ").capitalize())
fig.savefig(out/"features.png",dpi=150)

