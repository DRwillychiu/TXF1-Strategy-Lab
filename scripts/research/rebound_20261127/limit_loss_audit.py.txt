from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[3]
d=root/"docs/research/rebound_20261127"
out=d/"limit_loss_audit"
out.mkdir(exist_ok=True)
raw=pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt",skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.DatetimeIndex(pd.to_datetime(raw.Date,format="mixed")+pd.to_timedelta(raw.Time))
o,h,l,c=(raw[k].to_numpy(float) for k in ("Open","High","Low","Close"))
ix=np.arange(len(o))
gap=np.r_[True,np.diff(ts.values)>np.timedelta64(1,"m")]
ends=np.minimum.accumulate(np.where(np.r_[gap[1:],True],ix,len(o))[::-1])[::-1]
prior=pd.Series(h).rolling(14).max().shift().to_numpy()
e=pd.read_csv(d/"entry_execution/events.csv").query("method=='limit'").reset_index(drop=True)
features=pd.read_csv(d/"true_false_v2/events.csv",usecols=["i","close_pos","support","concentration","down_volume","reclaim"])
e=e.merge(features,on="i",validate="one_to_one")
lots=[]
for x in e[e.status=="filled"].itertuples():
    i=x.i
    en=i+1
    end=min(i+60,ends[i])
    stop=math.floor(l[i])-1
    drop=prior[i]-l[i]
    trace=[]
    for div in (4,2):
        target=math.ceil(x.fill+drop/div)
        hits=l[en:end+1]<=stop
        tp=h[en:end+1]>target
        if o[en]>=c[i]: tp[0]=False
        hit=np.flatnonzero(hits|tp)
        slip=0
        if len(hit):
            j=en+int(hit[0])
            if l[j]<=stop:
                reason="stop"
                price=min(o[j],stop)
                slip=5
            else:
                reason,price="target",target
        else:
            j=end if end==i+60 else end+1
            reason="timeout" if j==end else "gap"
            price=c[j] if j==end else o[j]
            slip=5
        tax=(x.fill+price-slip)*.00002
        trace.append((j,reason,price,slip,tax))
    assert max(v[0] for v in trace)==x.exit_i
    total=0.
    for k,(j,reason,price,slip,tax) in enumerate(trace):
        gross=price-x.fill
        net=gross-slip-.35-tax
        total+=net
        tail=k==1 and trace[0][1]=="target"
        bucket=("tail_"+reason) if tail else ("direct_stop" if reason=="stop" and x.label=="direct" else reason)
        giveback=max(0.,trace[0][2]-price) if tail else 0.
        lots.append((i,x.year,k+1,j,bucket,gross,slip,.35,tax,net,giveback))
    assert np.isclose(total,x.net)
q=pd.DataFrame(lots,columns=["i","year","lot","j","bucket","gross","slip","fee","tax","net","giveback_from_tp1"])
assert len(q)==2*e.status.eq("filled").sum()
assert np.isclose(q.net.sum(),e.net.sum())
q.to_csv(out/"lots.csv",index=False)
metrics=["gross","slip","fee","tax","net","giveback_from_tp1"]
loss=q.groupby(["year","bucket"]).agg(lots=("i","size"),**{k:(k,"sum") for k in metrics})
loss.to_csv(out/"loss_annual.csv")
print(q.groupby("bucket")[metrics].sum().round(1).to_string())
# Fixed interpretable screens; team-defined cutoffs are exploratory only.
flags={
    "all":np.ones(len(e),bool),
    "upper_half":e.close_pos.ge(.5),
    "support_not_broken":e.support.ge(0),
    "support_reclaim":e.reclaim.eq(1),
    "concentrated":e.concentration.ge(.5),
    "less_down_volume":e.down_volume.lt(.5),
}
records=[]
for name,flag in flags.items():
    chosen=e[flag]
    blocked=-1
    booked=[]
    for r in chosen[chosen.status=="filled"].itertuples():
        if r.i+1>blocked:
            booked.append(r.Index)
            blocked=r.exit_i
    for year,g in e.groupby("year"):
        mask=np.asarray(flag)[g.index]
        kept=g[mask]
        b=g[g.index.isin(booked)]
        cash=b.net.to_numpy()*200
        equity=np.r_[0,np.cumsum(cash)]
        records.append(dict(rule=name,year=year,n=len(g),kept=len(kept),fills=kept.status.eq("filled").sum(),
            net_per_opportunity=kept.net.sum()/len(g),event_net_ntd=kept.net.sum()*200,
            missed_wins=g[~mask].net.clip(lower=0).sum(),avoided_losses=-g[~mask].net.clip(upper=0).sum(),
            booked=len(b),booked_net_ntd=cash.sum(),closed_dd_ntd=(np.maximum.accumulate(equity)-equity).max()))
a=pd.DataFrame(records)
assert len(a)==162
a.to_csv(out/"annual.csv",index=False)
print(a.groupby("rule").agg(kept=("kept","sum"),fills=("fills","sum"),net=("event_net_ntd","sum"),
  booked_net=("booked_net_ntd","sum"),max_dd=("closed_dd_ntd","max"),positive=("booked_net_ntd",lambda s:s.gt(0).sum())).to_string())
fig,ax=plt.subplots(3,1,figsize=(11,9),sharex=True)
loss.net.unstack(fill_value=0).plot(ax=ax[0],title="B net points by exit component")
a.pivot(index="year",columns="rule",values="net_per_opportunity").plot(ax=ax[1],title="Net points per original candidate")
a.pivot(index="year",columns="rule",values="closed_dd_ntd").plot(ax=ax[2],title="Non-overlap annual closed drawdown (NTD)")
for p in ax: p.axhline(0,color="black",lw=.6)
fig.tight_layout()
fig.savefig(out/"annual.png",dpi=150)
