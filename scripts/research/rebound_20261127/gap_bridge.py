from pathlib import Path
import math
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0,str(Path(__file__).parent))
from oracle_full import execution

ROOT=Path(__file__).resolve().parents[3]
D=ROOT/"docs/research/rebound_20261127"
OUT=D/"gap_bridge"
OUT.mkdir(exist_ok=True)
raw=pd.read_csv(ROOT/".cache/quotes_merged/TXF1_1min_merged_20261125.txt",skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
o,h,l,c=(raw[x].to_numpy(float) for x in ("Open","High","Low","Close"))
gap=np.r_[True,np.diff(ts.values)>np.timedelta64(1,"m")]
idx=np.arange(len(o))
start=np.maximum.accumulate(np.where(gap,idx,0))
endmap=np.minimum.accumulate(np.where(np.r_[gap[1:],True],idx,len(o))[::-1])[::-1]
past_hi=pd.Series(h).rolling(14).max().shift().to_numpy()
past_lo=pd.Series(l).rolling(14).min().shift().to_numpy()
prev=np.r_[np.nan,c[:-1]]
old=pd.read_csv(D/"true_false_v2/events.csv")
valid_day=(ts-pd.Timedelta(hours=6)).normalize()<=ts[(ts.hour>=6)&(ts.hour<15)][-1].normalize()
short_ids=np.flatnonzero((idx-start>=14)&(h>past_hi)&(c>prev))
long_ids=np.flatnonzero((idx-start>=14)&(l<past_lo)&(c<prev))
assert np.array_equal(long_ids,old.i.to_numpy())
oracle=pd.read_csv(D/"oracle_full/events.csv").query("gap_limit==1 and scale==0.005 and status=='eligible'")
oracle=oracle.set_index("low_index")
ledger=[]

def fill(i,en,direction,slip,record=None):
    end=min(i+60,endmap[i])
    floor=math.floor(l[i] if direction==1 else -h[i])-1
    drop=past_hi[i]-l[i] if direction==1 else h[i]-past_lo[i]
    if en>end or gap[en] or o[en]*direction<floor:
        return 0.,0.,0.,i
    buy=o[en]*direction+slip
    targets=[math.ceil(buy+drop/k) for k in (4,2)]
    result=[]
    for lot,t in enumerate(targets,1):
        price=np.nan
        why="unknown"
        exit_i=end
        for j in range(en,end+1):
            lo,hi=(l[j],h[j]) if direction==1 else (-h[j],-l[j])
            if lo<=floor:
                price=min(o[j]*direction,floor)-slip
                exit_i,why=j,"stop"
                break
            if hi>t:
                price=t
                exit_i,why=j,"limit"
                break
        else:
            if end==i+60:
                price,why=c[end]*direction-slip,"timeout"
            elif end+1<len(o):
                exit_i=end+1
                price,why=o[exit_i]*direction-slip,"gap_open"
        tax=(abs(buy)+abs(price))*.00002
        result.append((price-buy,.35,tax,exit_i))
        if record is not None:
            ledger.append(dict(side=direction,signal=str(ts[i]),lot=lot,entry=str(ts[en]),
                entry_price=buy*direction,exit=str(ts[exit_i]),exit_price=price*direction,
                reason=why,fee=.35,tax=tax,net=price-buy-.35-tax))
    return tuple(np.sum([r[k] for r in result]) for k in range(3))+(max(r[3] for r in result),)

# Compare traced B against the previous engine, including its gap proxy.
for i in old[old.status=="entered"].i.iloc[::1000]:
    g,f,t,_=fill(i,i+1,1,5)
    assert np.isclose(g-f-t,old.loc[old.i==i,"net"].iloc[0],equal_nan=True)

rows=[]
for side,ids in ((1,long_ids),(-1,short_ids)):
    blocked=-1
    for i in ids:
        g,f,t,exit_i=fill(i,i+1,side,5,True)
        entered=exit_i>i
        nonoverlap=entered and i+1>blocked
        if nonoverlap: blocked=exit_i
        row=dict(i=i,year=ts[i].year,side=side,net=g-f-t,entered=entered,
                 nonoverlap=nonoverlap,nonoverlap_net=(g-f-t if nonoverlap else 0))
        if side==1:
            row["free_early"]=fill(i,i+1,1,0)[0]
            if i in oracle.index:
                signal=int(ts.get_indexer([pd.Timestamp(oracle.at[i,"confirmation_time"])])[0])
                delayed=signal+1
                row["pair"]=True
                row["free_late"]=fill(i,delayed,1,0)[0]
                gg,ff,tt,_=fill(i,delayed,1,5)
                row.update(slipped_late=gg,late_fee=ff,late_tax=tt,late_net=gg-ff-tt,
                           delay=signal-i,late_entered=int(fill(i,delayed,1,5)[3]>i))
        rows.append(row)
df=pd.DataFrame(rows)
df.to_csv(OUT/"events.csv",index=False)
pd.DataFrame(ledger).to_csv(OUT/"lots.csv",index=False)
annual=[]
for y in range(2000,2027):
    a=df[(df.year==y)&(df.side==1)]
    m=df[(df.year==y)&(df.side==-1)]
    p=a[a.pair==True].dropna(subset=["free_early","free_late","slipped_late","late_net"])
    annual.append(dict(year=y,long_n=len(a),short_n=len(m),pair_n=len(p),
        long_net=a.net.mean(),short_net=m.net.mean(),
        long_nonoverlap_n=int(a.nonoverlap.sum()),short_nonoverlap_n=int(m.nonoverlap.sum()),
        long_nonoverlap_net=a.nonoverlap_net.mean(),short_nonoverlap_net=m.nonoverlap_net.mean(),
        baseline=a.free_early.mean(),selection=p.free_early.mean()-a.free_early.mean(),
        delay=(p.free_late-p.free_early).mean(),slippage=(p.slipped_late-p.free_late).mean(),
        fee=-p.late_fee.mean(),tax=-p.late_tax.mean(),late_net=p.late_net.mean()))
a=pd.DataFrame(annual)
z=a.dropna(subset=["late_net"])
assert np.allclose(z[["baseline","selection","delay","slippage","fee","tax"]].sum(axis=1),z.late_net)
a.to_csv(OUT/"annual.csv",index=False)
fig,ax=plt.subplots(2,1,figsize=(11,7),sharex=True)
a.set_index("year")[["selection","delay","slippage","fee","tax"]].plot(ax=ax[0],marker=".")
a.set_index("year")[["long_net","short_net","long_nonoverlap_net","short_nonoverlap_net"]].plot(ax=ax[1],marker=".")
for pane in ax: pane.axhline(0,color="black",linewidth=.7); pane.set_ylabel("Two-contract points")
fig.tight_layout()
fig.savefig(OUT/"annual.png",dpi=150)
samples=[]
for label,g in old.groupby("label"):
    i=int(g.iloc[len(g)//2].i)
    for j in range(max(0,i-14),min(len(raw),i+61)):
        samples.append(dict(label=label,signal=str(ts[i]),time=str(ts[j]),O=o[j],H=h[j],L=l[j],C=c[j],V=raw.TotalVolume.iloc[j]))
pd.DataFrame(samples).to_csv(OUT/"raw_samples.csv",index=False)
p=df[df.pair==True].dropna(subset=["free_early","free_late","slipped_late","late_net"])
print("counts",len(long_ids),len(short_ids),len(p),"oracle",len(oracle))
print("bridge",df[df.side==1].free_early.mean(),p[["free_early","free_late","slipped_late","late_fee","late_tax","late_net","late_entered","delay"]].mean().to_dict())
print(df.groupby("side").agg(n=("i","size"),net=("net","mean"),nonoverlap_n=("nonoverlap","sum"),nonoverlap_mean=("nonoverlap_net","mean")).to_string())
