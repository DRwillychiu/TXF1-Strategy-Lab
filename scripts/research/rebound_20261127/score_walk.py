from pathlib import Path
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
shadow = "--shadow" in sys.argv[1:]
out = docs / ("score_shadow" if shadow else "score_walk")
out.mkdir(exist_ok=True)
rules = pd.read_csv(docs / "continuation_walk/annual.csv").set_index("year")
score_fields = ["close_pos", "volume", "amplitude", "speed_pct", "support"]
fields = list(dict.fromkeys(score_fields + rules.feature.dropna().tolist()))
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
events = events.reset_index(drop=True)
filled = events.status.eq("filled").to_numpy()
lots = pd.read_csv(docs / "limit_loss_audit/lots.csv", usecols=["i", "bucket", "net"])
stop = lots[lots.bucket.eq("direct_stop")].groupby("i").net.sum()
direct = -events.i.map(stop).fillna(0).to_numpy() * 200
pnl = events.net.to_numpy() * 200
i, end = events.i.to_numpy(), events.exit_i.to_numpy()
years = events.year.to_numpy()
ready = np.maximum(end, np.minimum(i + 1, len(raw) - 1))
exit_year = pd.to_datetime(raw["<Date>"], format="%Y/%m/%d").dt.year.to_numpy()[ready]
reject = np.zeros(len(events), dtype=bool)
for year, rule in rules.dropna(subset=["feature"]).iterrows():
    values = events[rule.feature].to_numpy()
    reject |= (years == year) & (values <= rule.cut if rule.side == "le" else values >= rule.cut)


def book(allowed):
    result = np.zeros(len(events), dtype=bool)
    last = -1
    for k in np.flatnonzero(allowed & filled):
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
x = events[score_fields].to_numpy()
rescue = np.zeros(len(events), dtype=bool)
selected, weights = {}, []
for year in rules.index:
    train = reject & (years < year) & (exit_year < year)
    test = reject & (years == year)
    if train.sum() < 30:
        continue
    sample = x[train]
    center = np.nanmedian(sample, axis=0)
    sample = np.where(np.isfinite(sample), sample, center)
    scale = sample.std(axis=0)
    scale[scale == 0] = 1.0
    design = np.clip((sample - center) / scale, -5, 5)
    design_mean = design.mean(axis=0)
    centered = design - design_mean
    target = pnl[train]
    slope = np.linalg.solve(centered.T @ centered + np.eye(len(score_fields)) * len(sample) * .01,
                            centered.T @ (target - target.mean()))
    intercept = target.mean() - design_mean @ slope
    score = design @ slope + intercept
    best_gain = 0.0
    for fraction in [.01, .02, .05, .10, .20]:
        cut = np.quantile(score, 1 - fraction)
        upper = score >= cut
        gain = target[upper].sum()
        if upper.sum() >= 30 and gain > best_gain:
            best_gain = gain
            selected[year] = (cut, gain)
    if shadow:
        cut = np.quantile(score, .99)
        selected[year] = (cut, target[score >= cut].sum())
    weights.append(dict(year=year, train_n=train.sum(), intercept=intercept,
                        best_tail_net=max(target[score >= np.quantile(score, 1-f)].sum()
                                          for f in [.01, .02, .05, .10, .20]),
                        **dict(zip(score_fields, slope))))
    if year in selected:
        values = np.where(np.isfinite(x[test]), x[test], center)
        test_score = np.clip((values - center) / scale, -5, 5) @ slope + intercept
        rescue[test] = test_score >= selected[year][0]
pd.DataFrame(weights).to_csv(out / "weights.csv", index=False)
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
    cut, gain = selected.get(year, (np.nan, np.nan))
    counts.append(dict(year=year, cut=cut,
                       train_net=gain, rescue_fills=(picked & filled).sum(),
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
print(r.loc[r.cut.notna()].to_string(index=False))
print(s.groupby("metric")[["original", "rescue", "wins_vs_random"]].sum().to_string())
print(s[s.year.eq(2026)].to_string(index=False))

