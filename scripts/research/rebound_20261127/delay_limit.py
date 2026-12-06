from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "delay_limit"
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


base_booked = None
for offset in [1, 3, 4, 6]:
    enter = i + offset
    filled = np.zeros(len(i), dtype=bool)
    net = np.zeros(len(i))
    exit_bar = i.copy()
    stopped_first = np.zeros(len(i), dtype=bool)
    touch = np.zeros(len(i), dtype=bool)
    status = np.full(len(i), "missing_next_minute", dtype="U20")
    for k in np.flatnonzero(enter <= end):
        en = enter[k]
        status[k], entry = limit_entry(o[en], l[en], c[i[k]], stop[k])
        touch[k] = status[k] == "touch_only"
        if entry is None:
            continue
        filled[k] = True
        pnl, exit_bar[k] = exits(o, h, l, c, en, end[k], stop[k], drop[k], entry,
                                o[en] < c[i[k]], deadline=i[k] + 60)
        net[k] = pnl * 200
        first_target = np.ceil(entry + drop[k] / 4)
        for j in range(en, exit_bar[k] + 1):
            if j > end[k]:
                break
            if l[j] <= stop[k]:
                stopped_first[k] = True
                break
            if h[j] > first_target and (j > en or o[en] < c[i[k]]):
                break
    assert np.isfinite(net).all() and np.all(net[~filled] == 0)
    if offset == 1:
        np.testing.assert_allclose(net, events.net.to_numpy() * 200)
        np.testing.assert_array_equal(exit_bar, events.exit_i)
        np.testing.assert_array_equal(status, events.status)
        prior = pd.read_csv(docs / "limit_loss_audit/lots.csv")
        stop_ids = prior.loc[prior.bucket.eq("direct_stop"), "i"]
        np.testing.assert_array_equal(i[stopped_first & direct], np.unique(stop_ids))
        base_net, base_direct = net.copy(), stopped_first & direct
        base_booked = schedule(filled, enter, exit_bar)
        modes = [("first", np.ones(len(i), dtype=bool), {})]
    else:
        valid = enter <= end
        confirmed = enter - 1
        safe = np.minimum(confirmed, len(raw) - 1)
        held = valid.copy()
        for step in range(1, offset):
            held &= l[np.minimum(i + step, len(raw) - 1)] >= l[i]
        height = h[i] - l[i]
        recovery = np.divide(c[safe] - l[i], height, out=np.full(len(i), np.nan), where=height > 0)
        maturity = times[np.maximum(exit_bar, np.minimum(enter, len(raw) - 1))].year
        allowed = np.zeros(len(i), dtype=bool)
        rules = {}
        for y in range(2001, 2027):
            train = held & (year < y) & (maturity < y) & np.isfinite(recovery)
            cuts = np.quantile(recovery[train], [0, .25, .5, .75])
            eligible = []
            for cut in cuts:
                mask = train & (recovery >= cut)
                if (filled & mask).sum() >= 30:
                    eligible.append((net[mask].sum(), cut, (filled & mask).sum()))
            if eligible:
                train_net, cut, train_fills = max(eligible)
                rules[y] = (cut, train_fills, train_net)
                allowed |= (year == y) & held & (recovery >= cut)
        modes = [(f"wait_{offset-1}", np.ones(len(i), dtype=bool), {}),
                 (f"confirm_{offset-1}", allowed, rules)]

    for method, allowed, rules in modes:
        actual_fill = filled & allowed
        actual_direct = stopped_first & direct & actual_fill
        booked = schedule(actual_fill, enter, exit_bar)
        for y in range(2000, 2027):
            same = year == y
            current, baseline = same & booked, same & base_booked
            cash = net[current]
            equity = np.r_[0, cash.cumsum()]
            removed = baseline & ~current
            common = baseline & current
            new = current & ~baseline
            cut, train_fills, train_net = rules.get(y, (np.nan, np.nan, np.nan))
            dd = (np.maximum.accumulate(equity) - equity).max()
            avoided = same & base_direct & ~actual_direct
            missed = removed & (base_net > 0)
            assert np.isclose(cash.sum() - base_net[baseline].sum(),
                              net[new].sum() - base_net[removed].sum() +
                              (net[common] - base_net[common]).sum())
            annual.append(dict(method=method, year=y, cut=cut, train_fills=train_fills, train_net=train_net,
                candidates=same.sum(), allowed=(same & allowed).sum(),
                fills=(same & actual_fill).sum(), unfilled=(same & ~actual_fill).sum(),
                touch_only=(same & allowed & touch).sum(), event_net=net[same & actual_fill].sum(),
                direct_stops=(same & actual_direct).sum(), direct_stops_avoided=avoided.sum(),
                avoided_no_fill=(avoided & ~actual_fill).sum(),
                new_direct_stops=(same & actual_direct & ~base_direct).sum(),
                pre_tp1_stops=(same & actual_fill & stopped_first).sum(),
                booked=current.sum(), baseline_booked=baseline.sum(),
                losses_avoided=-np.minimum(base_net[removed], 0).sum(),
                missed_winners=missed.sum(), profits_missed=base_net[missed].sum(),
                kept_trade_net_change=(net[common] - base_net[common]).sum(),
                replacement_net=net[new].sum(), net=cash.sum(), dd=dd))

a = pd.DataFrame(annual)
assert len(a) == 7 * 27 and (a.fills + a.unfilled == a.candidates).all()
old = pd.read_csv(docs / "continuation_walk/annual.csv")
baseline = a.query("method == 'first'")
np.testing.assert_allclose(baseline.net, old.baseline_net)
np.testing.assert_allclose(baseline.dd, old.baseline_dd)
a.to_csv(out / "annual.csv", index=False)
test = a.query("year >= 2001")
fig, axes = plt.subplots(4, 1, figsize=(11, 10), sharex=True, layout="constrained")
for ax, metric, title in zip(axes, ["direct_stops_avoided", "profits_missed", "net", "dd"],
    ["Original continuation stops avoided", "Original booked profits missed",
     "Net after costs", "Annual closed drawdown"]):
    view = test.pivot(index="year", columns="method", values=metric)
    if metric != "direct_stops_avoided":
        view /= 1e6
        ax.set_ylabel("NTD millions")
    for method in view:
        ax.plot(view.index, view[method], label=method, linestyle="--" if method.startswith("wait") else "-")
    ax.set_title(title)
    ax.grid(axis="y", alpha=.2)
axes[0].legend(ncol=4)
axes[-1].set_xlabel("Validation year (2026 partial)")
fig.savefig(out / "annual.png", dpi=150)
print(test.groupby("method").agg(booked=("booked", "sum"), net=("net", "sum"), dd=("dd", "max"),
      direct=("direct_stops", "sum"), avoided=("direct_stops_avoided", "sum"),
      missed=("profits_missed", "sum"), positive=("net", lambda x: (x > 0).sum())).to_string())
print(test.loc[test.year.eq(2026), ["method", "cut", "fills", "direct_stops_avoided", "profits_missed", "net", "dd"]].to_string(index=False))
