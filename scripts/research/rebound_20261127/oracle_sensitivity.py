"""Additional audit slices and actual-clock gap-expiry sensitivity."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).parent))
from oracle_full import execution
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/"docs/research/rebound_20261127/oracle_full"
ev=pd.read_csv(OUT/"events.csv")
tr=pd.read_csv(OUT/"trades.csv")
base=tr[(tr.gap_limit==1)&(tr.delay==1)&(tr.slip==5)]
flags=ev[ev.gap_limit==1][["scale","low_index","same_bar_confirmation","window_truncated","known_peak_before_entry","next_peak_index"]]
joined=base.merge(flags,on=["scale","low_index"],validate="many_to_one")
rows=[]
for name,subset in [("all",joined),("later_bar_confirmation",joined[joined.same_bar_confirmation==False]),("full_60_bars",joined[joined.window_truncated==False])]:
    for (scale,plan),g in subset.groupby(["scale","plan"]):
        rows.append(dict(slice=name,scale=scale,plan=plan,n=len(g),mean_pts=g.net_pts.mean(),fee_pts=g.fee_pts.mean(),tax_pts=g.tax_pts.mean(),slippage_pts=g.slippage_pts.mean()))
pd.DataFrame(rows).to_csv(OUT/"audit_slices.csv",index=False,encoding="utf-8-sig")
concurrency=[]
for (scale,plan),g in base.groupby(["scale","plan"]):
    book={}
    for row in g.itertuples():
        book[row.entry_index]=book.get(row.entry_index,0)+1
        book[row.exit_index+1]=book.get(row.exit_index+1,0)-1
    running=peak=0
    for i in sorted(book):
        running+=book[i]
        peak=max(peak,running)
    free=-1
    curve=[0.]
    for row in g.sort_values("entry_index").itertuples():
        if row.entry_index>free:
            curve.append(curve[-1]+row.net_ntd)
            free=row.exit_index
    curve=np.array(curve)
    concurrency.append(dict(scale=scale,plan=plan,max_events=peak,max_contracts_upper_bound=peak*2,
                            nonoverlap_trades=len(curve)-1,closed_drawdown_ntd=float(np.max(np.maximum.accumulate(curve)-curve))))
pd.DataFrame(concurrency).to_csv(OUT/"concurrency.csv",index=False,encoding="utf-8-sig")
raw=pd.read_csv(next((ROOT/".cache/quotes_merged").glob("*.txt")),skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
o,h,l,c=(raw[k].to_numpy(float) for k in ("Open","High","Low","Close"))
carry=[]
selected=ev[(ev.gap_limit==1)&(ev.scale==.005)&(ev.status=="eligible")&(ev.window_truncated==True)]
for row in selected.itertuples():
    en=int(row.entry_index)
    expiry=int(ts.searchsorted(ts[en]+pd.Timedelta(minutes=60)))
    if expiry>=len(raw):
        continue
    last=expiry-1
    for plan in ("A","B","C"):
        r=execution(o,h,l,c,en,last,l[int(row.low_index)],row.drop_pts,5,plan)
        # At predetermined expiry, unexited lots get first available open.
        for _ in range(r["times"]):
            old=c[last]-5
            new=o[expiry]-5
            adjustment=(new-old)*(1-.00002)
            r["net_pts"]+=adjustment
        carry.append(dict(low_index=row.low_index,year=row.year,plan=plan,net_pts=r["net_pts"],
                          delayed_expiry_minutes=(ts[expiry]-(ts[en]+pd.Timedelta(minutes=60))).total_seconds()/60))
carry=pd.DataFrame(carry)
carry.to_csv(OUT/"gap_carry.csv",index=False,encoding="utf-8-sig")
print(pd.DataFrame(rows).query("scale==0.005").round(3).to_string(index=False))
print(pd.DataFrame(concurrency).query("scale==0.005").to_string(index=False))
print("gap carry",carry.groupby("plan").net_pts.agg(["count","mean","min"]).to_string())
print("cost if 35 roundtrip, improvement per 2-contract event",2*35/200)

