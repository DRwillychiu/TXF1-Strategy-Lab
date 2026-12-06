from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "confirm_price"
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


old = pd.read_csv(docs / "delay_limit/annual.csv")
base_net = events.net.to_numpy() * 200
base = schedule(events.status.eq("filled").to_numpy(), i + 1, events.exit_i.to_numpy())
assert np.isclose(base_net[base].sum(), old.loc[old.method.eq("first"), "net"].sum())
for minute in (2, 3, 5):
    confirmation = np.minimum(i + minute, len(raw) - 1)
    enter = i + minute + 1
    height = h[i] - l[i]
    recovery = np.divide(c[confirmation] - l[i], height, out=np.full(len(i), np.nan), where=height > 0)
    held = enter <= end
    for step in range(1, minute + 1):
        held &= l[np.minimum(i + step, len(raw) - 1)] >= l[i]
    reference = old[old.method.eq(f"confirm_{minute}")].set_index("year")
    cut = reference.cut.reindex(year).to_numpy()
    allowed = held & (recovery >= cut)
    original_fill = None
    for mode in ("original_limit", "confirm_limit", "market"):
        filled = np.zeros(len(i), dtype=bool)
        pre_stop = np.zeros(len(i), dtype=bool)
        net = np.zeros(len(i))
        fills_price = np.full(len(i), np.nan)
        exit_bar = i.copy()
        touch = np.zeros(len(i), dtype=bool)
        for k in np.flatnonzero(allowed):
            en = enter[k]
            limit = c[i[k]] if mode == "original_limit" else c[confirmation[k]]
            if mode == "market":
                entry = o[en] + 5 if o[en] >= stop[k] else None
            else:
                status, entry = limit_entry(o[en], l[en], limit, stop[k])
                touch[k] = status == "touch_only"
            if entry is None:
                continue
            filled[k] = True
            fills_price[k] = entry
            allow_target = mode == "market" or o[en] < limit
            pnl, exit_bar[k] = exits(o, h, l, c, en, end[k], stop[k], drop[k], entry,
                                    allow_target, deadline=i[k] + 60)
            net[k] = pnl * 200
            first_target = np.ceil(entry + drop[k] / 4)
            for j in range(en, min(exit_bar[k], end[k]) + 1):
                if l[j] <= stop[k]:
                    pre_stop[k] = True
                    break
                if h[j] > first_target and (j > en or allow_target):
                    break
        assert np.isfinite(net).all() and np.all(net[~filled] == 0)
        booked = schedule(filled, enter, exit_bar)
        if mode == "original_limit":
            original_fill, original_booked, original_net = filled.copy(), booked.copy(), net.copy()
        for y in reference.index:
            g = year == y
            b, orig = booked & g, original_booked & g
            base_missed = g & base & ~booked & (base_net > 0)
            orig_missed = orig & ~booked & (original_net > 0)
            cash = net[b]
            eq = np.r_[0, cash.cumsum()]
            dd = (np.maximum.accumulate(eq) - eq).max()
            signals, count = (g & allowed).sum(), (g & filled).sum()
            added = g & filled & ~original_fill
            new_booked, removed = b & ~orig, orig & ~b
            shared = b & orig
            np.testing.assert_allclose(cash.sum() - original_net[orig].sum(),
                net[new_booked].sum() - original_net[removed].sum() +
                (net[shared] - original_net[shared]).sum(), atol=1e-7)
            if mode == "original_limit":
                r = reference.loc[y]
                np.testing.assert_allclose([signals, count, b.sum(), cash.sum(), dd,
                                            (g & pre_stop & direct).sum(), base_net[base_missed].sum()],
                                           [r.allowed, r.fills, r.booked, r.net, r.dd,
                                            r.direct_stops, r.profits_missed])
            annual.append(dict(year=y, minute=minute, method=mode, cut=reference.loc[y, "cut"],
                candidates=g.sum(), confirmed=signals, fills=count, unfilled=g.sum()-count,
                fill_rate=count/g.sum(), fill_rate_confirmed=count/signals if signals else np.nan,
                touch_only=(g & touch).sum(), booked=b.sum(), mean_fill_premium=(
                    np.mean(fills_price[g & filled] - c[i[g & filled]]) if count else np.nan),
                direct_stops=(g & direct & pre_stop).sum(), pre_tp1_stops=(g & pre_stop).sum(),
                booked_direct_stops=(b & direct & pre_stop).sum(),
                booked_pre_tp1_stops=(b & pre_stop).sum(), missed_winners=base_missed.sum(),
                profits_missed=base_net[base_missed].sum(), original_profits_missed=original_net[orig_missed].sum(),
                added_fills=added.sum(), added_fill_net=net[added].sum(),
                net=cash.sum(), event_net=net[g].sum(), dd=dd))

a = pd.DataFrame(annual)
assert len(a) == 27 * 9 and (a.fills <= a.confirmed).all()
a.to_csv(out / "annual.csv", index=False)
test = a.query("year >= 2001")
fig, axes = plt.subplots(5, 3, figsize=(16, 12), sharex=True, layout="constrained")
for col, minute in enumerate((2, 3, 5)):
    group = test[test.minute.eq(minute)]
    for row, (metric, title) in enumerate([
        ("fill_rate_confirmed", "Confirmed fill rate (%)"), ("direct_stops", "Continuation stops"),
        ("profits_missed", "Profit missed (NTD m)"), ("net", "Net after costs (NTD m)"),
        ("dd", "Closed drawdown (NTD m)")]):
        ax = axes[row, col]
        scale = 100 if row == 0 else (1e-6 if row >= 2 else 1)
        for method, values in group.groupby("method"):
            ax.plot(values.year, values[metric] * scale, label=method.replace("_", " "))
        ax.set_title(f"Minute {minute} | {title}")
        ax.grid(alpha=.2)
axes[0, 0].legend()
for ax in axes[-1]:
    ax.set_xlabel("Validation year (2026 partial)")
fig.savefig(out / "annual.png", dpi=150)
stats = test.groupby(["minute", "method"]).agg(
    confirmed=("confirmed", "sum"), fills=("fills", "sum"), trades=("booked", "sum"),
    direct=("direct_stops", "sum"), missed=("profits_missed", "sum"),
    net=("net", "sum"), dd=("dd", "max"), added=("added_fills", "sum"),
    added_net=("added_fill_net", "sum"), positive=("net", lambda x: (x > 0).sum()))
stats["fill_pct"] = 100 * stats.fills / stats.confirmed
print(stats.round(2).to_string())
print(test.query("year == 2026")[["minute", "method", "confirmed", "fills", "direct_stops", "net", "dd"]].to_string(index=False))



