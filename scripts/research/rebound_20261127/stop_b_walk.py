from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "stop_b_walk"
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


source = pd.read_csv(docs / "exit_b_walk/fixed_trades.csv").query("method == 'original_B'")
previous = pd.read_csv(docs / "exit_b_walk/annual.csv").query("method == 'original_B'")
factors = (.5, .75, 1., 1.25, 1.5, 2.)
timing, choices, ledger = [], [], []


def simulate(k, row, factor):
    en = row.entry_i
    deadline = end[k]
    line = stop[k] if factor == 1 else min(row.entry - 1, np.floor(row.entry - factor*(row.entry-stop[k])))
    hit_stop = l[en:deadline+1] <= line
    net, final = 0., en
    reasons = []
    for leg, target in enumerate((row.first_target, row.tail_target), start=1):
        hit_target = h[en:deadline+1] > target
        if o[en] >= c[i[k]]:
            hit_target[0] = False
        hits = np.flatnonzero(hit_stop | hit_target)
        if hits.size:
            j = en + hits[0]
            stopped = bool(hit_stop[hits[0]])
            price = min(o[j], line)-5 if stopped else target
            reason = "stop" if stopped else "target"
            if stopped and factor == 1:
                touches = np.flatnonzero(h[j+1:deadline+1] >= target)
                crossed = np.flatnonzero(h[j+1:deadline+1] > target)
                wait = int(touches[0]+1) if touches.size else np.nan
                later_bar = j+int(wait) if touches.size else None
                trough = l[j:later_bar].min() if later_bar is not None else np.nan
                timing.append(dict(minute=row.minute, year=row.year, i=row.i, leg=leg,
                    stop_i=j, same_bar_touch=h[j] >= target,
                    sequence_unknown=(hit_target[hits[0]] and line < o[j] <= target),
                    wait_touch=wait, wait_cross=int(crossed[0]+1) if crossed.size else np.nan,
                    extra_drop_before_touch=max(0, line-trough) if touches.size else np.nan,
                    extra_drop_before_deadline=max(0, line-l[j:deadline+1].min())))
        elif deadline == i[k]+60:
            j, price, reason = deadline, c[deadline]-5, "timeout"
        else:
            j, price, reason = deadline+1, o[deadline+1]-5, "gap"
        final = max(final, j)
        net += price-row.entry-.35-(row.entry+price)*.00002
        reasons.append(reason)
    return (200*net, final, *reasons, line)


def occupied(enter, finals, eligible):
    take = np.zeros(len(enter), dtype=bool)
    blocked = -1
    for k in np.flatnonzero(eligible):
        if enter[k] > blocked:
            take[k] = True
            blocked = finals[k]
    return take


for minute in (2, 3, 5):
    trades = source[source.minute.eq(minute)].sort_values("entry_i").reset_index(drop=True)
    assert trades.i.is_unique
    ref = previous[previous.minute.eq(minute)].set_index("year")
    indexes = np.searchsorted(i, trades.i)
    np.testing.assert_array_equal(i[indexes], trades.i)
    outcomes = {}
    for factor in factors:
        result = [simulate(k, row, factor) for k, row in zip(indexes, trades.itertuples(index=False))]
        outcomes[factor] = pd.DataFrame(result, columns=["net", "exit", "first", "tail", "stop_price"])
    original = outcomes[1.]
    np.testing.assert_allclose(original.net, trades.net, atol=1e-8)
    np.testing.assert_array_equal(original.exit, trades["last"])
    np.testing.assert_array_equal(original["first"], trades.first_reason)
    np.testing.assert_array_equal(original["tail"], trades.tail_reason)
    latest = times[np.maximum.reduce([r.exit.to_numpy() for r in outcomes.values()])].year
    by_year = trades.year.to_numpy()
    enter = trades.entry_i.to_numpy()
    chosen = original.copy()
    picked = {}
    for y in ref.index:
        train = (by_year < y) & (latest < y)
        score = {}
        for factor, outcome in outcomes.items():
            booked = occupied(enter, outcome.exit, train)
            score[factor] = outcome.net[booked].sum()
            choices.append(dict(minute=minute, year=y, factor=factor, train_trades=booked.sum(),
                                train_net=score[factor]))
        picked[y] = max(factors, key=lambda f: (score[f], -abs(f-1), -f))
        chosen.loc[by_year == y] = outcomes[picked[y]].loc[by_year == y]
    for mode, outcome in (("original_B", original), ("stop_walk", chosen)):
        take = occupied(enter, outcome.exit, np.ones(len(enter), dtype=bool))
        concat = pd.concat([trades[["year", "minute", "i", "entry_i", "entry"]], outcome], axis=1)
        concat["method"], concat["booked"] = mode, take
        ledger.append(concat)
        for y, base in ref.iterrows():
            mask = by_year == y
            r = outcome[mask & take]
            cash = r.net.to_numpy()
            equity = np.r_[0, cash.cumsum()]
            dd = (np.maximum.accumulate(equity) - equity).max()
            if mode == "original_B":
                np.testing.assert_allclose([len(r), cash.sum(), dd, r["first"].eq("target").sum(),
                                            r["tail"].eq("target").sum()],
                                           [base.booked, base.net, base.dd, base.tp1, base.tp2])
            annual.append(dict(minute=minute, year=y, method=mode, factor=1. if mode=="original_B" else picked[y],
                candidates=base.candidates, unfilled=base.unfilled, fixed=mask.sum(), booked=len(r),
                overlap_skipped=(mask & ~take).sum(), fixed_net=outcome.net[mask].sum(),
                first_stop=r["first"].eq("stop").sum(), tail_stop=r["tail"].eq("stop").sum(),
                tp1=r["first"].eq("target").sum(), tp2=r["tail"].eq("target").sum(),
                net=cash.sum(), dd=dd))

a = pd.DataFrame(annual)
d = pd.DataFrame(timing)
assert len(a) == 162
a.to_csv(out / "annual.csv", index=False)
d.to_csv(out / "stopped_legs.csv", index=False)
pd.concat(ledger, ignore_index=True).to_csv(out / "fixed_trades.csv", index=False)
pd.DataFrame(choices).to_csv(out / "training.csv", index=False)


def timing_summary(group_keys):
    return d.groupby(group_keys).agg(stopped=("i", "size"), same=("same_bar_touch", "sum"),
        ambiguous=("sequence_unknown", "sum"), later=("wait_touch", "count"),
        wait_p25=("wait_touch", lambda s: s.quantile(.25)), wait=("wait_touch", "median"),
        wait_p75=("wait_touch", lambda s: s.quantile(.75)),
        extra_p25=("extra_drop_before_touch", lambda s: s.quantile(.25)),
        extra=("extra_drop_before_touch", "median"),
        extra_p75=("extra_drop_before_touch", lambda s: s.quantile(.75)))


timing_summary(["minute", "year", "leg"]).to_csv(out / "timing_annual.csv")
fig, axes = plt.subplots(1, 2, figsize=(12, 4), layout="constrained")
for (minute, leg), group in d.groupby(["minute", "leg"]):
    label = f"{minute} min TP{leg}"
    wait = np.sort(group.wait_touch.dropna())
    axes[0].step(wait, 100*np.arange(1, len(wait)+1)/len(group), label=label)
    extra = np.sort(group.extra_drop_before_touch.dropna())
    axes[1].step(extra, 100*np.arange(1, len(extra)+1)/len(extra), label=label)
axes[0].set(xlabel="Minutes after stop", ylabel="% of stopped lots", title="Later target touches")
axes[1].set(xlabel="Extra decline below stop (points)", ylabel="% of later-touch lots", title="Decline before target touch")
axes[0].legend(ncol=2)
fig.savefig(out / "timing.png", dpi=150)
fig, axes = plt.subplots(4, 3, figsize=(15, 10), sharex=True, layout="constrained")
test = a.query("year >= 2001")
for col, minute in enumerate((2, 3, 5)):
    for row, (metric, title, scale) in enumerate([("first_stop", "First lots stopped", 1),
        ("tp1", "TP1 fills", 1), ("net", "Net after costs (NTD thousands)", .001),
        ("dd", "Closed drawdown (NTD thousands)", .001)]):
        axis = axes[row, col]
        for method, group in test[test.minute.eq(minute)].groupby("method"):
            axis.plot(group.year, group[metric]*scale, label=method.replace("_", " "))
        axis.set_title(f"Minute {minute} | {title}")
        axis.grid(alpha=.2)
axes[0, 0].legend()
fig.savefig(out / "annual.png", dpi=150)
print(timing_summary(["minute", "leg"]).to_string())
print(test.groupby(["minute", "method"]).agg(booked=("booked", "sum"), stops=("first_stop", "sum"),
    tp1=("tp1", "sum"), tp2=("tp2", "sum"), net=("net", "sum"), dd=("dd", "max"),
    fixed_net=("fixed_net", "sum"), positive=("net", lambda x: (x > 0).sum())).to_string())
print(test.query("method == 'stop_walk'").groupby(["minute", "factor"]).size().to_string())
print(test.query("net > 0")[["minute","year","method","booked","net"]].to_string(index=False))



