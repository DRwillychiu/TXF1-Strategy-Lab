from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "random_control"
out.mkdir(exist_ok=True)
rules = pd.read_csv(docs / "continuation_walk/annual.csv").set_index("year")
fields = rules.feature.dropna().unique().tolist()
features = pd.read_csv(docs / "true_false_v2/events.csv",
                       usecols=["i", *[x for x in fields if x != "speed_pct"]])
events = pd.read_csv(docs / "entry_execution/events.csv").query("method == 'limit'")
events = events.merge(features, on="i", validate="one_to_one").sort_values("i")
assert len(events) == 273535
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt",
                  skipinitialspace=True, usecols=["<High>", "<Low>"])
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
actual = book(~reject)
rng = np.random.default_rng(20261201)
metrics = ["losses_avoided", "profits_missed", "net", "dd", "retained_direct_stop_loss"]
summary, samples = [], []
for year, rule in rules.iterrows():
    mask = years == year
    b, a = mask & base, mask & actual
    assert b.sum() == rule.baseline_trades and a.sum() == rule.trades
    np.testing.assert_allclose([pnl[b].sum(), dd(pnl[b]), pnl[a].sum(), dd(pnl[a])],
                               [rule.baseline_net, rule.baseline_dd, rule.net, rule.dd])
    if year == 2000:
        continue
    removed, replacement = b & ~a, a & ~b
    pool = np.flatnonzero(b)
    n = int(a.sum())
    draws = np.array([np.sort(rng.choice(pool, n, replace=False)) for _ in range(2000)])
    assert np.all(draws[:, 1:] > draws[:, :-1])
    values = pnl[draws]
    random = pd.DataFrame(dict(
        losses_avoided=np.minimum(values, 0).sum(axis=1) - np.minimum(pnl[b], 0).sum(),
        profits_missed=np.maximum(pnl[b], 0).sum() - np.maximum(values, 0).sum(axis=1),
        net=values.sum(axis=1), dd=dd(values), retained_direct_stop_loss=direct[draws].sum(axis=1)))
    np.testing.assert_allclose(random.net - pnl[b].sum(), random.losses_avoided - random.profits_missed)
    observed = [-np.minimum(pnl[removed], 0).sum(), np.maximum(pnl[removed], 0).sum(),
                pnl[a].sum(), dd(pnl[a]), direct[a].sum()]
    np.testing.assert_allclose(observed[2] - pnl[b].sum(),
                               observed[0] - observed[1] + pnl[replacement].sum())
    for name, value in zip(metrics, observed):
        dist = random[name].to_numpy()
        delta = value - dist if name in {"losses_avoided", "net"} else dist - value
        ties = np.isclose(delta, 0, atol=1e-6, rtol=0)
        q = np.quantile(dist, [.05, .5, .95])
        summary.append(dict(year=year, trades=n, metric=name, filter_value=value,
                            p05=q[0], median=q[1], p95=q[2], wins=((delta > 0) & ~ties).sum(),
                            ties=ties.sum(), draws=len(dist), replacement_trades=replacement.sum(),
                            replacement_net=pnl[replacement].sum()))
    samples.append(random.assign(year=year, draw=np.arange(1, len(random) + 1), trades=n))

s = pd.DataFrame(summary)
r = pd.concat(samples, ignore_index=True)
assert len(s) == 26 * 5 and len(r) == 26 * 2000
s.to_csv(out / "annual_distribution.csv", index=False)
r.to_csv(out / "draws.csv", index=False)
fig, axes = plt.subplots(5, 1, figsize=(11, 12), sharex=True, layout="constrained")
titles = ["Losses avoided", "Profits missed", "Net after costs",
          "Annual closed drawdown", "Direct-stop loss among retained trades"]
for axis, name, title in zip(axes, metrics, titles):
    d = s[s.metric.eq(name)]
    axis.fill_between(d.year, d.p05 / 1e6, d.p95 / 1e6, alpha=.2, label="Random 5th-95th")
    axis.plot(d.year, d["median"] / 1e6, label="Random median")
    axis.plot(d.year, d.filter_value / 1e6, label="Filter", color="black")
    axis.set_title(title)
    axis.set_ylabel("NTD millions")
axes[0].legend(ncol=3)
axes[-1].set_xlabel("Validation year (2026 partial)")
fig.savefig(out / "annual.png", dpi=150)
print(s.groupby("metric").agg(wins=("wins", "sum"), draws=("draws", "sum"),
                              ties=("ties", "sum"), filter_total=("filter_value", "sum"),
                              median_total=("median", "sum")).to_string())
print(s[s.metric.isin(["net", "retained_direct_stop_loss"])].pivot(index="year", columns="metric",
                                                                  values="wins").to_string())
print(s[s.year.eq(2026)].to_string(index=False))
