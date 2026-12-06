from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "exit_b_walk"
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
direct = events.label.eq("direct").to_numpy()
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
scores, ledger = [], []
factors = (.25, .5, .75, 1.)


def trace(k, en, entry, factor):
    targets = np.ceil(entry + drop[k] * factor / np.array([4, 2]))
    if factor < 1 and targets[0] == targets[1]:
        targets = np.ceil(entry + drop[k] / np.array([4, 2]))
    last_bar = end[k]
    stopped = l[en:last_bar + 1] <= stop[k]
    exits_out = []
    for target in targets:
        crossed = h[en:last_bar + 1] > target
        if o[en] >= c[i[k]]:
            crossed[0] = False
        bars_hit = np.flatnonzero(stopped | crossed)
        if bars_hit.size:
            j = bars_hit[0]
            if stopped[j]:
                exits_out.append((en+j, min(o[en+j], stop[k])-5, "stop"))
            else:
                exits_out.append((en+j, target, "target"))
        elif last_bar == i[k] + 60:
            exits_out.append((last_bar, c[last_bar]-5, "timeout"))
        else:
            assert last_bar + 1 < len(raw)
            exits_out.append((last_bar+1, o[last_bar+1]-5, "gap"))
    first, tail = exits_out
    net = sum(price-entry-.35-(entry+price)*.00002 for _, price, _ in exits_out)
    remaining_high = h[en+1:last_bar+1].max() if last_bar > en else np.nan
    return dict(factor=factor, net=200*net, last=max(first[0], tail[0]),
                tp1=first[2] == "target", tp2=tail[2] == "target",
                first_reason=first[2], tail_reason=tail[2],
                first_target=targets[0], tail_target=targets[1], remaining_high=remaining_high,
                room_pts=max(0, remaining_high-entry) if np.isfinite(remaining_high) else np.nan,
                room_tp1=remaining_high >= targets[0], room_tp2=remaining_high >= targets[1],
                giveback=200*max(0, first[1]-tail[1]) if first[2] == "target" else 0.)


for minute in (2, 3, 5):
    ref = reference[reference.minute.eq(minute)].set_index("year")
    confirmation = np.minimum(i + minute, len(raw)-1)
    enter = i + minute + 1
    height = h[i] - l[i]
    recovery = np.divide(c[confirmation] - l[i], height, out=np.full(len(i), np.nan), where=height>0)
    allowed = enter <= end
    for step in range(1, minute+1):
        allowed &= l[np.minimum(i+step, len(raw)-1)] >= l[i]
    allowed &= recovery >= ref.cut.reindex(year).to_numpy()
    filled = np.zeros(len(i), dtype=bool)
    price = np.full(len(i), np.nan)
    final = i.copy()
    for k in np.flatnonzero(allowed):
        en = enter[k]
        _, entry = limit_entry(o[en], l[en], c[i[k]], stop[k])
        if entry is not None:
            filled[k] = True
            price[k] = entry
            _, final[k] = exits(o, h, l, c, en, end[k], stop[k], drop[k], entry,
                                o[en] < c[i[k]], deadline=i[k]+60)
    booked = schedule(filled, enter, final)
    rows = []
    for k in np.flatnonzero(booked):
        en = enter[k]
        for factor in factors:
            row = trace(k, en, price[k], factor)
            row.update(minute=minute, i=i[k], year=year[k], entry_i=en, entry=price[k],
                       last_year=times[row["last"]].year)
            assert row["last"] <= final[k]
            if factor == 1:
                assert row["last"] == final[k]
            rows.append(row)
    frame = pd.DataFrame(rows)
    baseline = frame[frame.factor.eq(1.)].set_index("i")
    assert len(baseline) == booked.sum()
    for y, original in ref.iterrows():
        m = year == y
        hist = frame[(frame.year < y) & (frame.i.map(baseline.last_year) < y)]
        totals = hist.groupby("factor").net.sum()
        choice = max(factors, key=lambda z: (totals.get(z, 0.), z))
        for factor in factors:
            scores.append(dict(minute=minute, year=y, factor=factor,
                               train_trades=(hist.factor == factor).sum(),
                               train_net=totals.get(factor, np.nan), selected=factor==choice))
        assert (m & filled).sum() == original.fills
        for mode, factor in (("original_B", 1.), ("closer_walk", choice)):
            group = frame[(frame.year == y) & (frame.factor == factor)].copy()
            cash = group.net.to_numpy()
            eq = np.r_[0, cash.cumsum()]
            dd = (np.maximum.accumulate(eq)-eq).max()
            if mode == "original_B":
                np.testing.assert_allclose([len(group), cash.sum(), dd],
                                           [original.booked, original.net, original.dd])
            group["method"] = mode
            ledger.append(group)
            annual.append(dict(minute=minute, year=y, method=mode, factor=factor,
                candidates=m.sum(), confirmed=(m & allowed).sum(), fills=(m & filled).sum(),
                unfilled=(m & ~filled).sum(), booked=len(group), room_n=group.remaining_high.notna().sum(),
                room_pts_median=group.room_pts.median(), tp1_distance_median=(group.first_target-group.entry).median(),
                tp2_distance_median=(group.tail_target-group.entry).median(),
                room_tp1=group.room_tp1.sum(), room_tp2=group.room_tp2.sum(), tp1=group.tp1.sum(),
                tp2=group.tp2.sum(), first_stops=group.first_reason.eq("stop").sum(),
                giveback_events=group.giveback.gt(0).sum(), giveback=group.giveback.sum(),
                net=cash.sum(), net_per_candidate=cash.sum()/m.sum(), dd=dd))

a = pd.DataFrame(annual)
d = pd.concat(ledger, ignore_index=True)
assert len(a) == 162 and (a.fills+a.unfilled == a.candidates).all()
a.to_csv(out / "annual.csv", index=False)
d.to_csv(out / "fixed_trades.csv", index=False)
pd.DataFrame(scores).to_csv(out / "training.csv", index=False)
fig, axes = plt.subplots(5, 3, figsize=(16, 12), sharex=True, layout="constrained")
test = a.query("year >= 2001").copy()
test["tp1_rate"] = 100 * test.tp1 / test.booked.replace(0, np.nan)
test["tp2_rate"] = 100 * test.tp2 / test.booked.replace(0, np.nan)
for col, minute in enumerate((2, 3, 5)):
    group = test[test.minute.eq(minute)]
    for row, (metric, title, scale) in enumerate([
        ("tp1_rate", "TP1 fills (%)", 1), ("tp2_rate", "TP2 fills (%)", 1),
        ("giveback", "Tail giveback (NTD thousands)", .001),
        ("net", "Net after costs (NTD thousands)", .001),
        ("dd", "Closed drawdown (NTD thousands)", .001)]):
        ax = axes[row, col]
        for method, vals in group.groupby("method"):
            ax.plot(vals.year, vals[metric]*scale, label=method.replace("_", " "),
                    linestyle="--" if method == "closer_walk" else "-")
        ax.set_title(f"Minute {minute} | {title}")
        ax.grid(alpha=.2)
axes[0, 0].legend()
fig.savefig(out / "annual.png", dpi=150)
fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
original = test.query("method == 'original_B'").groupby("minute").sum(numeric_only=True)
room = original[["room_tp1", "room_tp2"]].div(original.room_n, axis=0)*100
hits = original[["tp1", "tp2"]].div(original.booked, axis=0)*100
room.plot.bar(ax=axes[0], title="Post-fill price reached original targets (%)")
hits.plot.bar(ax=axes[1], title="Original modeled target fills (%)")
fig.savefig(out / "room.png", dpi=150)
print(test.groupby(["minute", "method"]).agg(booked=("booked", "sum"), room_n=("room_n", "sum"),
      room1=("room_tp1", "sum"), room2=("room_tp2", "sum"), tp1=("tp1", "sum"), tp2=("tp2", "sum"),
      back=("giveback", "sum"), net=("net", "sum"), dd=("dd", "max"),
      positive=("net", lambda z: (z > 0).sum())).to_string())
print(test.query("method == 'closer_walk'").groupby(["minute", "factor"]).size().to_string())
print(test.query("year == 2026")[["minute", "method", "factor", "booked", "net", "dd"]].to_string(index=False))



