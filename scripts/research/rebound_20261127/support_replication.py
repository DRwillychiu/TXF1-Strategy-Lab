"""Local translation of prior-low fade versus reclaim. Parameters are research proposals."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).parent))
from oracle_full import execution

ROOT=Path(__file__).resolve().parents[3]
DOC=ROOT/"docs/research/rebound_20261127"
OUT=DOC/"oracle_full"
raw=pd.read_csv(next((ROOT/".cache/quotes_merged").glob("*.txt")),skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
o,h,l,c=(raw[x].to_numpy(float) for x in ("Open","High","Low","Close"))
minute=ts.hour*60+ts.minute
night=(minute>=900)|(minute<360)
calendar=ts.values.astype("datetime64[D]")
day_dates=np.unique(calendar[~night])
night_base=(ts.values-np.timedelta64(6,"h")).astype("datetime64[D]")
td=np.searchsorted(day_dates,calendar)
td[night]=np.searchsorted(day_dates,night_base[night],side="right")
valid_day=td<len(day_dates)
gap=np.r_[0,np.diff(ts.values).astype("timedelta64[m]").astype(int)]
segment=np.cumsum(gap>1)
starts=np.r_[0,np.flatnonzero(gap>1)]
ends=np.r_[starts[1:],len(raw)]
seg_end=np.repeat(ends,np.diff(np.r_[starts,len(raw)]))
prev_close=np.r_[np.nan,c[:-1]]
tr=np.maximum(h-l,np.maximum(np.abs(h-prev_close),np.abs(l-prev_close)))
atr=pd.Series(tr).groupby(segment).transform(lambda s:s.rolling(14,min_periods=14).mean().shift(1)).to_numpy()
daily_low=pd.Series(l[valid_day]).groupby(td[valid_day]).min().shift(1)
prior_low=daily_low.reindex(td).to_numpy()
candidate=(l<prior_low)&(prev_close>=prior_low)&np.isfinite(atr)&valid_day
seen=set()
events=[]
for i in np.flatnonzero(candidate):
    if int(td[i]) in seen:
        continue
    seen.add(int(td[i]))
    level=prior_low[i]
    stop=np.floor(level-atr[i])
    finish=min(i+60,seg_end[i]-1)
    reclaim=np.flatnonzero(c[i:finish+1]>=level)
    right=i+int(reclaim[0]) if len(reclaim) else -1
    for name,signal in (("touch",i),("reclaim",right)):
        rec=dict(year=int(ts[i].year),signal=str(ts[i]),day=str(day_dates[td[i]]),
                 method=name,level=level,stop=stop,atr=atr[i])
        if signal<0:
            rec["status"]="no_reclaim"
        else:
            en=signal+1
            if en>=len(raw) or gap[en]!=1:
                rec["status"]="no_next_minute"
            elif l[i:signal+1].min()<=stop and name=="reclaim":
                rec["status"]="stop_broken_before_reclaim"
            elif o[en]<stop:
                rec["status"]="open_below_stop"
            else:
                risk=o[en]+5-stop
                end=min(en+59,seg_end[en]-1)
                result=execution(o,h,l,c,en,end,stop+1,4*risk,5,"B")
                rec.update(result,status="entered",entry_index=en,risk=risk)
        events.append(rec)
df=pd.DataFrame(events)
observed_days=pd.DataFrame({"day_index":np.unique(td[valid_day])})
observed_days["day"]=observed_days.day_index.map(lambda x:str(day_dates[x]))
observed_days["has_candidate"]=observed_days.day_index.isin(seen)
observed_days.to_csv(OUT/"support_all_days.csv",index=False,encoding="utf-8-sig")
df.to_csv(OUT/"support_events.csv",index=False,encoding="utf-8-sig")
df.groupby(["year","method","status"]).size().unstack(fill_value=0).reindex(pd.MultiIndex.from_product([range(2000,2027),["touch","reclaim"]],names=["year","method"]),fill_value=0).to_csv(OUT/"support_coverage.csv",encoding="utf-8-sig")
entered=df[df.status=="entered"]
annual=entered.groupby(["year","method"]).agg(n=("net_pts","size"),mean_pts=("net_pts","mean"),total_ntd=("net_ntd","sum"),worst=("net_pts","min")).reindex(pd.MultiIndex.from_product([range(2000,2027),["touch","reclaim"]],names=["year","method"]))
annual[["n","total_ntd"]]=annual[["n","total_ntd"]].fillna(0)
annual.to_csv(OUT/"support_annual.csv",encoding="utf-8-sig")
paired=df.pivot(index="day",columns="method",values="net_pts")
paired.fillna(0).groupby(paired.index.str[:4]).mean().to_csv(OUT/"support_per_opportunity.csv",encoding="utf-8-sig")
paired.dropna().to_csv(OUT/"support_both_entered.csv",encoding="utf-8-sig")
print(df.groupby(["method","status"]).size().to_string())
print(entered.groupby("method").net_pts.agg(["count","mean","median","min"]).to_string())
print("positive years",entered.groupby(["method","year"]).net_pts.mean().gt(0).groupby("method").sum().to_dict())

