from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "continuation_walk"
out.mkdir(exist_ok=True)
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt",
                  skipinitialspace=True, usecols=["<Date>", "<Time>", "<High>", "<Low>"])
time = pd.DatetimeIndex(pd.to_datetime(raw["<Date>"] + " " + raw["<Time>"], format="mixed"))
features = ["volume", "close_pos", "down_volume", "amplitude", "amplitude_change",
            "concentration", "down_fraction", "high_age", "support", "reclaim", "speed_pct"]
f = pd.read_csv(docs / "true_false_v2/events.csv",
                usecols=["i", "time", "label_end", "label", *features[:-1]])
e = pd.read_csv(docs / "entry_execution/events.csv").query("method == 'limit'")
e = e.merge(f, on=["i", "label"], validate="one_to_one").sort_values("i").reset_index(drop=True)
assert len(e) == len(f) == 273535 and e.i.is_unique
idx = e.i.to_numpy()
high = np.lib.stride_tricks.sliding_window_view(raw["<High>"].to_numpy(), 14)[idx - 14]
peak = high.max(axis=1)
age = 14 - high.argmax(axis=1)
np.testing.assert_array_equal(age, e.high_age)
e["speed_pct"] = 100 * (peak - raw["<Low>"].to_numpy()[idx]) / peak / age
np.testing.assert_array_equal(time[idx].values, pd.to_datetime(e.time).values)
np.testing.assert_array_equal(time[idx].year, e.year)
filled = e.status.eq("filled").to_numpy()
net = e.net.to_numpy() * 200
assert np.all(net[~filled] == 0)
exit_idx = e.exit_i.to_numpy()
assert np.all(exit_idx[filled] >= idx[filled] + 1)
lots = pd.read_csv(docs / "limit_loss_audit/lots.csv")
stop = lots[lots.bucket.eq("direct_stop")].groupby("i").net.sum()
assert stop.index.isin(e.i).all() and (stop < 0).all()
direct = -e.i.map(stop).fillna(0).to_numpy() * 200
assert np.all(direct[~filled] == 0)
ready = np.maximum(time[exit_idx].values, pd.to_datetime(e.label_end).values)
year = e.year.to_numpy()
matrix = e[features].to_numpy()


def choose(train):
    x, pnl, stopped = matrix[train], net[train], direct[train]
    best = (0.0, 0.0)
    rule = (-1, "none", np.nan)
    for j, values in enumerate(x.T):
        for cut in np.unique(np.nanquantile(values, np.arange(1, 10) / 10)):
            for side, mask in (("le", values <= cut), ("ge", values >= cut)):
                if not 0 < mask.mean() <= 0.900001:
                    continue
                savings = stopped[mask].sum()
                score = (-pnl[mask].sum(), savings)
                if score[0] > 0 and savings > 0 and score > best:
                    best, rule = score, (j, side, cut)
    return rule, best


def schedule(keep):
    booked = np.zeros(len(e), dtype=bool)
    end = -1
    for k in np.flatnonzero(keep & filled):
        if idx[k] + 1 > end:
            booked[k] = True
            end = exit_idx[k]
    return booked


def drawdown(values):
    equity = np.r_[0, values.cumsum()]
    return (np.maximum.accumulate(equity) - equity).max()


reject = np.zeros(len(e), dtype=bool)
rules = []
for y in range(2000, 2027):
    test = year == y
    train = (year < y) & (ready < np.datetime64(f"{y}-01-01"))
    (j, side, cut), (train_gain, train_stop) = choose(train) if train.any() else (
        (-1, "none", np.nan), (np.nan, np.nan))
    if j >= 0:
        values = matrix[test, j]
        reject[test] = values <= cut if side == "le" else values >= cut
    rules.append(dict(year=y, phase="training_baseline" if y == 2000 else "forward",
                      train_n=train.sum(), feature=features[j] if j >= 0 else "", side=side,
                      cut=cut, train_saved_net=train_gain, train_direct_stop_avoided=train_stop))

baseline = schedule(np.ones(len(e), dtype=bool))
filtered = schedule(~reject)
for row in rules:
    mask = year == row["year"]
    skipped = mask & reject
    b, a = mask & baseline, mask & filtered
    removed, added = b & ~a, a & ~b
    saved = -np.minimum(net[skipped], 0).sum()
    missed = np.maximum(net[skipped], 0).sum()
    assert np.isclose(net[mask & ~reject].sum() - net[mask].sum(), saved - missed)
    assert np.isclose(net[a].sum() - net[b].sum(), net[added].sum() - net[removed].sum())
    row.update(candidates=mask.sum(), rejected=skipped.sum(), unfilled=(mask & ~reject & ~filled).sum(),
               simulated_fills=(mask & ~reject & filled).sum(), direct_stop_avoided=direct[skipped].sum(),
               losses_avoided=saved, profits_missed=missed, event_net=net[mask & ~reject].sum(),
               baseline_trades=b.sum(), trades=a.sum(), baseline_net=net[b].sum(), net=net[a].sum(),
               baseline_dd=drawdown(net[b]), dd=drawdown(net[a]),
               removed_booked_net=net[removed].sum(), replacement_booked_net=net[added].sum())

annual = pd.DataFrame(rules)
assert len(annual) == 27 and annual.candidates.sum() == len(e)
previous = pd.read_csv(docs / "limit_loss_audit/annual.csv").query("rule == 'all'")
np.testing.assert_allclose(annual.baseline_net, previous.booked_net_ntd)
np.testing.assert_allclose(annual.baseline_dd, previous.closed_dd_ntd)
annual.to_csv(out / "annual.csv", index=False)
test = annual.query("phase == 'forward'")
fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True, layout="constrained")
x = test.year
axes[0].bar(x - .2, test.losses_avoided / 1e6, .4, label="Losses avoided")
axes[0].bar(x + .2, test.profits_missed / 1e6, .4, label="Profits missed")
axes[0].plot(x, test.direct_stop_avoided / 1e6, color="black", label="Direct-stop lot loss avoided")
axes[0].set_title("Skipped opportunities")
for axis, base, result, title in ((axes[1], "baseline_net", "net", "Net after costs"),
                                 (axes[2], "baseline_dd", "dd", "Closed drawdown")):
    axis.plot(x, test[base] / 1e6, label="No filter")
    axis.plot(x, test[result] / 1e6, label="Prior-years filter")
    axis.set_title(title)
for axis in axes:
    axis.legend()
    axis.set_ylabel("NTD millions")
    axis.grid(axis="y", alpha=.2)
axes[-1].set_xticks(range(2001, 2027, 5))
axes[-1].set_xlabel("Forward validation year (2026 partial)")
fig.savefig(out / "annual.png", dpi=150)
print("RAW", time[0], time[-1], "EVENTS", len(e))
print(test[["year", "feature", "side", "direct_stop_avoided", "losses_avoided",
            "profits_missed", "baseline_net", "net", "baseline_dd", "dd"]].to_string(index=False))
print(test.select_dtypes("number").sum().to_string())
print("positive", (test.net > 0).sum(), "improved", (test.net > test.baseline_net).sum(),
      "max_dd", test.baseline_dd.max(), test.dd.max())
