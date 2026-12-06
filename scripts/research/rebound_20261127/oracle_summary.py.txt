"""Summarize yearly oracle results and matched descriptive controls."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[3]
DOC=ROOT/"docs/research/rebound_20261127"
OUT=DOC/"oracle_full"
events=pd.read_csv(OUT/"events.csv")
trades=pd.read_csv(OUT/"trades.csv")
base=trades[(trades.gap_limit==1)&(trades.delay==1)&(trades.slip==5)]
ev=events[(events.gap_limit==1)&(events.status=="eligible")]
years=list(range(2000,2027))
main=base[base.scale==.005]
annual=main.groupby(["year","plan"]).net_pts.mean().unstack().reindex(years)
annual["n"]=main[main.plan=="A"].groupby("year").size()
annual.to_csv(OUT/"annual_primary.csv",encoding="utf-8-sig")
metrics=[]
for (scale,plan),g in base.groupby(["scale","plan"]):
    y=g.groupby("year").net_pts.mean()
    metrics.append(dict(scale=scale,plan=plan,n=len(g),mean=g.net_pts.mean(),median=g.net_pts.median(),
                        win_rate=g.net_pts.gt(0).mean(),worst=g.net_pts.min(),positive_years=int((y>0).sum()),
                        observed_years=len(y),fee=g.fee_pts.mean(),tax=g.tax_pts.mean(),
                        ambiguity=int(g.ambiguity.sum()),stop_lots=int(g.stops.sum())))
pd.DataFrame(metrics).to_csv(OUT/"plan_metrics.csv",index=False,encoding="utf-8-sig")
geo=ev.groupby("scale").agg(n=("low_index","size"),median_jump=("entry_jump","median"),
    median_upper=("upper_net60","median"),median_mfe=("mfe60","median"),
    median_pullback=("mae_before_best","median"),p95_pullback=("mae_before_best",lambda s:s.quantile(.95)),
    lost_to_cost=("upper_net60",lambda s:s.le(0).mean()),truncated=("window_truncated","mean"))
geo.to_csv(OUT/"geometry_metrics.csv",encoding="utf-8-sig")
# Matched same uninterrupted segment, equal available horizon and direction mirror.
raw=pd.read_csv(next((ROOT/".cache/quotes_merged").glob("*.txt")),skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
o,h,l,c=(raw[x].to_numpy(float) for x in ("Open","High","Low","Close"))
gaps=np.r_[0,np.diff(ts.values).astype("timedelta64[m]").astype(int)]
starts=np.r_[0,np.flatnonzero(gaps>1)]
ends=np.r_[starts[1:],len(raw)]
rng=np.random.default_rng(11302026)
control=[]
for row in ev.itertuples():
    en=int(row.entry_index)
    end=int(row.end_index)
    length=end-en+1
    segment=np.searchsorted(starts,en,side="right")-1
    rand=int(rng.integers(starts[segment],ends[segment]-length+1))
    price=o[rand]+5
    exit_price=c[rand+length-1]-5
    random_net=exit_price-price-.35-(price+exit_price)*.00002
    oracle_exit=c[end]-5
    oracle_net=oracle_exit-(o[en]+5)-.35-(o[en]+5+oracle_exit)*.00002
    high_index=int(row.prior_high_index)
    short_start=high_index+1
    short_end=min(short_start+59,ends[np.searchsorted(starts,short_start,side="right")-1]-1)
    short_net=np.nan
    if short_start<len(raw) and gaps[short_start]==1 and short_end>=short_start:
        entry_short=o[short_start]-5
        exit_short=c[short_end]+5
        short_net=entry_short-exit_short-.35-(entry_short+exit_short)*.00002
    control.append(dict(scale=row.scale,year=row.year,low_index=row.low_index,oracle_net=oracle_net,
                        random_net=random_net,short_high_net=short_net,matched_horizon=length))
controls=pd.DataFrame(control)
controls.groupby(["scale","year"])[["oracle_net","random_net","short_high_net"]].agg(["count","mean","median"]).to_csv(OUT/"annual_controls.csv",encoding="utf-8-sig")
# Join outcomes for the same event, to compare scale-outs without changing entries.
paired=main.pivot(index="low_index",columns="plan",values="net_pts")
paired["B_minus_A"]=paired.B-paired.A
paired["C_minus_A"]=paired.C-paired.A
paired.to_csv(OUT/"paired_plans.csv",encoding="utf-8-sig")
worst=main.nsmallest(6,"net_pts").merge(ev[ev.scale==.005][["low_index","low_time","confirmation_time","drop_pts"]],on="low_index")
worst.to_csv(OUT/"worst_examples.csv",index=False,encoding="utf-8-sig")
fig,axes=plt.subplots(2,1,figsize=(12,8),layout="constrained")
annual[["A","B","C"]].plot.bar(ax=axes[0])
axes[0].set_ylabel("Net points per 2-contract event")
axes[0].set_title("Known-low entries: exit plans by year (0.5% reversal)")
axes[0].axhline(0,color="black",lw=.7)
axes[1].bar(annual.index.astype(str),annual.n,color="#4c78a8")
axes[1].set_ylabel("Events")
axes[1].tick_params(axis="x",rotation=90)
axes[1].set_title("Every provided year is reported; 2026 ends Nov 25")
fig.savefig(OUT/"annual_plans.png",dpi=150)
plt.close(fig)
print("geometry",geo.round(3).to_string())
print("plans",pd.DataFrame(metrics).round(3).to_string(index=False))
print("annual",annual.round(3).to_string())
print("paired differences",paired[["B_minus_A","C_minus_A"]].mean().to_dict())
print("controls",controls.groupby("scale")[["oracle_net","random_net","short_high_net"]].mean().round(3).to_string())
print("worst",worst[["low_time","confirmation_time","plan","net_pts","drop_pts"]].to_string(index=False))

