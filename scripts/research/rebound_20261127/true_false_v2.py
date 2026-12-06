from pathlib import Path
import sys
import hashlib
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).parent))
from oracle_full import execution, checks
from true_false_rebound import auc

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/"docs/research/rebound_20261127/true_false_v2"
SOURCE=ROOT/".cache/quotes_merged/TXF1_1min_merged_20261125.txt"

def features(o,h,l,c,v,ts):
    minute=ts.hour*60+ts.minute
    night=(minute>=900)|(minute<360)
    cal=ts.normalize()
    observed=cal.where(~night,(ts-pd.Timedelta(hours=6)).normalize())
    # Close an observable day session only when the stream enters night
    # or a new calendar session. No future session lookup.
    completion=~night[:-1] & (night[1:] | (cal[1:]!=cal[:-1]))
    daily=pd.Series(l[~night],index=cal[~night]).groupby(level=0).min()
    prior=daily.reindex(observed,method="ffill").to_numpy()
    # Night uses the just completed calendar day; day uses strictly earlier.
    dayidx=np.searchsorted(daily.index.values,observed.values,side="left")-1
    dayidx[night]=np.searchsorted(daily.index.values,observed.values[night],side="right")-1
    prior=np.where(dayidx>=0,daily.to_numpy()[np.maximum(dayidx,0)],np.nan)
    gap=np.r_[True,np.diff(ts.values)>np.timedelta64(1,"m")]
    idx=np.arange(len(o))
    start=np.maximum.accumulate(np.where(gap,idx,0))
    rng=h-l
    roll=lambda a,k: pd.Series(a).rolling(k)
    high=roll(h,14).max().shift().to_numpy()
    low=roll(l,14).min().shift().to_numpy()
    atr=roll(rng,14).mean().shift().to_numpy()
    vm=roll(v,14).median().shift().to_numpy()
    drop=high-l
    down=c<o
    cand=(idx-start>=14)&(l<low)&(c<np.r_[np.nan,c[:-1]])
    i=np.flatnonzero(cand)
    safe=lambda a,b: np.divide(a,b,out=np.full(len(a),np.nan),where=b>0)
    f=pd.DataFrame(dict(volume=safe(v[i],vm[i]),close_pos=safe(c[i]-l[i],rng[i]),
      down_volume=safe(roll(v*down,14).sum().to_numpy()[i],roll(v,14).sum().to_numpy()[i]),
      amplitude=safe(rng[i],atr[i]),amplitude_change=safe(roll(rng,5).mean().to_numpy()[i],atr[i]),
      concentration=safe(roll(rng,14).max().to_numpy()[i],drop[i]),
      down_fraction=roll(down.astype(float),14).mean().to_numpy()[i],
      high_age=14-np.argmax(np.lib.stride_tricks.sliding_window_view(h,14)[i-14],axis=1),
      support=safe(l[i]-prior[i],atr[i]),
      reclaim=np.where(np.isfinite(prior[i]),(l[i]<prior[i])&(c[i]>=prior[i]),np.nan)),index=i)
    return f,drop,gap,night,atr

def classify(high,low,close,bottom,level,complete):
    seen=False
    for lo,cl in zip(low,close):
        if lo<bottom:
            return "fake" if seen else ("ambiguous" if cl>=level else "direct")
        seen |= cl>=level
    return ("true" if seen else "flat") if complete else "censored"

def main():
    checks()
    assert classify([0],[9],[12],10,12,True)=="ambiguous"
    assert classify([0,0],[10,9],[12,10],10,12,True)=="fake"
    assert classify([0],[9],[10],10,12,False)=="direct"
    assert classify([0],[10],[12],10,12,False)=="censored"
    raw=pd.read_csv(SOURCE,skipinitialspace=True)
    raw.columns=raw.columns.str.strip(" <>")
    ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
    o,h,l,c,v=(raw[x].to_numpy(float) for x in ("Open","High","Low","Close","TotalVolume"))
    f,d,gap,night,atr=features(o,h,l,c,v,ts)
    cols=list(f.columns)
    for i in f.index[np.linspace(0,len(f)-1,5,dtype=int)]:
        args=[x[:i+1] for x in (o,h,l,c,v)]
        truncated=features(*args,ts[:i+1])[0]
        pd.testing.assert_series_equal(f.loc[i],truncated.loc[i])
    cuts=np.flatnonzero(gap)
    rows=[]
    for i in f.index:
        en=i+1
        cut=np.searchsorted(cuts,i,side="right")
        end=min(i+60,len(o)-1,int(cuts[cut])-1 if cut<len(cuts) else len(o)-1)
        label=classify(h[en:end+1],l[en:end+1],c[en:end+1],l[i],l[i]+d[i]/4,end==i+60)
        row=dict(i=i,time=ts[i],year=ts[i].year,day=(ts[i]-pd.Timedelta(hours=6)).date(),label=label,
                 label_end=ts[end],night=int(night[i]),bucket=(ts[i].hour*60+ts[i].minute)//30,
                 relative_atr=atr[i]/c[i],exit_index=i)
        if en>=len(o) or gap[en] or o[en]<np.floor(l[i])-1:
            row.update(net=0.,status="missing_open" if en>=len(o) or gap[en] else "rejected")
        else:
            for slip in (0,5,10):
                r=execution(o,h,l,c,en,end,l[i],d[i],slip,"B")
                net=r["net_pts"]
                if end<i+60 and r["times"]:
                    if end+1==len(o):
                        net=np.nan
                    else:
                        adjustment=(min(o[end+1],np.floor(l[i])-1) if o[end+1]<=np.floor(l[i])-1 else o[end+1])-c[end]
                        net+=r["times"]*adjustment*(1-.00002)
                row[f"net{slip}"]=net
                if slip==5:
                    row.update(net=net,status="entered",exit_index=end+1 if end<i+60 and r["times"] else r["exit_index"])
        rows.append(row)
    df=pd.DataFrame(rows).join(f,on="i")
    df["score"]=np.nan
    df["selected"]=False
    df["matched"]=False
    stats=[]
    rng=np.random.default_rng(121)
    for y in range(2000,2027):
        test=df[df.year==y]
        binary=test[test.label.isin(["true","fake"])]
        for k in cols:
            g=binary.dropna(subset=[k])
            yy=g.label.eq("true")
            stats.append(dict(year=y,feature=k,true=int(yy.sum()),fake=int((~yy).sum()),
                true_mean=g.loc[yy,k].mean(),fake_mean=g.loc[~yy,k].mean(),
                auc=auc(g[k].values,yy.astype(int).values)))
        if y<2005: continue
        train=df[(df.year<y)&(df.label_end<pd.Timestamp(y,1,1))&df.label.isin(["true","fake"])]
        if train.label.nunique()<2: continue
        med=train[cols].median()
        sd=train[cols].std().replace(0,np.nan)
        def z(x): return ((x[cols]-med)/sd).clip(-3,3).fillna(0)
        zz=z(train)
        w=(zz[train.label=="true"].mean()-zz[train.label=="fake"].mean()).clip(-1,1)
        score=(z(test)*w).sum(axis=1)
        selected=score>=(zz*w).sum(axis=1).quantile(.75)
        df.loc[test.index,"score"]=score
        df.loc[test.index,"selected"]=selected
        volbin=np.searchsorted(train.relative_atr.quantile([.25,.5,.75]),test.relative_atr)
        for _,g in test.assign(volbin=volbin,pick=selected).groupby(["night","bucket","volbin"]):
            n=int(g.pick.sum())
            if n: df.loc[rng.choice(g.index,n,replace=False),"matched"]=True
    records=[]
    outcomes=["true","fake","direct","flat","ambiguous","censored"]
    for y in range(2000,2027):
        a=df[df.year==y]
        for name,b in [("all",a),("selected",a[a.selected]),("matched",a[a.matched])]:
            labels=b.label.value_counts()
            records.append(dict(year=y,group=name,raw_rows=int((ts.year==y).sum()),count=len(b),
                **{x:int(labels.get(x,0)) for x in outcomes},entered=int(b.status.eq("entered").sum()),
                net=b.net.mean(),per_fill=b.loc[b.status=="entered","net"].mean(),net0=b.net0.mean(),net10=b.net10.mean()))
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT/"events.csv",index=False)
    pd.DataFrame(stats).to_csv(OUT/"features_by_year.csv",index=False)
    annual=pd.DataFrame(records)
    annual.to_csv(OUT/"annual.csv",index=False)
    assert len(raw)==3844381
    assert (annual[outcomes].sum(axis=1)==annual["count"]).all()
    print("SHA256",hashlib.sha256(SOURCE.read_bytes()).hexdigest(),"rows",len(raw),"candidates",len(df))
    print(df.label.value_counts().to_string())
    for k,s in [("all",df.year>=2005),("selected",df.selected),("matched",df.matched)]:
        g=df[s]
        print(k,len(g),g.net.mean(),g.groupby("year").net.mean().gt(0).sum())
    print("Five prefix checks and four label checks passed")

if __name__=="__main__":
    main()
