from pathlib import Path
import runpy

import matplotlib.pyplot as plt
import pandas as pd

here = Path(__file__).resolve().parent
v = runpy.run_path(str(here/"bullish_volume_walk.py"))
out, r, mc = (v[key] for key in ("out","r","mc"))
selected = v["picked"].query("session=='day' and family=='relative'").copy()
recent = selected[selected.year.ge(2025)].copy()
assert len(recent)==8 and not recent.wave.duplicated().any()
mc_trades = pd.read_csv(out/"hammer_hold_risk_trades.csv",parse_dates=["entry","original_exit"])
for i,x in recent.iterrows():
    overlap = mc_trades[(mc_trades.entry<x.exit)&(mc_trades.original_exit>x.entry)]
    recent.loc[i,"overlapping_hammer"] = "; ".join(overlap.entry.astype(str))
    recent.loc[i,"overlap_minutes"] = sum(
        (min(x.exit,y.original_exit)-max(x.entry,y.entry)).total_seconds()/60 for y in overlap.itertuples())
recent.to_csv(out/"bullish_volume_day_eight.csv",index=False)
recent.groupby("pattern").net.agg(["size","sum"]).to_csv(out/"bullish_volume_day_patterns.csv")
rows = []
for year in range(2000,2027):
    g = selected[selected.year.eq(year)]
    original = v["baseline"](year)
    amount,ratio = r["joint"](original,v["sleeve"](g))
    old_amount,old_ratio = r["joint"](original,original.iloc[:0])
    cut = v["a"].query("year==@year and session=='day' and family=='relative'").rule.item()
    # An unselected threshold is a no-add decision for this deployment test.
    if cut=="None":
        amount,ratio = old_amount,old_ratio
        g = g.iloc[:0]
    rows.append((year,cut,len(g),g.net.sum(),old_amount,old_ratio,amount,ratio))
a = pd.DataFrame(rows,columns=["year","threshold","added","added_net","hammer_mdd","hammer_mdd_pct","total_mdd","total_mdd_pct"])
a.to_csv(out/"bullish_volume_day_annual.csv",index=False)
assert a.query("year>=2025").threshold.astype(float).eq(2.).all()
both = v["sleeve"](recent)
amount,ratio = r["joint"](mc,both)
old_amount,old_ratio = r["joint"](mc,mc.iloc[:0])
base_net = mc.close.iloc[-1]
days = (pd.Timestamp("2026-11-30")-pd.Timestamp("2025-01-01")).days+1
stats = []
for name,increment,dd,pct in (("hammer",0.,old_amount,old_ratio),("hammer_plus_day",recent.net.sum(),amount,ratio)):
    net = base_net+increment
    stats.append((name,net,(1+net/2e6)**(365/days)-1,dd,pct))
s = pd.DataFrame(stats,columns=["method","net","annual","mdd","mdd_pct"])
s.to_csv(out/"bullish_volume_day_combined.csv",index=False)
print(recent[["entry","exit","pattern","ratio","net","overlap_minutes"]].to_string(index=False))
print(a.tail(2).to_string(index=False))
print(s.to_string(index=False))
fig,axes = plt.subplots(2,1,figsize=(11,7),sharex=True,layout="constrained")
axes[0].bar(a.year,a.added_net/1000,color="#176655")
axes[0].axhline(0,color="gray",linewidth=.8)
axes[0].set_ylabel("Added net (NTD thousands)")
axes[1].plot(a.year,a.hammer_mdd_pct*100,label="Original hammer")
axes[1].plot(a.year,a.total_mdd_pct*100,label="With day reversal",linestyle="--")
axes[1].set_ylabel("Total minute drawdown upper bound (%)")
axes[1].legend()
fig.savefig(out/"bullish_volume_day_annual.png",dpi=150)
