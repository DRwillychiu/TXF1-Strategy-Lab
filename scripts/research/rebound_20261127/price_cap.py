from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "price_cap"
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


previous = pd.read_csv(docs / "confirm_price/annual.csv")
base_net = events.net.to_numpy() * 200
base = schedule(events.status.eq("filled").to_numpy(), i + 1, events.exit_i.to_numpy())
trials, detail = [], []


def simulate(allowed, enter, price, market=False):
    fill = np.full(len(i), np.nan)
    pnl = np.zeros(len(i))
    final = i.copy()
    first_stop = np.zeros(len(i), dtype=bool)
    for k in np.flatnonzero(allowed):
        en = enter[k]
        if market:
            entry = o[en] + 5 if o[en] >= stop[k] else None
        else:
            _, entry = limit_entry(o[en], l[en], price[k], stop[k])
        if entry is None:
            continue
        fill[k] = entry
        allow_target = market or o[en] < price[k]
        net, final[k] = exits(o, h, l, c, en, end[k], stop[k], drop[k], entry,
                              allow_target, deadline=i[k] + 60)
        pnl[k] = net * 200
        target = np.ceil(entry + drop[k] / 4)
        for j in range(en, min(final[k], end[k]) + 1):
            if l[j] <= stop[k]:
                first_stop[k] = True
                break
            if h[j] > target and (j > en or allow_target):
                break
    assert np.isfinite(pnl).all() and np.all(pnl[~np.isfinite(fill)] == 0)
    return fill, pnl, final, first_stop


def costs(k, en, entry, allow_target, market):
    execution_entry = entry - (5 if market else 0)
    gross, slip, tax = 0., 10. if market else 0., 0.
    for divisor in (4, 2):
        target = np.ceil(entry + drop[k] / divisor)
        low = l[en:end[k] + 1] <= stop[k]
        high = h[en:end[k] + 1] > target
        if not allow_target:
            high[0] = False
        hits = np.flatnonzero(low | high)
        if hits.size:
            hit = hits[0]
            nominal = min(o[en + hit], stop[k]) if low[hit] else target
            exit_slip = 5 if low[hit] else 0
        else:
            nominal = c[end[k]] if end[k] == i[k] + 60 else o[end[k] + 1]
            exit_slip = 5
        gross += nominal - execution_entry
        slip += exit_slip
        tax += (entry + nominal - exit_slip) * .00002
    return gross, slip, .70, tax


for minute in (2, 3, 5):
    confirmation = np.minimum(i + minute, len(raw) - 1)
    enter = i + minute + 1
    height = h[i] - l[i]
    recovery = np.divide(c[confirmation] - l[i], height, out=np.full(len(i), np.nan), where=height > 0)
    held = enter <= end
    for step in range(1, minute + 1):
        held &= l[np.minimum(i + step, len(raw) - 1)] >= l[i]
    reference = previous[previous.minute.eq(minute)]
    cuts = reference[reference.method.eq("original_limit")].set_index("year").cut
    allowed = held & (recovery >= cuts.reindex(year).to_numpy())
    original_price = c[i]
    confirm_price = c[confirmation]
    original = simulate(allowed, enter, original_price)
    original_fills = np.isfinite(original[0])
    fractions = (0., .25, .5, .75, 1.)
    prices = {fraction: np.floor(original_price + fraction * np.maximum(confirm_price-original_price, 0))
              for fraction in fractions}
    grid = {0.: original}
    grid.update({fraction: simulate(allowed, enter, prices[fraction]) for fraction in fractions[1:]})
    modes = {"original_limit": original, "confirm_limit": simulate(allowed, enter, confirm_price),
             "market": simulate(allowed, enter, confirm_price, market=True)}
    cap = [values.copy() for values in original]
    selected = {}
    for y in range(2001, 2027):
        selected[y] = 0.
        for fraction, candidate in grid.items():
            fill, net, final, _ = candidate
            ready = np.maximum.reduce([final, original[2], np.minimum(enter, len(raw) - 1)])
            train = allowed & (year < y) & (times[ready].year < y)
            added = train & np.isfinite(fill) & ~original_fills
            incremental = (net[train] - original[1][train]).sum()
            eligible = added.sum() >= 30 and net[added].sum() > 0 and incremental > 0
            if eligible:
                selected[y] = fraction
            trials.append(dict(minute=minute, year=y, fraction=fraction, train_n=train.sum(),
                               train_added=added.sum(), train_added_net=net[added].sum(),
                               train_incremental_net=incremental, eligible=eligible))
        for dest, src in zip(cap, grid[selected[y]]):
            dest[year == y] = src[year == y]
    modes["historical_cap"] = cap

    for mode, (price, pnl, final, first_stop) in modes.items():
        filled = np.isfinite(price)
        booked = schedule(filled, enter, final)
        added = filled & ~original_fills
        if mode != "original_limit":
            for k in np.flatnonzero(added):
                en = enter[k]
                market = mode == "market"
                limit = confirm_price[k] if mode != "historical_cap" else prices[selected[year[k]]][k]
                gross, slip, fee, tax = costs(k, en, price[k], market or o[en] < limit, market)
                np.testing.assert_allclose((gross-slip-fee-tax)*200, pnl[k], atol=1e-7)
                upside = pullback = adverse = np.nan
                if end[k] > en:
                    peak = en + 1 + np.argmax(h[en + 1:end[k] + 1])
                    upside = max(0, h[peak] - price[k])
                    if peak > en + 1:
                        pullback = max(0, price[k] - l[en + 1:peak].min())
                    adverse = max(0, price[k] - l[en + 1:end[k] + 1].min())
                detail.append((minute, mode, year[k], i[k], price[k] - original_price[k],
                               upside, pullback, adverse, gross*200, slip*200, fee*200, tax*200, pnl[k]))
        for y in range(2000, 2027):
            m = year == y
            taken = m & booked
            cash = pnl[taken]
            eq = np.r_[0, cash.cumsum()]
            dd = (np.maximum.accumulate(eq) - eq).max()
            confirmed, fills = (m & allowed).sum(), (m & filled).sum()
            missed = m & base & ~booked & (base_net > 0)
            net = cash.sum()
            stops = (m & first_stop & direct).sum()
            if mode != "historical_cap":
                ref = reference[(reference.method == mode) & (reference.year == y)].iloc[0]
                np.testing.assert_allclose([confirmed, fills, taken.sum(), stops, net, dd, base_net[missed].sum()],
                                           [ref.confirmed, ref.fills, ref.booked, ref.direct_stops,
                                            ref.net, ref.dd, ref.profits_missed])
            annual.append(dict(year=y, minute=minute, method=mode, confirmation_cut=cuts[y],
                cap_fraction=selected.get(y, np.nan) if mode == "historical_cap" else np.nan,
                candidates=m.sum(), confirmed=confirmed, fills=fills, unfilled=m.sum()-fills,
                fill_rate=fills/m.sum(), fill_rate_confirmed=fills/confirmed if confirmed else np.nan,
                direct_stops=stops, pre_tp1_stops=(m & first_stop).sum(),
                missed_winners=missed.sum(), profits_missed=base_net[missed].sum(),
                added_fills=(m & added).sum(), added_net=pnl[m & added].sum(),
                booked=taken.sum(), net=net, dd=dd))

a = pd.DataFrame(annual)
d = pd.DataFrame(detail, columns=["minute", "method", "year", "i", "premium_pts", "room_pts",
    "pullback_before_peak_pts", "adverse_pts", "gross_ntd", "slippage_ntd", "fee_ntd", "tax_ntd", "net_ntd"])
t = pd.DataFrame(trials)
assert len(a) == 324 and len(t) == 390
a.to_csv(out / "annual.csv", index=False)
t.to_csv(out / "training_caps.csv", index=False)
d.to_csv(out / "added_events.csv", index=False)
values = ["premium_pts", "room_pts", "pullback_before_peak_pts", "adverse_pts"]
summary = d.groupby(["minute", "method", "year"]).agg(
    n=("i", "size"), **{f"{key}_{stat}": (key, func) for key in values
        for stat, func in (("n", "count"), ("p25", lambda x: x.quantile(.25)),
                           ("median", "median"), ("p75", lambda x: x.quantile(.75)))},
    **{key: (key, "sum") for key in ["gross_ntd", "slippage_ntd", "fee_ntd", "tax_ntd", "net_ntd"]})
summary.to_csv(out / "added_annual.csv")
test = a.query("year >= 2001")
fig, axes = plt.subplots(5, 3, figsize=(16, 12), sharex=True, layout="constrained")
for col, minute in enumerate((2, 3, 5)):
    group = test[test.minute.eq(minute)]
    for row, (metric, title, scale) in enumerate([
        ("fill_rate_confirmed", "Confirmed fill rate (%)", 100), ("direct_stops", "Continuation stops", 1),
        ("profits_missed", "Profit missed (NTD m)", 1e-6), ("net", "Net after costs (NTD m)", 1e-6),
        ("dd", "Closed drawdown (NTD m)", 1e-6)]):
        ax = axes[row, col]
        for method, vals in group.groupby("method"):
            ax.plot(vals.year, vals[metric] * scale, label=method.replace("_", " "),
                    linestyle="--" if method == "historical_cap" else "-")
        ax.set_title(f"Minute {minute} | {title}")
        ax.grid(alpha=.2)
axes[0, 0].legend()
fig.savefig(out / "annual.png", dpi=150)
fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
grouped = d.groupby(["minute", "method"])
grouped[values].median().plot.bar(ax=axes[0], title="Added trades: median price path")
axes[0].set_ylabel("Index points")
grouped[["gross_ntd", "slippage_ntd", "fee_ntd", "tax_ntd", "net_ntd"]].mean().plot.bar(
    ax=axes[1], title="Added trades: average gross, costs and net")
axes[1].set_ylabel("NTD per event (two lots)")
fig.savefig(out / "added.png", dpi=150)
print(grouped[values].median().round(2).to_string())
print(grouped[["gross_ntd", "slippage_ntd", "fee_ntd", "tax_ntd", "net_ntd"]].mean().round(2).to_string())
print(a[a.cap_fraction.gt(0)].to_string(index=False))
print(test.groupby(["minute", "method"]).agg(fills=("fills", "sum"), net=("net", "sum"),
      dd=("dd", "max"), added=("added_fills", "sum")).to_string())



