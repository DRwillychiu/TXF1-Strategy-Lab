from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "rescue_walk"
out.mkdir(exist_ok=True)
rules = pd.read_csv(docs / "continuation_walk/annual.csv").set_index("year")
fields = ["volume", "close_pos", "down_volume", "amplitude", "amplitude_change", "concentration", "down_fraction", "high_age", "support", "reclaim", "speed_pct"]
features = pd.read_csv(docs / "true_false_v2/events.csv",
                       usecols=["i", *[x for x in fields if x != "speed_pct"]])
events = pd.read_csv(docs / "entry_execution/events.csv").query("method == 'limit'")
events = events.merge(features, on="i", validate="one_to_one").sort_values("i")
assert len(events) == 273535
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt",
                  skipinitialspace=True, usecols=["<High>", "<Low>", "<Date>"])
i = events.i.to_numpy()
high = np.lib.stride_tricks.sliding_window_view(raw["<High>"].to_numpy(), 14)[i - 14]
peak = high.max(axis=1)
events["speed_pct"] = 100 * (peak - raw["<Low>"].to_numpy()[i]) / peak / (14 - high.argmax(axis=1))
assert events.loc[events.status.ne("filled"), "net"].eq(0).all()
events = events[events.status.eq("filled")].reset_index(drop=True)
lots = pd.read_csv(docs / "limit_loss_audit/lots.csv", usecols=["i", "bucket", "net"])
stop = lots[lots.bucket.eq("direct_stop")].groupby("i").net.sum()
direct = -events.i.map(stop).fillna(0).to_numpy() * 200
pnl = events.net.to_numpy() * 200
i, end = events.i.to_numpy(), events.exit_i.to_numpy()
years = events.year.to_numpy()
exit_year = pd.to_datetime(raw["<Date>"], format="%Y/%m/%d").dt.year.to_numpy()[end]
reject = np.zeros(len(events), dtype=bool)
for year, rule in rules.dropna(subset=["feature"]).iterrows():
    values = events[rule.feature].to_numpy()
    reject |= (years == year) & (values <= rule.cut if rule.side == "le" else values >= rule.cut)


def book(allowed):
    result = np.zeros(len(events), dtype=bool)
    last = -1
    for k in np.flatnonzero(allowed):
        if i[k] + 1 > last:
            result[k] = True
            last = end[k]
    return result


def dd(values):
    paths = np.cumsum(values, axis=-1)
    shape = (*paths.shape[:-1], 1)
    paths = np.concatenate([np.zeros(shape), paths], axis=-1)
    return (np.maximum.accumulate(paths, axis=-1) - paths).max(axis=-1)


base = book(np.ones(len(events), dtype=bool))
original = book(~reject)
x = events[fields].to_numpy()
description = []
for year in range(2019, 2027):
    for name, mask in (("winner", pnl > 0), ("continuation_stop", (pnl < 0) & (direct > 0))):
        mask = mask & reject & (years == year)
        for j, field in enumerate(fields):
            values = x[mask, j]
            q = np.nanquantile(values, [.25, .5, .75])
            description.append((year, name, field, mask.sum(), np.isfinite(values).sum(), *q))
desc = pd.DataFrame(description, columns=["year", "group", "feature", "n", "valid", "q25", "median", "q75"])
desc.to_csv(out / "rejected_features.csv", index=False)

rescue = np.zeros(len(events), dtype=bool)
selected = {}
pair_selected = {}
for year in rules.index:
    train = reject & (years < year) & (exit_year < year)
    best = 0.0
    if train.sum() < 30:
        continue
    for j, values in enumerate(x[train].T):
        finite = values[np.isfinite(values)]
        if len(finite) < 30:
            continue
        cuts = np.r_[-np.inf, np.unique(np.quantile(finite, [.25, .5, .75])), np.inf]
        training_pnl = pnl[train]
        for left, low in enumerate(cuts[:-1]):
            for high in cuts[left + 1:]:
                inside = (values > low) & (values <= high)
                gain = training_pnl[inside].sum()
                if inside.sum() >= 30 and gain > best:
                    best = gain
                    selected[year] = (j, low, high, gain)
    if year in selected:
        j, low, high, gain = selected[year]
        rescue |= reject & (years == year) & (x[:, j] > low) & (x[:, j] <= high)
    training = x[train]
    cuts = np.nanquantile(training, [.25, .5, .75], axis=0).T
    bins = np.column_stack([np.searchsorted(cut, col, side="left")
                            for cut, col in zip(cuts, training.T)])
    best_pair = 0.0
    for left in range(len(fields)):
        for right in range(left + 1, len(fields)):
            valid = np.isfinite(training[:, left]) & np.isfinite(training[:, right])
            cells = 4 * bins[valid, left] + bins[valid, right]
            gains = np.bincount(cells, weights=pnl[train][valid], minlength=16)
            gains[np.bincount(cells, minlength=16) < 30] = 0
            cell = gains.argmax()
            if gains[cell] > best_pair:
                best_pair = gains[cell]
                pair_selected[year] = (left, right, cell // 4, cell % 4, best_pair)
    if year in pair_selected and year not in selected:
        left, right, lbin, rbin, gain = pair_selected[year]
        lc = np.r_[-np.inf, cuts[left], np.inf]
        rc = np.r_[-np.inf, cuts[right], np.inf]
        rescue |= (reject & (years == year) & (x[:, left] > lc[lbin]) &
                   (x[:, left] <= lc[lbin + 1]) & (x[:, right] > rc[rbin]) &
                   (x[:, right] <= rc[rbin + 1]))
        pair_selected[year] = (fields[left], fields[right], lc[lbin], lc[lbin + 1],
                               rc[rbin], rc[rbin + 1], gain)

new = book(~reject | rescue)
result = []
rng = np.random.default_rng(20261201)
metrics = ["losses_avoided", "profits_missed", "net", "dd", "direct_stop_loss"]
counts = []
for year, rule in rules.iterrows():
    mask = years == year
    b, a, c = base & mask, original & mask, new & mask
    assert b.sum() == rule.baseline_trades and a.sum() == rule.trades
    np.testing.assert_allclose([pnl[a].sum(), dd(pnl[a])], [rule.net, rule.dd])
    picked = mask & rescue
    j, low, high, gain = selected.get(year, (-1, np.nan, np.nan, np.nan))
    counts.append(dict(year=year, feature=fields[j] if j >= 0 else "", low=low, high=high,
                       train_net=gain, rescue_fills=picked.sum(),
                       rescue_positive=np.maximum(pnl[picked], 0).sum(),
                       rescue_losses=-np.minimum(pnl[picked], 0).sum(),
                       new_trades=c.sum(), original_trades=a.sum()))
    if year == 2000:
        continue
    pool = np.flatnonzero(b)
    draws = np.array([np.sort(rng.choice(pool, c.sum(), replace=False)) for _ in range(2000)])
    values = pnl[draws]
    random = [np.minimum(values, 0).sum(axis=1) - np.minimum(pnl[b], 0).sum(),
              np.maximum(pnl[b], 0).sum() - np.maximum(values, 0).sum(axis=1),
              values.sum(axis=1), dd(values), direct[draws].sum(axis=1)]
    observed = []
    for keep in (a, c):
        removed = pnl[b & ~keep]
        observed.append([-np.minimum(removed, 0).sum(), np.maximum(removed, 0).sum(),
                         pnl[keep].sum(), dd(pnl[keep]), direct[keep].sum()])
        np.testing.assert_allclose(pnl[keep].sum() - pnl[b].sum(),
                                   observed[-1][0] - observed[-1][1] + pnl[keep & ~b].sum())
    for name, old, value, dist in zip(metrics, *observed, random):
        q = np.quantile(dist, [.05, .5, .95])
        delta = value - dist if name in ("net", "losses_avoided") else dist - value
        result.append((year, name, old, value, *q, (delta > 1e-6).sum(), c.sum()))

s = pd.DataFrame(result, columns=["year", "metric", "original", "rescue", "p05", "median", "p95",
                                  "wins_vs_random", "random_trades"])
r = pd.DataFrame(counts)
assert len(s) == 130 and len(r) == 27
s.to_csv(out / "annual.csv", index=False)
r.to_csv(out / "rules.csv", index=False)
pair_rules = pd.DataFrame.from_dict(pair_selected, orient="index",
    columns=["left", "right", "left_low", "left_high", "right_low", "right_high", "train_net"])
pair_rules.to_csv(out / "pair_rules.csv", index_label="year")
fig, axes = plt.subplots(5, 1, figsize=(11, 12), sharex=True, layout="constrained")
for axis, metric in zip(axes, metrics):
    d = s[s.metric.eq(metric)]
    axis.fill_between(d.year, d.p05 / 1e6, d.p95 / 1e6, alpha=.2, label="Matched random 5th-95th")
    axis.plot(d.year, d["median"] / 1e6, label="Random median")
    axis.plot(d.year, d.original / 1e6, label="Original filter")
    axis.plot(d.year, d.rescue / 1e6, label="Rescue rule", color="black")
    axis.set_title(metric.replace("_", " ").capitalize())
    axis.set_ylabel("NTD millions")
axes[0].legend(ncol=2)
axes[-1].set_xlabel("Validation year (2026 partial)")
fig.savefig(out / "annual.png", dpi=150)
print(r[r.feature.ne("")].to_string(index=False))
print(pair_rules.to_string())
print(r.loc[r.rescue_fills.gt(0)].to_string(index=False))
print(s.groupby("metric")[["original", "rescue", "wins_vs_random"]].sum().to_string())
print(s[s.year.eq(2026)].to_string(index=False))
print(desc.pivot(index=["year", "feature"], columns="group", values="median").loc[[2019, 2026]].to_string())



