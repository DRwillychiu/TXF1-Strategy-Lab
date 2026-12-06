from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

d=Path(__file__).resolve().parents[3]/"docs/research/rebound_20261127/true_false_v2"
e=pd.read_csv(d/"events.csv")
e=e[e.year>=2005]
a=pd.read_csv(d/"annual.csv")
rng=np.random.default_rng(991)
for name,g in [("all",e),("selected",e[e.selected]),("matched",e[e.matched])]:
    print(name,len(g), "fill",g.status.eq("entered").sum(),"unknown",g.net.isna().sum(),
          "true",g.label.eq("true").mean(),"fake",g.label.eq("fake").mean(),
          "net",g.net.mean(),"per_fill",g.loc[g.status=="entered","net"].mean())
parts=[]
for flag in ("selected","matched"):
    g=e[e[flag]].dropna(subset=["net"]).groupby("day").net.agg(["sum","size"])
    parts.append(g.add_prefix(flag))
p=pd.concat(parts,axis=1).fillna(0).values
reps=[]
for _ in range(2000):
    x=p[rng.integers(len(p),size=len(p))].sum(axis=0)
    reps.append((x[0]/x[1],x[0]/x[1]-x[2]/x[3]))
print("day_cluster_bonferroni_ci",np.quantile(reps,[.0125,.9875],axis=0).tolist())
piv=a.pivot(index="year",columns="group",values="net")
ax=piv.plot(figsize=(10,4),marker=".",title="B exit: two-contract net points per candidate")
ax.axhline(0,color="black",lw=.8)
ax.set_ylabel("Net points")
ax.figure.tight_layout()
ax.figure.savefig(d/"annual.png",dpi=150)
