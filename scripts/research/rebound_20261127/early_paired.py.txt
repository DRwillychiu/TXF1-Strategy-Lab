from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

d=Path(__file__).resolve().parents[3]/"docs/research/rebound_20261127"
out=d/"early_minutes"
e=pd.read_csv(out/"events.csv")
common=e.groupby("i").entered.all()
g=e[e.i.isin(common[common].index)]
p=g.groupby("minute")[["gross0","net"]].mean()
p["n"]=g.groupby("minute").size()
p.to_csv(out/"common_fills.csv")
print(p.to_string())
s=pd.read_csv(d/"oracle_full/support_annual.csv")
a=s.pivot(index="year",columns="method",values="mean_pts")
ax=a.plot(figsize=(10,4),marker=".",title="Local prior-low strategy variants (not trader returns)")
ax.set_ylabel("Two-contract net points per fill")
ax.axhline(0,color="black",lw=.8)
ax.figure.tight_layout()
ax.figure.savefig(out/"local_trader_variants.png",dpi=150)
