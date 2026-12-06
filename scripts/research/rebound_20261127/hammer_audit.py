from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

docs = Path(__file__).resolve().parents[3]/"docs/research/rebound_20261127"
out = docs/"hammer"
margin = pd.read_csv(docs/"data/processed/tx_margin_history.csv")
margin["date"] = pd.to_datetime(margin.effective,format="%Y-%m-%d",errors="coerce")
known = margin.dropna(subset=["date","init_after"]).sort_values("date")
annual = pd.read_csv(out/"annual.csv")
summary = pd.read_csv(out/"summary.csv")
checks = []
for year,last in [(2025,"2025-12-31"),(2026,"2026-11-25")]:
    start = pd.Timestamp(year,1,1)
    opening = known.loc[known.date<start,"init_after"].iloc[-1]
    changes = known[known.date.between(start,last)]
    minimum = min([opening,*changes.init_after,*changes.init_before.dropna()])
    maximum = max([opening,*changes.init_after,*changes.init_before.dropna()])
    r = annual[annual.year.eq(year)].copy()
    assert len(r)==133
    r["margin_min"],r["margin_max"] = minimum,maximum
    r["margin_check"] = "inconclusive"
    r.loc[r.stress_dd.le(minimum)&r.trades.gt(0),"margin_check"] = "passes_conservative"
    r.loc[r.closed_dd.gt(maximum),"margin_check"] = "fails"
    r.loc[r.trades.eq(0),"margin_check"] = "no_trade"
    r["all_pass"] = r.win_rate.ge(.5)&r.pf.ge(1.5)&r.net.gt(0)&r.margin_check.eq("passes_conservative")
    checks.append(r)
    print(year,minimum,maximum,"win_pf",int((r.win_rate.ge(.5)&r.pf.ge(1.5)).sum()),
          "all",r.all_pass.sum())
    print(r.sort_values("net",ascending=False)[["minutes","variant","trades","net","win_rate","pf",
        "closed_dd","stress_dd","margin_check"]].head(5).round(3).to_string(index=False))
audit = pd.concat(checks)
audit.to_csv(out/"recent_margin_check.csv",index=False)
print("BOTH YEARS",audit[audit.all_pass].groupby(["minutes","variant"]).year.nunique().eq(2).sum())
transactions = pd.read_csv(out/"trades.csv",usecols=["minutes","variant","year","exit_year","net"])
transactions["ready"] = transactions[["year","exit_year"]].max(axis=1)
transactions["win"] = transactions.net.gt(0)
transactions["gain"] = transactions.net.clip(lower=0)
transactions["loss"] = -transactions.net.clip(upper=0)
snapshots = pd.read_csv(out/"walk.csv").set_index("year")
for year in range(2000,2027):
    stats = transactions[transactions.ready<year].groupby(["minutes","variant"]).agg(
        n=("net","size"),wins=("win","sum"),gain=("gain","sum"),loss=("loss","sum"),net=("net","sum"))
    qualified = stats[(stats.n>=30)&(stats.wins*2>=stats.n)&(stats.gain>=1.5*stats.loss)&(stats.net>0)]
    if qualified.empty:
        assert snapshots.loc[year,"variant"]=="none"
    else:
        key = qualified.net.idxmax()
        assert (snapshots.loc[year,"minutes"],snapshots.loc[year,"variant"])==key
print("WALK VERIFIED WITH INCLUSIVE WIN RATE",len(snapshots))
best = summary.query("period=='all'").sort_values("net",ascending=False).iloc[0]
best_annual = annual[annual.minutes.eq(best.minutes)&annual.variant.eq(best.variant)]
print("BEST ALL",best_annual.query("year>=2025")[["year","trades","net","win_rate","pf","closed_dd","stress_dd"]]
      .round(3).to_string(index=False))
fig,axes = plt.subplots(2,1,figsize=(11,6),sharex=True,layout="constrained")
for ax,metric,title in zip(axes,("net","closed_dd"),("Net after costs","Closed drawdown")):
    ax.bar(best_annual.year,best_annual[metric]/1000)
    ax.set_title(f"{int(best.minutes)}-minute full-history leader | {title}")
    ax.set_ylabel("NTD thousands")
fig.savefig(out/"annual_leader.png",dpi=150)
