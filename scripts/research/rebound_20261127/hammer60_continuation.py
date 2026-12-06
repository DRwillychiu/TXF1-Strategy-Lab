from itertools import product
from pathlib import Path
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
source = root / "docs/research/rebound_20261127"
supplement = "--supplement" in sys.argv[1:]
prebreak = supplement or "--prebreak" in sys.argv[1:]
out = source / ("hammer60_supplement" if supplement else "hammer60_prebreak" if prebreak else "hammer60_continuation")
out.mkdir(exist_ok=True)
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True,
                  usecols=["<Date>", "<Time>", "<Open>", "<High>", "<Low>", "<Close>", "<TotalVolume>"])
raw.columns = raw.columns.str.strip("<>")
time = pd.DatetimeIndex(pd.to_datetime(raw.Date + " " + raw.Time, format="mixed"))
assert time.is_unique and time.is_monotonic_increasing
ro, rh, rl, rc, volume = (raw[k].to_numpy() for k in ("Open", "High", "Low", "Close", "TotalVolume"))
boundaries = np.flatnonzero(np.r_[True, np.diff(time.values) != np.timedelta64(1, "m"), True])
base = pd.read_csv(source / "hammer60_filter/trades.csv").query("not skip").sort_values("entry")
reference = pd.read_csv(source / "hammer60_filter/annual.csv").query("method=='walk'").set_index("year")
assert len(base) == 196 and base.entry.is_unique and (base.exit.to_numpy()[:-1] < base.entry.to_numpy()[1:]).all()
margin = pd.read_csv(source / "data/processed/tx_margin_history.csv")
margin["at"] = pd.to_datetime(margin.effective, errors="coerce") + pd.Timedelta(hours=13, minutes=46)
margin = margin.dropna(subset=["at", "init_after"]).sort_values("at").drop_duplicates("at", keep="last")
margin_at = margin["at"].to_numpy()
margin_value = margin.init_after.to_numpy()
rules = {f"{shape}_{count}m_{lots}lot": (shape, count, lots)
         for (shape, count), lots in product(
             [("below", 1), ("below", 2), ("below", 3), ("falling", 2), ("falling", 3)], (1, 2))}
tests = {
    "small_bounce": (0, np.less_equal, .5), "large_bounce": (0, np.greater_equal, 1.),
    "fast_fade": (1, np.greater_equal, .1), "slow_fade": (1, np.less_equal, .05),
    "high_volume": (2, np.greater_equal, 1.5), "low_volume": (2, np.less_equal, .8),
}
conditions = {term: (term,) for term in tests}
conditions.update({"+".join(terms): terms for terms in product(
    ("small_bounce", "large_bounce"), ("fast_fade", "slow_fade"), ("high_volume", "low_volume"))})
if prebreak:
    rules = {name: ("below", 1, 1) for name in conditions}
if supplement:
    existing = pd.read_csv(source / "hammer60_prebreak/annual.csv").query("method == 'walk'").set_index("year")
    alerts = {f"near_{band:g}_drop_{span}m_{'volume' if active_volume else 'price'}":
              (band, span, active_volume) for band, span, active_volume in product((.25, .5), (3, 5), (False, True))}
    rules = {"existing": ("below", 1, 1), **{name: ("below", 1, 1) for name in alerts}}
market_open = {"wick_close", "prior_low_close", "short_ma", "gap", "early"}


def cash(entry, price):
    return 200 * (price - entry - .35 - (entry + price) * .00002)


def signal(closes, stop, shape, count):
    for end in range(count - 1, len(closes) - 1):
        window = closes[end - count + 1:end + 1]
        if (window <= stop).all() and (shape == "below" or (np.diff(window) < 0).all()):
            return end
    return None


assert signal(np.array([102, 99, 101, 98, 97, 96]), 100, "falling", 2) == 4
assert signal(np.array([102, 100]), 100, "below", 1) is None


def prebreak_features(trade, event, run_open):
    distance = trade.fill_risk
    bounce = fade = vol_ratio = np.nan
    if event > trade.entry and distance > 0:
        hist = rh[trade.entry:event]
        peak_offset = int(hist.argmax())
        peak = hist[peak_offset]
        bounce = (peak - trade.entry_price) / distance
        fade = (peak - rc[event]) / (event - trade.entry - peak_offset) / distance
    if event - 23 >= run_open:
        prior_med = np.median(volume[event-23:event-3])
        if prior_med > 0:
            vol_ratio = np.mean(volume[event-3:event]) / prior_med
    return bounce, fade, vol_ratio


def accepts(features, terms):
    for term in terms:
        index, comparison, threshold = tests[term]
        if not comparison(features[index], threshold):
            return False
    return True


assert accepts((.4, .12, 1.6), ("small_bounce", "fast_fade", "high_volume"))
assert not accepts((.4, .12, np.nan), ("high_volume",))


def alert_signal(trade, closes, stop, run_open, band, span, active_volume):
    risk_points = trade.fill_risk
    if risk_points <= 0:
        return None
    peak = -np.inf
    for offset, close in enumerate(closes[:-1]):
        event = trade.entry + offset
        if close <= stop:
            break
        peak = max(peak, rh[event])
        if (offset < span or peak - trade.entry_price >= risk_points
                or close - stop > band * risk_points or closes[offset-span] - close < .25 * risk_points):
            continue
        if active_volume:
            if event-22 < run_open:
                continue
            median = np.median(volume[event-22:event-2])
            if median <= 0 or np.mean(volume[event-2:event+1]) < 1.5 * median:
                continue
        return offset
    return None


def marked_path(trade, fills, complete_end):
    entry = trade.entry_price
    final = max(f[0] for f in fills)
    j = np.unique(np.r_[np.arange(trade.entry, min(complete_end, final + 1)), final])
    realized = np.zeros(len(j))
    realized_close = np.zeros(len(j))
    active = np.zeros(len(j), dtype=int)
    active_close = np.zeros(len(j), dtype=int)
    for index, kind, net in fills:
        open_fill = (j > index) | ((j == index) & ((kind in market_open) | (j >= complete_end)))
        realized += open_fill * net
        active += ~open_fill
        realized_close += (j >= index) * net
        active_close += j < index
    opening = realized + active * cash(entry, ro[j] - 5)
    closing = realized_close + active_close * cash(entry, rc[j] - 5)
    high = realized + active * cash(entry, rh[j] - 5)
    low = realized + active * cash(entry, rl[j] - 5)
    return j, opening, closing, high, low


def risk(trades, paths, year):
    equity = 0.
    j, op, close, high, low = [], [], [], [], []
    for row in trades.itertuples():
        idx, a, b, c, d = paths[row.policy, row.entry]
        j.extend(idx)
        op.extend(a + equity)
        close.extend(b + equity)
        high.extend(c + equity)
        low.extend(d + equity)
        equity += row.net
    if not j:
        return dict(mark_dd=0., stress_dd=0., stress_time=pd.NaT, stress_margin=np.nan,
                    margin_status="no_trade")
    op, close, high, low = map(np.asarray, (op, close, high, low))
    marks = np.column_stack((op, close)).ravel()
    closed = (np.maximum.accumulate(np.r_[0., marks])[1:] - marks).reshape(-1, 2).max(axis=1)
    upper = np.maximum.accumulate(np.maximum(0., high)) - low
    indices = np.searchsorted(margin_at, time[j].values, side="right") - 1
    valid = year >= 2020 and (indices >= 0).all()
    caps = margin_value[indices] if valid else np.full(len(indices), np.nan)
    worst = upper.argmax()
    status = ("unverified" if not valid else "exceeded" if (closed > caps).any() else
              "inconclusive" if (upper > caps).any() else "within")
    return dict(mark_dd=closed.max(), stress_dd=upper.max(), stress_time=time[j[worst]],
                stress_margin=caps[worst], margin_status=status)


rows, paths, case_minutes, features_by_trade, all_2025_minutes = [], {}, [], [], []
for x in base.itertuples(index=False):
    entry = x.entry
    stop = x.entry_price - x.fill_risk
    run = np.searchsorted(boundaries, entry, side="right") - 1
    run_open, run_end = boundaries[run:run + 2]
    complete_end = run_open + (run_end - run_open) // 60 * 60
    assert (entry - run_open) % 60 == 0 and entry + 60 <= complete_end
    assert time[entry] == pd.Timestamp(x.entry_time) and x.entry_price == ro[entry] + 5
    original = [(time.get_loc(pd.Timestamp(when)), kind, net) for when, kind, net in
                ((x.first_time, x.first_reason, x.first_net), (x.tail_time, x.tail_reason, x.tail_net))]
    assert x.exit == max(p[0] for p in original)
    np.testing.assert_allclose(sum(p[2] for p in original), x.net, atol=1e-7)
    min_exit = min(p[0] for p in original)
    closes = rc[entry:min(entry + 60, min_exit)]
    if prebreak:
        first = signal(closes, stop, "below", 1)
        features = (np.nan,)*3 if first is None else prebreak_features(x, entry+first, run_open)
        features_by_trade.append(dict(entry=entry, entry_time=x.entry_time, year=x.year,
            group="double_stop" if x.stop_both else "other_break", base_net=x.net,
            break_minute=np.nan if first is None else first+1,
            bounce_risk=features[0], fade_risk_per_minute=features[1], volume_ratio=features[2]))
    if x.year == 2025 and x.stop_both:
        for j in range(entry, entry + 60):
            case_minutes.append(dict(entry=entry, entry_time=x.entry_time, time=time[j], minute=j-entry+1,
                open=ro[j], high=rh[j], low=rl[j], close=rc[j], vol=volume[j], stop=stop))
    if supplement:
        original_rule = existing.loc[x.year, "policy"]
        existing_trigger = first if (first is not None and original_rule != "original"
                                     and accepts(features, conditions[original_rule])) else None
        if x.year == 2025:
            for j in range(entry, entry+60):
                all_2025_minutes.append(dict(entry=entry, time=time[j], minute=j-entry+1,
                    open=ro[j], high=rh[j], low=rl[j], close=rc[j], volume=volume[j], stop=stop,
                    entry_price=x.entry_price))
    for name, (shape, count, lots) in {"original": ("below", 1, 0), **rules}.items():
        trigger = signal(closes, stop, shape, count) if lots else None
        if supplement and lots:
            early = alert_signal(x, closes, stop, run_open, *alerts[name]) if name in alerts else None
            trigger = existing_trigger if early is None else early
        elif prebreak and trigger is not None and not accepts(features, conditions[name]):
            trigger = None
        fills = original.copy()
        price = np.nan
        if trigger is not None:
            fire = entry + trigger + 1
            assert fire < min_exit and fire < entry + 60 and time[fire] - time[fire-1] == pd.Timedelta(minutes=1)
            price = ro[fire] - 5
            for slot in range(lots):
                fills[slot] = (fire, "early", cash(x.entry_price, price))
        if prebreak:
            assert fills[1] == original[1]
        net = sum(p[2] for p in fills)
        diff = net - x.net if trigger is not None else 0.
        rows.append(dict(year=x.year, entry=entry, entry_time=x.entry_time, policy=name,
            epoch=x.exit_year, net=net, delta=diff, base_net=x.net, base_tail_reason=x.tail_reason,
            changed=trigger is not None, signal_minute=trigger+1 if trigger is not None else np.nan,
            early_price=price, early_time=time[entry+trigger+1] if trigger is not None else pd.NaT,
            avoided=max(diff, 0) if x.net < 0 else 0.,
            original_profit_lost=max(x.net-max(net,0),0) if x.net > 0 and trigger is not None else 0.,
            origin_cut=x.tail_reason == "origin" and fills[1][1] == "early",
            origin_lost=max(x.tail_net-fills[1][2],0) if x.tail_reason == "origin" else 0.))
        paths[name, entry] = marked_path(x, fills, complete_end) if trigger is not None or not lots else paths["original", entry]


def totals(g):
    n = len(g)
    net = g.net.to_numpy()
    pos, neg = net[net > 0].sum(), -net[net < 0].sum()
    curve = np.r_[0., net.cumsum()]
    return dict(n=n, net=net.sum(), win=(net > 0).sum()/n if n else np.nan,
                pf=pos/neg if neg else np.inf if pos else np.nan,
                closed_dd=(np.maximum.accumulate(curve)-curve).max(),
                **{col: g[col].sum() for col in
                   ("delta", "changed", "avoided", "original_profit_lost", "origin_cut", "origin_lost")})


d = pd.DataFrame(rows)
if supplement:
    prior = d[d.policy.eq("existing")].set_index("entry")
    d["prior_net"] = d.entry.map(prior.net)
    d["increment"] = np.where(d.policy.eq("original"), 0., d.net - d.prior_net)
    d["added_exit"] = d.policy.isin(alerts) & d.early_time.fillna(pd.Timestamp.max).lt(
        d.entry.map(prior.early_time).fillna(pd.Timestamp.max))
    d["added_profit_lost"] = np.where(d.prior_net.gt(0) & d.added_exit,
        (d.prior_net - d.net.clip(lower=0)).clip(lower=0), 0.)
minute = pd.DataFrame(case_minutes)
assert minute.entry.nunique() == 5 and len(minute) == 300
minute.to_csv(out/"five_minutes.csv", index=False)
selected, training, annual = [], [], []
assert set(base.year).issubset(reference.index)
for year, ref in reference.iterrows():
    hist = d[(d.year < year) & (d.epoch < year) & d.changed]
    if supplement:
        hist = hist[hist.added_exit]
    choices = [(0., 0., 0, "original")]
    if supplement:
        choices = [(0., 0., 0, "existing")]
    measure = "increment" if supplement else "delta"
    for name, g in hist.groupby("policy", sort=False):
        totals_hist = totals(g)
        split = len(g)//2
        earlier, later = g[measure].iloc[:split].sum(), g[measure].iloc[split:].sum()
        eligible = (len(g) >= 6 and g.year.nunique() >= 2 and min(earlier, later) > 0
                    and totals_hist["origin_lost"] <= totals_hist["avoided"])
        if eligible:
            choices.append((-g[measure].sum(), totals_hist["origin_lost"], rules[name][2], name))
        training.append(dict(year=year, policy=name, n=len(g), older_years=g.year.nunique(),
                            first_half=earlier, second_half=later, eligible=eligible, score=g[measure].sum(), **{
                                col: totals_hist[col] for col in ("delta", "avoided", "origin_lost")}))
    control = ("existing", "existing") if supplement else ("original", "original")
    for mode, policy in (control, ("walk", min(choices)[-1])):
        g = d[(d.year == year) & (d.policy == policy)]
        values = totals(g)
        bounds = risk(g, paths, year)
        assert len(g) == ref.n
        if mode == "original":
            np.testing.assert_allclose([values["net"], values["closed_dd"], bounds["stress_dd"]],
                                       [ref.net, ref.closed_dd, ref.stress_dd], atol=1e-7, err_msg=str(year))
        if mode == "existing":
            old = existing.loc[year]
            np.testing.assert_allclose([values["n"], values["net"], values["closed_dd"], bounds["stress_dd"]],
                                       [old.n, old.net, old.closed_dd, old.stress_dd], atol=1e-7, err_msg=str(year))
        if supplement:
            values.update({key: g[key].sum() for key in ("increment", "added_exit", "added_profit_lost")})
        selected.append(g.assign(method=mode))
        annual.append(dict(year=year, method=mode, policy=policy, **values, **bounds))
a = pd.DataFrame(annual)
a.to_csv(out/"annual.csv", index=False)
pd.DataFrame(training).to_csv(out/"training.csv", index=False)
picked = pd.concat(selected)
picked.to_csv(out/"selected_trades.csv", index=False)
cases = d[d.entry.isin(minute.entry.unique())]
cases.to_csv(out/"five_rules.csv", index=False)
diagnosis = []
if prebreak:
    features = pd.DataFrame(features_by_trade)
    features.to_csv(out/"signal_features.csv", index=False)
    eight = features[(features.year == 2025) & features.break_minute.notna()].copy()
    assert len(eight) == 8 and len(eight[eight.group == "double_stop"]) == 5
    eight.to_csv(out/"eight_cases.csv", index=False)
    if supplement:
        six = eight[eight.entry.map(prior.early_time).isna()]
        assert len(six) == 6 and (six.base_net > 0).sum() == 3
        six_minutes = pd.DataFrame(all_2025_minutes)
        six_minutes = six_minutes[six_minutes.entry.isin(six.entry)]
        assert len(six_minutes) == 360
        six_minutes.to_csv(out/"six_minutes.csv", index=False)
        six_rules = d[d.entry.isin(six.entry) & d.policy.ne("original")]
        six_rules.to_csv(out/"six_rules.csv", index=False)
        picked[picked.entry.isin(six.entry)].to_csv(out/"six_selected.csv", index=False)
        fig, axes = plt.subplots(3, 2, figsize=(11, 8), layout="constrained")
        for ax, x in zip(axes.flat, six.itertuples()):
            g = six_minutes[six_minutes.entry.eq(x.entry)]
            ax.plot(g.minute, g.close-g.stop, color="#176655")
            ax.axhline(0, color="#b84a46", linestyle="--")
            ax.axvline(x.break_minute, color="#8796a7", linestyle=":")
            ax.set_title(f"{x.entry_time} | {'winner' if x.base_net > 0 else 'stopped'}")
            ax.set(xlabel="Minute from entry", ylabel="Points above stop")
        fig.savefig(out/"six_paths.png", dpi=150)
    picked[picked.entry.isin(eight.entry)].to_csv(out/"eight_cases_selected.csv", index=False)
    fields = ["bounce_risk", "fade_risk_per_minute", "volume_ratio"]
    diagnostics = eight.groupby("group")[fields].agg(["count", "median", "min", "max"])
    diagnostics.to_csv(out/"eight_summary.csv")
    print(eight.round(4).to_string(index=False))
    print(diagnostics.round(4).to_string())
else:
    for entry,g in minute.groupby("entry"):
        hit = g[g.low <= g.stop].minute.min()
        broken = g[g.close <= g.stop].minute.min()
        x = base.loc[base.entry.eq(entry)].iloc[0]
        bounce = g[g.minute < broken].high.max() - x.entry_price
        first = cases[(cases.entry == entry) & (cases.policy == "below_1m_2lot")].iloc[0]
        diagnosis.append(dict(entry_time=x.entry_time, first_touch_min=hit, first_close_under_min=broken,
            rebound_before_close_break_pts=bounce, original_net=x.net,
            early_time=first.early_time, early_net=first.net, reduced_loss=first.avoided))
    diagnosis = pd.DataFrame(diagnosis)
    diagnosis.to_csv(out/"five_diagnosis.csv", index=False)
fixed = [dict(policy=policy,period=label,**totals(g))
         for policy,part in d.groupby("policy",sort=False)
         for label,g in (("all",part),("ex2026",part[part.year < 2026]),
                         ("2025",part[part.year == 2025]),("2026",part[part.year == 2026]))]
pd.DataFrame(fixed).to_csv(out/"fixed_candidates.csv",index=False)
summary = [dict(method=mode, period=label, **totals(g), **(
               {key: g[key].sum() for key in ("increment", "added_exit", "added_profit_lost")} if supplement else {}))
           for mode, part in picked.groupby("method", sort=False)
           for label,g in (("all", part), ("ex2026", part[part.year < 2026]))]
pd.DataFrame(summary).to_csv(out/"summary.csv", index=False)

fig, axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax, (col,title,scale) in zip(axes.flat, [("net","Net after costs (NTD thousands)",.001),
        ("win","Win rate (%)",100), ("pf","Profit factor",1), ("stress_dd","Minute drawdown upper estimate (NTD thousands)",.001)]):
    for mode,g in a.groupby("method"):
        ax.plot(g.year,g[col].replace(np.inf,np.nan)*scale,label=mode,linestyle="--" if mode=="walk" else "-")
    ax.set_title(title)
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
if prebreak and not supplement:
    fig, axes = plt.subplots(1,3,figsize=(11,4),layout="constrained")
    for ax, field, title in zip(axes, fields, ("Rebound before break", "Giveback speed", "Volume before break")):
        for slot, (group, g) in enumerate(eight.groupby("group")):
            ax.scatter(np.full(len(g), slot), g[field])
        ax.set_xticks([0,1], ["5 stopped", "3 false exits"])
        ax.set_title(title)
        ax.grid(axis="y",alpha=.2)
    fig.savefig(out/"eight_features.png",dpi=150)
    with plt.rc_context({"font.family": ["Microsoft JhengHei", "DejaVu Sans"], "axes.unicode_minus": False}):
        fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
        recent = a[a.year.ge(2025)].pivot(index="year", columns="method", values="net").div(10000)
        recent.rename(columns={"original": "\u539f\u51fa\u5834", "walk": "\u5148\u5e73\u4e00\u53e3"}).plot.bar(
            ax=ax, color=["#8796a7", "#176655"], rot=0)
        ax.axhline(0, color="#404040", linewidth=.75)
        ax.set(xlabel="", ylabel="\u6263\u6210\u672c\u6de8\u5229\uff08\u65b0\u53f0\u5e63\u842c\u5143\uff09", title="\u5148\u5e73\u4e00\u53e3\u6e1b\u5c11\u8667\u640d\uff0c2025 \u5e74\u4ecd\u672a\u8f49\u6b63")
        ax.set_xticks([0, 1], ["2025", "2026 \u81f3 11/25"])
        for bars in ax.containers:
            ax.bar_label(bars, fmt="%.1f", padding=3)
        ax.margins(y=.15)
        fig.savefig(out/"recent_net.png", dpi=150)
fig, axes = plt.subplots(3,2,figsize=(11,8),layout="constrained")
for ax, (entry,g) in zip(axes.flat,minute.groupby("entry")):
    ax.plot(g.minute,g.close,label="1-min close")
    ax.axhline(g.stop.iloc[0],color="firebrick",linestyle="--",label="Original stop level")
    ax.set_title(g.entry_time.iloc[0])
    ax.set_xlabel("Minute from entry")
axes.flat[0].legend()
axes.flat[-1].set_visible(False)
fig.savefig(out/"five_paths.png",dpi=150)
print(a[a.year.ge(2025)].round(3).to_string(index=False))
print(pd.DataFrame(summary).round(3).to_string(index=False))
if not prebreak:
    print(diagnosis.round(2).to_string(index=False))
    print("Five-case reduced loss:", round(diagnosis.reduced_loss.sum(),2))
