from itertools import combinations
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

docs = Path(__file__).resolve().parents[3] / "docs/research/rebound_20261127"
out = docs / "reclaim3"
out.mkdir(exist_ok=True)
source = docs / "reclaim_filter"
base = pd.read_csv(source / "annual.csv").query("minute == 3").set_index("year")
t = pd.read_csv(source / "trades.csv").query("minute == 3").sort_values("entry_i").reset_index(drop=True)
assert len(t) == 39 and t.i.is_unique and base.candidates.sum() == 273535
assert (t.entry_i == t.reclaim_i+1).all()
fields = ["volume", "close_pos", "amplitude", "support", "reclaim_close_pos", "reclaim_range",
          "reclaim_buffer", "reclaim_speed", "pullback_depth", "planned_risk", "reclaim_volume"]
values = t[fields].to_numpy()
net = t.net.to_numpy()
stops = t.first_stop.to_numpy()
existing = t.skip.to_numpy()
years = t.year.to_numpy()
new = np.zeros(len(t), dtype=bool)
annual, training = [], []


def cuts(hist):
    conditions = []
    for j in range(len(fields)):
        col = values[hist, j]
        if np.isfinite(col).sum() < 8:
            continue
        for cut in np.unique(np.nanquantile(col, [.25,.5,.75])):
            for side, mask in (("le", col<=cut), ("ge", col>=cut)):
                if np.any(mask):
                    conditions.append((j, side, cut, mask))
    return conditions


def learn(hist):
    candidates = cuts(hist)
    n = hist.sum()
    best = (0., -3)
    answer = ()
    pnl, hit = net[hist], stops[hist]
    for size, combos in ((1, ((v,) for v in candidates)), (2, combinations(candidates,2))):
        for combo in combos:
            if size == 2 and combo[0][0] == combo[1][0]:
                continue
            skip = np.logical_and.reduce([part[3] for part in combo])
            if (skip.sum()*2 > n or (skip & hit).sum() < 3 or np.any(pnl[skip]>0)
                    or pnl[:n//2][skip[:n//2]].sum() >= 0
                    or pnl[n//2:][skip[n//2:]].sum() >= 0):
                continue
            score = (-pnl[skip].sum(), -size)
            if score > best:
                best, answer = score, combo
    return answer, best[0]


for year, old in base.iterrows():
    hist = (years<year) & (t.exit_year.to_numpy()<year)
    current = years==year
    rule, gain = learn(hist) if hist.sum()>=12 else ((), 0.)
    if rule:
        selection = current.copy()
        for j, side, cut, _ in rule:
            selection &= values[:,j]<=cut if side=="le" else values[:,j]>=cut
        new |= selection
    training.append(dict(year=year, train=hist.sum(), rule=" AND ".join(
        f"{fields[j]} {side} {cut:.12g}" for j,side,cut,_ in rule), train_avoided=gain))
    np.testing.assert_allclose(net[current].sum(),old.baseline_net)
    for label, skip in (("original",np.zeros(len(t),dtype=bool)),("existing",existing),("protect",new)):
        dropped = current&skip
        take = current&~skip
        cash = net[take]
        eq = np.r_[0.,cash.cumsum()]
        dd = (np.maximum.accumulate(eq)-eq).max()
        avoided = -np.minimum(0,net[dropped]).sum()
        missed = np.maximum(0,net[dropped]).sum()
        np.testing.assert_allclose(cash.sum()-old.baseline_net,avoided-missed,atol=1e-8)
        if label=="existing":
            np.testing.assert_allclose([take.sum(),cash.sum(),dd,avoided,missed],
                [old.fills,old.net,old.dd,old.losses_avoided,old.profits_missed],atol=1e-8)
        if label=="original":
            np.testing.assert_allclose([take.sum(),dd],[old.baseline_fills,old.baseline_dd])
        annual.append(dict(year=year,method=label,candidates=old.candidates,
            original_fills=current.sum(),fills=take.sum(),no_trade=old.candidates-take.sum(),
            first_stops_avoided=(dropped&stops).sum(),winners_missed=(dropped&(net>0)).sum(),
            losses_avoided=avoided,profits_missed=missed,net=cash.sum(),dd=dd,
            hindsight_max=np.maximum(0,net[current]).sum()))

a = pd.DataFrame(annual)
assert len(a)==81
a.to_csv(out/"annual.csv",index=False)
pd.DataFrame(training).to_csv(out/"training.csv",index=False)
t["new_skip"] = new
t["group"] = np.select([(years==2025)&~existing&(net<0),(years==2026)&~existing&(net>0),
                        (years==2026)&existing&(net>0)],["2025_retained_loss","2026_retained_win",
                                                      "2026_missed_win"],default="other")
t[t.year>=2025].to_csv(out/"recent_trades.csv",index=False)
t.to_csv(out/"trades.csv",index=False)
summary = []
for period, part in (("2003-2026",a.query("year >= 2003")),("2003-2025",a.query("2003 <= year <= 2025"))):
    stats = part.groupby("method").agg(fills=("fills","sum"),avoided=("losses_avoided","sum"),
            missed=("profits_missed","sum"),net=("net","sum"),dd=("dd","max"))
    stats["period"] = period
    summary.append(stats)
    print(stats.round(2).to_string())
pd.concat(summary).to_csv(out/"summary.csv")
print(a.query("year >= 2025").round(2).to_string(index=False))
print(pd.DataFrame(training).tail(2).to_string(index=False))
print(t.query("group != 'other'")[["group","i","net","new_skip","amplitude","reclaim_close_pos",
    "reclaim_speed","planned_risk","reclaim_buffer","volume","close_pos","pullback_depth"]].to_string(index=False))
fig, axes = plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax, (metric,title) in zip(axes.flat,[("losses_avoided","Losses avoided"),("profits_missed","Profits missed"),
                                        ("net","Net after costs"),("dd","Annual closed drawdown")]):
    for label, part in a.query("year >= 2003").groupby("method"):
        ax.plot(part.year,part[metric]/1000,label=label,linestyle="--" if label=="protect" else "-")
    ax.set_title(title)
    ax.set_ylabel("NTD thousands")
    ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out/"annual.png",dpi=150)
fig, axes = plt.subplots(1,2,figsize=(11,4),layout="constrained")
for ax, year in zip(axes,(2025,2026)):
    part = a[a.year.eq(year)]
    ax.bar(part.method,part.net/1000,color=["#64748b","#4d8fbb","#335f4b"])
    ax.axhline(0,color="black",linewidth=.8)
    ax.set_title(str(year))
    ax.set_ylabel("Net after costs (NTD thousands)")
fig.savefig(out/"recent.png",dpi=150)
