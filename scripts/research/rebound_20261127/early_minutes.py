from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(Path(__file__).parent))
from oracle_full import execution
BASE=ROOT/"docs/research/rebound_20261127"
OUT=BASE/"early_minutes"
OUT.mkdir(exist_ok=True)
raw=pd.read_csv(ROOT/".cache/quotes_merged/TXF1_1min_merged_20261125.txt",skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
o,h,l,c=(raw[k].to_numpy(float) for k in ("Open","High","Low","Close"))
idx=np.arange(len(o))
gap=np.r_[True,np.diff(ts.values)>np.timedelta64(1,"m")]
endmap=np.minimum.accumulate(np.where(np.r_[gap[1:],True],idx,len(o))[::-1])[::-1]
prior=pd.Series(h).rolling(14).max().shift().to_numpy()
events=pd.read_csv(BASE/"true_false_v2/events.csv",usecols=["i","year","net","label"])
rows=[]
for e in events.itertuples(index=False):
    i=e.i
    end=min(i+60,endmap[i])
    stop=np.floor(l[i])-1
    for delay in (1,2,3,5):
        en=i+delay
        decision=en-1
        signal=decision<=end and c[decision]>c[decision-1]
        status="missing"
        net=0.
        free=0.
        if en<=end:
            if o[en]<stop:
                status="rejected"
            else:
                status="entered"
                results=[]
                for slip in (0,5):
                    r=execution(o,h,l,c,en,end,l[i],prior[i]-l[i],slip,"B")
                    adj=0.
                    if end<i+60 and r["times"]:
                        adj=(o[end+1]-c[end])*r["times"] if end+1<len(o) else np.nan
                    results.append(r["gross_fill_pts"]+adj if slip==0 else r["net_pts"]+adj*(1-.00002))
                free,net=results
        if delay==1:
            assert np.isclose(net,e.net,equal_nan=True)
        rows.append((i,e.year,e.label,delay,signal,status,free,net))
df=pd.DataFrame(rows,columns=["i","year","label","minute","green_close","status","gross0","net"])
df["signal_net"]=df.net.where(df.green_close,0.)
df["entered"]=df.status.eq("entered")
df["signal_entered"]=df.entered & df.green_close
assert df.groupby("minute").size().eq(len(events)).all()
assert df.groupby("minute").label.apply(lambda s:s.eq("direct").sum()).nunique()==1
def aggregate(g):
    return g.agg(n=("i","size"),filled=("entered","sum"),signal_filled=("signal_entered","sum"),
                 gross0=("gross0","mean"),net=("net","mean"),signal_net=("signal_net","mean"),
                 unknown=("net",lambda s:s.isna().sum()))
a=aggregate(df.groupby(["year","minute"]))
z=aggregate(df.groupby("minute"))
df.to_csv(OUT/"events.csv",index=False)
a.to_csv(OUT/"annual.csv")
z.to_csv(OUT/"summary.csv")
fig,ax=plt.subplots(2,1,figsize=(11,7))
a.net.unstack().plot(ax=ax[0],marker=".",title="Annual B net points per candidate by entry minute")
z[["gross0","net","signal_net"]].plot(ax=ax[1],marker="o",title="Same events: gross and net")
for p in ax: p.axhline(0,color="black",linewidth=.7)
fig.tight_layout()
fig.savefig(OUT/"annual.png",dpi=150)
print(z.to_string())
print("positive years",a[["net","signal_net"]].gt(0).groupby("minute").sum().to_string())
