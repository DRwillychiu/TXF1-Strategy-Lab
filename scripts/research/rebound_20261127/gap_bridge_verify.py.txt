from pathlib import Path
import numpy as np
import pandas as pd

d=Path(__file__).resolve().parents[3]/"docs/research/rebound_20261127"
out=d/"gap_bridge"
e=pd.read_csv(out/"events.csv")
q=pd.read_csv(out/"lots.csv")
a=pd.read_csv(out/"raw_samples.csv")
previous=pd.read_csv(d/"true_false_v2/events.csv")
assert q.groupby(["side","signal"]).size().eq(2).all()
assert (pd.to_datetime(q.exit)>=pd.to_datetime(q.entry)).all()
assert len(q)==2*e.entered.sum()
cash=q.groupby("side").net.sum()
assert np.allclose(cash,e.groupby("side").net.sum())
rows=[]
for (label,signal),g in a.groupby(["label","signal"]):
    g=g.sort_values("time").reset_index(drop=True)
    i=g.index[g.time==signal][0]
    assert g.at[i,"L"]<g.loc[i-14:i-1,"L"].min()
    assert g.at[i,"C"]<g.at[i-1,"C"]
    bottom=g.at[i,"L"]
    level=bottom+(g.loc[i-14:i-1,"H"].max()-bottom)/4
    after=g.iloc[i+1:].copy()
    gap=pd.to_datetime(g.time).diff().dt.total_seconds().ne(60)
    cut=gap.iloc[i+1:].to_numpy().nonzero()[0]
    if len(cut): after=after.iloc[:cut[0]]
    rises=np.flatnonzero(after.C.to_numpy()>=level)
    falls=np.flatnonzero(after.L.to_numpy()<bottom)
    r=rises[0] if len(rises) else np.inf
    f=falls[0] if len(falls) else np.inf
    if np.isfinite(f):
        actual="ambiguous" if r==f else "fake" if r<f else "direct"
    elif len(after)<60: actual="censored"
    else: actual="true" if np.isfinite(r) else "flat"
    assert actual==label,(label,actual)
    rows.append(dict(signal=signal,label=label,bottom=bottom,rebound_level=level,
                     observed_minutes=len(after),first_rebound_offset=r+1,first_break_offset=f+1))
pd.DataFrame(rows).to_csv(out/"raw_sample_checks.csv",index=False)
long=e[e.side==1].reset_index(drop=True)
assert np.array_equal(long.i,previous.i)
assert np.allclose(long.net,previous.net,equal_nan=True)
for _,group in e[e.nonoverlap].groupby("side"):
    # Last execution timestamp from the lot ledger includes partial exits.
    times=q[q.side==group.side.iloc[0]].groupby("signal").agg(entry=("entry","first"),exit=("exit","max"))
    kept=times.loc[previous.iloc[0:0].time] if not len(group) else times
    chosen=group.i
    # The simulator records selection in index order; check using traded event order.
    entered=e[(e.side==group.side.iloc[0])&e.entered]
    mask=entered.nonoverlap.to_numpy()
    kept=kept.sort_index().iloc[mask]
    assert (kept.entry.iloc[1:].to_numpy()>kept.exit.iloc[:-1].to_numpy()).all()
print("raw labels recomputed",len(rows))
print("long baseline matched",len(long),"lot rows reconciled",len(q))
print("unmatched oracle",12797-e.pair.eq(True).sum())
