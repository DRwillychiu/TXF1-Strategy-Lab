from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "stop_retest"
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
base_years = times[np.minimum(end+1, len(raw)-1)].year.to_numpy()
rules, diagnostic = [], []
depths = (-4, 0, 4)
waits = (2, 5, 10, 20)


def fills_for(trigger, can_order, limit, protective):
    fill = np.zeros(len(i), dtype=bool)
    touch = np.zeros(len(i), dtype=bool)
    stopped = np.zeros(len(i), dtype=bool)
    tp1 = np.zeros(len(i), dtype=bool)
    tp2 = np.zeros(len(i), dtype=bool)
    net = np.zeros(len(i))
    final = i.copy()
    for k in np.flatnonzero(can_order):
        en = trigger[k]+1
        status, entry = limit_entry(o[en], l[en], limit[k], protective[k])
        touch[k] = status == "touch_only"
        if entry is None:
            continue
        fill[k] = True
        open_fill = o[en] < limit[k]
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
                final=final, enter=trigger+1, order=can_order)


for minute in (2, 3, 5):
    ref = reference[reference.minute.eq(minute)].set_index("year")
    confirmation = i+minute
    safe = np.minimum(confirmation, len(raw)-1)
    height = h[i]-l[i]
    recovery = np.divide(c[safe]-l[i], height, out=np.full(len(i), np.nan), where=height>0)
    allowed = confirmation+1 <= end
    for step in range(1, minute+1):
        allowed &= l[np.minimum(i+step, len(raw)-1)] >= l[i]
    allowed &= recovery >= ref.cut.reindex(year).to_numpy()
    original = fills_for(confirmation, allowed, c[i], stop)
    variant = {}
    for depth in depths:
        limit = stop+depth
        protective = limit-(c[i]-stop)
        assert np.all(protective < limit)
        trigger = np.full(len(i), -1, dtype=int)
        for step in range(1, max(waits)+1):
            observed = confirmation+step
            qualifies = (trigger < 0) & allowed & (observed+1 <= end)
            qualifies &= l[np.minimum(observed, len(raw)-1)] <= limit
            trigger[qualifies] = observed[qualifies]
        full = fills_for(trigger, trigger >= 0, limit, protective)
        for wait in waits:
            within = (trigger >= 0) & (trigger-confirmation <= wait)
            variant[depth, wait] = {
                k: (np.where(within, data, np.zeros((), dtype=data.dtype))
                    if k not in ("enter", "final") else data)
                for k, data in full.items()}
    chosen = {k: np.zeros_like(val) for k, val in original.items()}
    params = {}
    for y in ref.index:
        train = (year < y) & (base_years < y)
        scored = []
        for (depth, wait), path in variant.items():
            booked = schedule(path["fill"] & train, path["enter"], path["final"])
            value, n = path["net"][booked].sum(), booked.sum()
            rules.append(dict(minute=minute, year=y, depth=depth, wait=wait, train_booked=n,
                              train_net=value, eligible=n>=30))
            if n >= 30:
                scored.append((value, -wait, -abs(depth), -depth))
        if scored:
            _, neg_wait, _, neg_depth = max(scored)
            params[y] = (-neg_depth, -neg_wait)
            path = variant[params[y]]
            for key, dest in chosen.items():
                dest[year==y] = path[key][year==y]
    for method, path in (("original_limit", original), ("retest_walk", chosen)):
        take = schedule(path["fill"], path["enter"], path["final"])
        for y, baseline in ref.iterrows():
            g = year==y
            booked = np.flatnonzero(g & take)
            order = booked[np.argsort(path["final"][booked], kind="stable")]
            cash = path["net"][order]
            equity = np.r_[0., cash.cumsum()]
            dd = (np.maximum.accumulate(equity)-equity).max()
            n = (g & path["fill"]).sum()
            confirmations = (g & allowed).sum()
            if method == "original_limit":
                np.testing.assert_allclose([n, confirmations, len(booked), cash.sum(), dd],
                                           [baseline.fills, baseline.confirmed, baseline.booked,
                                            baseline.net, baseline.dd])
            depth, wait = params.get(y, (np.nan, np.nan)) if method=="retest_walk" else (np.nan, np.nan)
            annual.append(dict(minute=minute, year=y, method=method, depth=depth, wait=wait,
                candidates=g.sum(), confirmed=confirmations, orders=(g & path["order"]).sum(),
                fills=n, unfilled=g.sum()-n, fill_rate=n/g.sum(),
                fill_rate_confirmed=n/confirmations if confirmations else np.nan,
                touch_only=(g & path["touch"]).sum(), booked=len(booked),
                first_stop=path["stopped"][booked].sum(), tp1=path["tp1"][booked].sum(),
                tp2=path["tp2"][booked].sum(), net=cash.sum(), dd=dd,
                event_net=path["net"][g].sum()))
        for k in np.flatnonzero(path["fill"]):
            diagnostic.append((minute, method, year[k], i[k], path["enter"][k], path["final"][k],
                path["net"][k], take[k], path["stopped"][k], path["tp1"][k], path["tp2"][k]))

a = pd.DataFrame(annual)
assert len(a) == 162 and (a.fills+a.unfilled == a.candidates).all()
a.to_csv(out / "annual.csv", index=False)
pd.DataFrame(rules).to_csv(out / "training.csv", index=False)
pd.DataFrame(diagnostic, columns=["minute", "method", "year", "i", "entry_i", "exit_i",
    "net", "booked", "first_stop", "tp1", "tp2"]).to_csv(out / "fills.csv", index=False)
test = a.query("year >= 2002")
fig, axes = plt.subplots(6, 3, figsize=(15, 13), sharex=True, layout="constrained")
for col, minute in enumerate((2, 3, 5)):
    for row, (metric, title, scale) in enumerate([
        ("fill_rate_confirmed", "Confirmed fill rate (%)", 100), ("first_stop", "First lots stopped", 1),
        ("tp1", "TP1 fills", 1), ("tp2", "TP2 fills", 1),
        ("net", "Net after costs (NTD thousands)", .001), ("dd", "Closed drawdown (NTD thousands)", .001)]):
        axis = axes[row,col]
        for method, frame in test[test.minute.eq(minute)].groupby("method"):
            axis.plot(frame.year, frame[metric]*scale, label=method.replace("_", " "))
        axis.set_title(f"Minute {minute} | {title}")
        axis.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out / "annual.png", dpi=150)
print(test.groupby(["minute","method"]).agg(confirmed=("confirmed","sum"), fills=("fills","sum"),
    booked=("booked","sum"), stops=("first_stop","sum"), tp1=("tp1","sum"), tp2=("tp2","sum"),
    net=("net","sum"), dd=("dd","max"), positive=("net",lambda x:(x>0).sum())).to_string())
print(a.query("method == 'retest_walk'").groupby(["minute","depth","wait"]).size().to_string())
print(a.query("year == 2026 or net > 0")[["minute","year","method","depth","wait","booked","net","dd"]].to_string(index=False))
print(a.query("method == 'retest_walk' and depth.isna()").groupby("minute").year.apply(list).to_string())



