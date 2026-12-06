from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

docs = Path(__file__).resolve().parents[3]/"docs/research/rebound_20261127"
out = docs/"hammer60_profit"
out.mkdir(exist_ok=True)
trades = pd.read_csv(docs/"hammer60_exception/trades.csv").query("not base_skip or restored").sort_values("entry")
raw_replay = pd.read_csv(docs/"hammer_minute/trades.csv").query("minutes==60").set_index("entry").loc[trades.entry]
assert len(trades)==219 and trades.entry.is_unique
for field in ("net","first_net","tail_net"):
    np.testing.assert_allclose(trades[field],raw_replay[field],atol=1e-7)
np.testing.assert_allclose(trades.net,trades.first_net+trades.tail_net,atol=1e-7)
known = pd.read_csv(docs/"hammer60_tail/annual.csv").query("method=='original'").set_index("year")


def stats(g):
    cash = g.net.to_numpy()
    win,loss = cash[cash>0].sum(),-cash[cash<0].sum()
    curve = np.r_[0.,cash.cumsum()]
    return dict(n=len(g),first=g.first_net.sum(),tail=g.tail_net.sum(),net=cash.sum(),
                win_rate=(cash>0).mean() if len(g) else np.nan,gross_profit=win,gross_loss=loss,
                pf=win/loss if loss else np.inf if win else np.nan,
                closed_dd=(np.maximum.accumulate(curve)-curve).max())


annual = []
for y,ref in known.iterrows():
    g = trades[trades.year.eq(y)]
    detail = stats(g)
    np.testing.assert_allclose([detail["n"],detail["net"],detail["closed_dd"]],[ref.n,ref.net,ref.closed_dd])
    annual.append(dict(year=y,**detail,minute_stress_dd=ref.stress_dd,
                       origin_count=g.tail_reason.eq("origin").sum()))
a = pd.DataFrame(annual)
a.to_csv(out/"annual.csv",index=False)
parts = {"all":trades,"ex2026":trades[trades.year<2026],
         "2025":trades[trades.year.eq(2025)],"2026":trades[trades.year.eq(2026)]}
reason_rows,stress = [],[]
for period,g in parts.items():
    for reason,part in g.groupby("tail_reason"):
        reason_rows.append(dict(period=period,tail_reason=reason,**stats(part)))
    wins = g[g.net.gt(0)].sort_values(["net","entry"],ascending=[False,True])
    for k in (0,1,3,5):
        removed = wins.head(k)
        keep = g[~g.entry.isin(removed.entry)]
        stress.append(dict(period=period,removed=len(removed),removed_net=removed.net.sum(),**stats(keep)))
b = pd.DataFrame(reason_rows)
b.to_csv(out/"exit_groups.csv",index=False)
s = pd.DataFrame(stress)
s.to_csv(out/"concentration.csv",index=False)
leaders = trades.nlargest(10,"net")[
    ["year","entry_time","first_time","first_reason","first_net","tail_time","tail_reason","tail_net","net"]]
leaders.to_csv(out/"top10.csv",index=False)
print(b.round(2).to_string(index=False))
print(s.round(2).to_string(index=False))
print(leaders.head(3).round(2).to_string(index=False))
fig,axes = plt.subplots(1,2,figsize=(12,4),layout="constrained")
g = a.set_index("year")
g[["first","tail"]].div(1000).plot.bar(ax=axes[0],title="First and tail lot net by year")
axes[0].tick_params(axis="x",labelsize=7)
axes[0].set_ylabel("NTD thousands")
for label,g in s.groupby("period",sort=False):
    axes[1].plot(g.removed,g.net/1000,marker="o",label=label)
axes[1].axhline(0,color="black",linewidth=.8)
axes[1].set(xlabel="Top winners removed",ylabel="NTD thousands",title="Profit concentration stress test")
axes[1].legend()
fig.savefig(out/"profit_sources.png",dpi=150)

decline = pd.read_csv(docs/"hammer60_filter/trades.csv").query("not skip").sort_values("entry")
normalized = pd.read_csv(docs/"hammer60_norm/trades.csv").query("not skip").sort_values("entry")
unfiltered = pd.read_csv(docs/"hammer_minute/trades.csv").query("minutes==60").sort_values("entry")
assert len(decline)==196 and decline.entry.is_unique
decline_replay = unfiltered.set_index("entry").loc[decline.entry]
for field in ("net","first_net","tail_net"):
    np.testing.assert_allclose(decline[field],decline_replay[field],atol=1e-7)
compare = {"unfiltered":unfiltered,"decline_filter":decline,
           "normalized":normalized,"wick_exception":trades}
ranking = []
for name,g in compare.items():
    peak = g.nlargest(1,"net").iloc[0]
    for label,part in (("all",g),("without_top",g[g.entry.ne(peak.entry)]),
                       ("ex2026",g[g.year.lt(2026)]),("2025",g[g.year.eq(2025)]),
                       ("2026",g[g.year.eq(2026)]),
                       ("2026_without_top",g[g.year.eq(2026) & g.entry.ne(peak.entry)])):
        ranking.append(dict(version=name,period=label,top_entry=peak.entry_time,top_net=peak.net,**stats(part)))
r = pd.DataFrame(ranking)
r.to_csv(out/"version_ranking.csv",index=False)
decline_years = []
prior = pd.read_csv(docs/"hammer60_filter/annual.csv").query("method=='walk'").set_index("year")
for y,row in prior.iterrows():
    g = decline[decline.year.eq(y)]
    s0 = stats(g)
    np.testing.assert_allclose([s0["n"],s0["net"],s0["closed_dd"]],[row.n,row.net,row.closed_dd])
    decline_years.append(dict(year=y,**s0,minute_stress_dd=row.stress_dd,
        origin_count=g.tail_reason.eq("origin").sum()))
decline_annual = pd.DataFrame(decline_years)
decline_annual.to_csv(out/"decline_annual.csv",index=False)
fig, ax = plt.subplots(figsize=(11,4),layout="constrained")
ax.bar(decline_annual.year, decline_annual.net.div(1000))
ax.axhline(0,color="black",linewidth=.8)
ax.set_title("60-minute hammer with prior-decline filter")
ax.set_ylabel("Annual net NTD thousands")
fig.savefig(out/"decline_annual.png",dpi=150)
groups = [dict(period=period,tail_reason=reason,**stats(part)) for period,x in
    (("all",decline),("ex2026",decline[decline.year<2026]),("2025",decline[decline.year.eq(2025)]),
     ("2026",decline[decline.year.eq(2026)])) for reason,part in x.groupby("tail_reason")]
pd.DataFrame(groups).to_csv(out/"decline_exit_groups.csv",index=False)
print(r[["version","period","n","net","pf","top_net"]].round(2).to_string(index=False))
print(pd.DataFrame(groups)[["period","tail_reason","n","first","tail","net"]].round(2).to_string(index=False))
fig,ax = plt.subplots(figsize=(11,4),layout="constrained")
r.pivot(index="version",columns="period",values="net")[["all","without_top","ex2026"]].div(1000).plot.bar(ax=ax)
ax.axhline(0,color="black",linewidth=.8)
ax.set_title("Profit concentration across audited 60-minute entries")
ax.set_ylabel("Net NTD thousands")
fig.savefig(out/"version_ranking.png",dpi=150)
