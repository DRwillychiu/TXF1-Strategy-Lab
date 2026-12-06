from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "reclaim_reprice"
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


def schedule(filled, enter, exit_bar, added):
    booked = np.zeros(len(i), dtype=bool)
    blocked = -1
    indexes = np.flatnonzero(filled)
    ordered = indexes[np.lexsort((indexes, added[indexes], enter[indexes]))]
    for k in ordered:
        if enter[k] > blocked:
            booked[k] = True
            blocked = exit_bar[k]
    return booked


reference = pd.read_csv(docs / "confirm_price/annual.csv").query("method == 'original_limit'")
retest_ref = pd.read_csv(docs / "stop_retest/annual.csv")
reclaim_ref = pd.read_csv(docs / "reclaim_walk/annual.csv").query("method == 'reclaim_walk'")
diagnostic = []
training = []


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


for minute in (2, 3, 5):
    ref = reference[reference.minute.eq(minute)].set_index("year")
    previous = reclaim_ref[reclaim_ref.minute.eq(minute)].set_index("year")
    earlier = retest_ref.query("minute == @minute and method == 'retest_walk'").set_index("year")
    confirm = i + minute
    safe = np.minimum(confirm, len(raw)-1)
    height = h[i]-l[i]
    recovery = np.divide(c[safe]-l[i], height, out=np.full(len(i), np.nan), where=height>0)
    allowed = confirm+1 <= end
    for step in range(1, minute+1):
        allowed &= l[np.minimum(i+step, len(raw)-1)] >= l[i]
    allowed &= recovery >= ref.cut.reindex(year).to_numpy()
    limit = stop + earlier.depth.reindex(year).to_numpy()
    protective = limit - (c[i]-stop)
    pullback_wait = earlier.wait.reindex(year).to_numpy()
    pullback = np.full(len(i), -1)
    for step in range(1, int(np.nanmax(pullback_wait))+1):
        observed = confirm+step
        hit = (pullback<0) & allowed & (step<=pullback_wait) & (observed+1<=end)
        hit &= l[np.minimum(observed, len(raw)-1)]<=limit
        pullback[hit] = observed[hit]
    offset = previous.reclaim_offset.reindex(year).to_numpy()
    wait = previous.reclaim_wait.reindex(year).to_numpy()
    reclaimed = np.full(len(i), -1)
    for step in range(1, int(np.nanmax(wait))+1):
        observed = pullback+step
        hit = (pullback>=0) & (reclaimed<0) & (step<=wait) & (observed+1<=end)
        hit &= c[np.minimum(observed, len(raw)-1)]>=stop+offset
        reclaimed[hit] = observed[hit]
    orders = reclaimed>=0
    close_price = c[np.maximum(reclaimed, 0)]
    baseline = fills_for(reclaimed, orders, limit, protective)
    no_add = np.zeros(len(i), dtype=bool)
    base_booked = schedule(baseline["fill"], baseline["enter"], baseline["final"], no_add)
    first_enter = np.clip(reclaimed+1, 0, len(raw)-1)
    wait_reprice = orders & ~baseline["fill"] & (reclaimed+2 <= end) & (o[first_enter]>=protective)
    fractions = (.25,.5,.75,1.)
    variants = {}
    for fraction in fractions:
        cap = np.floor(limit+fraction*(close_price-limit))
        retry = fills_for(reclaimed+1, wait_reprice & (cap>limit), cap, protective)
        assert not np.any(baseline["fill"] & retry["fill"])
        assert np.all(retry["enter"][retry["fill"]] == reclaimed[retry["fill"]]+2)
        path = {key: np.where(retry["fill"], val, baseline[key]) for key,val in retry.items()}
        path["added"] = retry["fill"]
        variants[fraction] = path
    ready_year = times[np.minimum(end+1,len(raw)-1)].year
    choices = {}
    chosen = {**{k:v.copy() for k,v in baseline.items()}, "added":no_add.copy()}
    for y in previous.index:
        train = (year < y) & (ready_year < y)
        orig_train = schedule(baseline["fill"]&train, baseline["enter"], baseline["final"], no_add)
        old_net = baseline["net"][orig_train].sum()
        choices[y] = 0.
        for fraction, path in variants.items():
            kept = schedule(path["fill"]&train, path["enter"], path["final"], path["added"])
            extra = kept & path["added"]
            added_net = path["net"][extra].sum()
            net_change = path["net"][kept].sum()-old_net
            displaced = (orig_train & ~kept).sum()
            eligible = extra.sum() >= 10 and added_net > 0 and net_change > 0 and displaced == 0
            if eligible:
                choices[y] = fraction
            training.append(dict(minute=minute, year=y, fraction=fraction, added=extra.sum(),
                                 added_net=added_net, net_change=net_change, displaced=displaced,
                                 eligible=eligible))
        if choices[y]:
            for key, val in chosen.items():
                val[year==y] = variants[choices[y]][key][year==y]

    for method, path in (("original_limit", {**baseline, "added":no_add}),
                         ("historical_cap", chosen), ("full_close_retry", variants[1.])):
        booked = schedule(path["fill"], path["enter"], path["final"], path["added"])
        identical = path["fill"] & baseline["fill"]
        for field in ("price","enter","final","net"):
            np.testing.assert_array_equal(path[field][identical], baseline[field][identical])
        for y, refrow in previous.iterrows():
            g = year==y
            b = np.flatnonzero(g & booked)
            b = b[np.argsort(path["final"][b],kind="stable")]
            cash = path["net"][b]
            eq = np.r_[0.,cash.cumsum()]
            dd = (np.maximum.accumulate(eq)-eq).max()
            baseline_y = g & base_booked
            displaced = baseline_y & ~booked
            additional = g & booked & path["added"]
            originals = g & booked & ~path["added"]
            signals, fills = (g&orders).sum(), (g&path["fill"]).sum()
            if method=="original_limit":
                np.testing.assert_allclose([signals,fills,len(b),cash.sum(),dd],
                    [refrow.orders,refrow.fills,refrow.booked,refrow.net,refrow.dd])
            orig_net = path["net"][originals].sum()
            added_net = path["net"][additional].sum()
            np.testing.assert_allclose(cash.sum(),orig_net+added_net,atol=1e-7)
            annual.append(dict(year=y,minute=minute,method=method,enabled=refrow.comparison_enabled,
                fraction=choices[y] if method=="historical_cap" else (1. if method=="full_close_retry" else 0.),
                candidates=g.sum(),reclaimed=signals,fills=fills,unfilled=g.sum()-fills,
                fill_rate=fills/g.sum(),fill_rate_reclaimed=fills/signals if signals else np.nan,
                booked=len(b),original_booked=originals.sum(),original_net=orig_net,
                added_fills=(g&path["added"]).sum(),added_booked=additional.sum(),added_net=added_net,
                added_event_net=path["net"][g&path["added"]].sum(),
                displaced=displaced.sum(),displaced_net=baseline["net"][displaced].sum(),
                displaced_wins=(displaced & (baseline["net"]>0)).sum(),
                first_stop=path["stopped"][b].sum(),tp1=path["tp1"][b].sum(),tp2=path["tp2"][b].sum(),
                net=cash.sum(),dd=dd))
        for k in np.flatnonzero(path["fill"]):
            diagnostic.append((minute,method,year[k],i[k],reclaimed[k],path["enter"][k],
                path["price"][k],path["final"][k],path["net"][k],booked[k],path["added"][k]))

a = pd.DataFrame(annual)
assert len(a)==243 and (a.fills+a.unfilled==a.candidates).all() and (a.fills<=a.reclaimed).all()
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
pd.DataFrame(diagnostic,columns=["minute","method","year","i","reclaim_i","entry_i",
    "fill_price","exit_i","net","booked","added"]).to_csv(out/"fills.csv",index=False)
test = a.query("enabled")
summary = []
for label, frame in (("2003-2026",test),("2003-2025",test.query("year < 2026"))):
    s = frame.groupby(["minute","method"]).agg(reclaimed=("reclaimed","sum"),fills=("fills","sum"),
        original=("original_booked","sum"),original_net=("original_net","sum"),added=("added_booked","sum"),
        added_net=("added_net","sum"),displaced=("displaced","sum"),net=("net","sum"),dd=("dd","max"),
        positive_years=("net",lambda v:(v>0).sum()))
    s["fill_pct"] = 100*s.fills/s.reclaimed
    s["years"] = label
    summary.append(s)
    print(s.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(test.query("method == 'historical_cap'").groupby(["minute","fraction"]).size().to_string())
fig, axes = plt.subplots(5,3,figsize=(15,11),sharex=True,layout="constrained")
for col,minute in enumerate((2,3,5)):
    for row,(metric,title,scale) in enumerate([
        ("fill_rate_reclaimed","Fill rate after reclaim (%)",100),("original_net","Original orders net",.001),
        ("added_net","Retry orders net",.001),("net","Net after costs",.001),("dd","Closed drawdown",.001)]):
        axis = axes[row,col]
        for method, frame in test[test.minute.eq(minute)].groupby("method"):
            axis.plot(frame.year,frame[metric]*scale,label=method.replace("_"," "),
                      linestyle="--" if method=="historical_cap" else "-")
        axis.set_title(f"Minute {minute} | {title}")
        if row:
            axis.set_ylabel("NTD thousands")
        axis.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)

