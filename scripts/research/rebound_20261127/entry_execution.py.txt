from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[3]
DOC=ROOT/"docs/research/rebound_20261127"
OUT=DOC/"entry_execution"
OUT.mkdir(exist_ok=True)

def limit_entry(open_price, low, limit, stop):
    if open_price<stop:
        return "open_below_stop",None
    if low>=limit:
        return ("touch_only" if low==limit else "not_reached"),None
    return "filled",min(open_price,limit)

def exits(o,h,l,c,en,end,stop,drop,entry,allow_entry_target,deadline=None):
    total=0.
    final=en
    if deadline is None:
        deadline=en+59
    for divisor in (4,2):
        target=math.ceil(entry+drop/divisor)
        hits=(l[en:end+1]<=stop)
        targets=h[en:end+1]>target
        if not allow_entry_target:
            targets[0]=False
        crossed=np.flatnonzero(hits|targets)
        if len(crossed):
            j=int(crossed[0])+en
            price=min(o[j],stop)-5 if l[j]<=stop else target
        elif end==deadline:
            j,price=end,c[end]-5
        elif end+1<len(o):
            j,price=end+1,o[end+1]-5
        else:
            return np.nan,end
        final=max(final,j)
        total+=price-entry-.35-(entry+price)*.00002
    return total,final

def main():
    assert limit_entry(101,100,100,95)==("touch_only",None)
    assert limit_entry(101,99,100,95)==("filled",100)
    assert limit_entry(99,98,100,95)==("filled",99)
    assert limit_entry(94,93,100,95)==("open_below_stop",None)
    toy=np.array([101.,98.])
    assert exits(toy,np.array([120.,100.]),np.array([94.,97.]),toy,0,1,95,20,100,False)[1]==0
    raw=pd.read_csv(ROOT/".cache/quotes_merged/TXF1_1min_merged_20261125.txt",skipinitialspace=True)
    raw.columns=raw.columns.str.strip(" <>")
    ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
    o,h,l,c=(raw[k].to_numpy(float) for k in ("Open","High","Low","Close"))
    i=np.arange(len(o))
    gap=np.r_[True,np.diff(ts.values)>np.timedelta64(1,"m")]
    endmap=np.minimum.accumulate(np.where(np.r_[gap[1:],True],i,len(o))[::-1])[::-1]
    prior=pd.Series(h).rolling(14).max().shift().to_numpy()
    events=pd.read_csv(DOC/"true_false_v2/events.csv",usecols=["i","year","label","net"])
    rows=[]
    for e in events.itertuples(index=False):
        i=e.i
        en=i+1
        end=min(i+60,endmap[i])
        stop=math.floor(l[i])-1
        for method in ("market","limit"):
            status="missing_next_minute"
            net=0.
            final=i
            fill=None
            if en<=end:
                if method=="limit":
                    status,fill=limit_entry(o[en],l[en],c[i],stop)
                elif o[en]>=stop:
                    status,fill="filled",o[en]+5
                else:
                    status="open_below_stop"
                if fill is not None:
                    net,final=exits(o,h,l,c,en,end,stop,prior[i]-l[i],fill,method=="market" or o[en]<c[i])
            if method=="market":
                assert np.isclose(net,e.net,equal_nan=True)
            rows.append((i,e.year,e.label,method,status,fill,net,final))
    df=pd.DataFrame(rows,columns=["i","year","label","method","status","fill","net","exit_i"])
    assert df.net.notna().all()
    records=[]
    for method,g in df.groupby("method"):
        blocked=-1
        booked=[]
        for row in g.itertuples():
            if row.status=="filled" and row.i+1>blocked:
                booked.append(row.Index)
                blocked=row.exit_i
        df.loc[booked,"booked"]=True
        for year,x in g.groupby("year"):
            b=df.loc[x.index]
            b=b[b.booked==True].sort_values("exit_i")
            pnl=b.net.to_numpy()*200
            equity=np.r_[0,np.cumsum(pnl)]
            statuses=x.status.value_counts()
            records.append(dict(method=method,year=year,candidates=len(x),direct=x.label.eq("direct").sum(),
              filled=statuses.get("filled",0),fill_rate=statuses.get("filled",0)/len(x),
              unfilled=len(x)-statuses.get("filled",0),touch_only=statuses.get("touch_only",0),
              not_reached=statuses.get("not_reached",0),missing=statuses.get("missing_next_minute",0),
              rejected=statuses.get("open_below_stop",0),net_pts=x.net.mean(),net_ntd=x.net.sum()*200,
              booked=len(b),booked_net_ntd=pnl.sum(),closed_drawdown_ntd=(np.maximum.accumulate(equity)-equity).max()))
    a=pd.DataFrame(records)
    assert len(raw)==3844381 and len(a)==54
    assert (a.filled+a.unfilled==a.candidates).all()
    assert (a.touch_only+a.not_reached+a.missing+a.rejected==a.unfilled).all()
    a.to_csv(OUT/"annual.csv",index=False)
    df.to_csv(OUT/"events.csv",index=False)
    fig,axes=plt.subplots(3,1,figsize=(10,8),sharex=True)
    for ax,col,ylabel in zip(axes,["fill_rate","net_pts","closed_drawdown_ntd"],["Fill rate","Net points / candidate","Closed drawdown NTD"]):
        a.pivot(index="year",columns="method",values=col).plot(ax=ax,marker=".")
        ax.set_ylabel(ylabel)
    axes[1].axhline(0,color="black",lw=.7)
    fig.tight_layout()
    fig.savefig(OUT/"annual.png",dpi=150)
    for method,g in a.groupby("method"):
        print(method,g[["candidates","filled","unfilled","touch_only","not_reached","missing","rejected","net_ntd","booked","booked_net_ntd"]].sum().to_dict(),
              "net_points",g.net_ntd.sum()/200/g.candidates.sum(),"positive_years",g.net_ntd.gt(0).sum(),
              "worst_annual_closed_dd",g.closed_drawdown_ntd.max(),flush=True)

if __name__=="__main__":
    main()
