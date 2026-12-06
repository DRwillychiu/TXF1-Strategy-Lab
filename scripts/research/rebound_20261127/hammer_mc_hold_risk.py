from itertools import product
from pathlib import Path
import runpy
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent
report = sys.argv[1]
sys.argv = [str(here/"hammer60_continuation.py"), "--supplement"]
engine = runpy.run_path(sys.argv[0])
sys.argv = [str(here/"hammer_mc_equity.py"), report]
mc = runpy.run_path(sys.argv[0])
out = engine["source"]
t, ro, rh, rl, rc = (engine[c] for c in ("time","ro","rh","rl","rc"))
ledger = engine["base"].set_index("entry_time")
walk = engine["picked"].query("method=='walk'").set_index("entry_time")
ledger.index = pd.to_datetime(ledger.index)
walk.index = pd.to_datetime(walk.index)
configs = [(f"trail_{arm:g}_{give:g}",arm,give) for arm,give in product((.5,1.,2.),(.5,1.))]
configs += [(f"loss_{give:g}",0.,give) for give in (.75,1.5)]


def exit_minute(start, end, entry, risk, policy):
    if policy is None or end-start<2:
        return None
    name,arm,give = policy
    j = np.arange(start,end-1)
    j = j[(t[j+1]-t[j])==pd.Timedelta(minutes=1)]
    if not len(j):
        return None
    px = rc[j]
    peak = np.maximum.accumulate(px)
    hit = px<=entry-risk*give if name.startswith("loss") else (
        (peak-entry>=risk*arm)&(peak-px>=risk*give))
    found = j[hit]
    return found[0]+1 if len(found) else None


hist = []
for at,x in ledger.iterrows():
    ref = walk.loc[at]
    end = min(pd.Timestamp(x.first_time),pd.Timestamp(x.tail_time))
    if pd.notna(ref.early_time):
        end = min(end,pd.Timestamp(ref.early_time))
    for policy in configs:
        m = exit_minute(x.entry,t.get_loc(end),x.entry_price,x.fill_risk,policy)
        new = 2*engine["cash"](x.entry_price,ro[m]-5) if m is not None else ref.net
        hist.append((x.year,x.exit_year,policy[0],m is not None,new-ref.net))
h = pd.DataFrame(hist,columns=["year","exit_year","policy","changed","delta"])
rules = {}
training = []
for year in (2025,2026):
    candidates = []
    for policy in configs:
        sample = h[(h.year<year)&(h.exit_year<year)&h.changed&h.policy.eq(policy[0])]
        n = len(sample)//2
        left,right = sample.delta.iloc[:n].sum(),sample.delta.iloc[n:].sum()
        ok = len(sample)>=6 and sample.year.nunique()>=2 and min(left,right)>0
        training.append((year,policy[0],len(sample),left,right,ok))
        if ok:
            candidates.append((-(left+right),policy))
    rules[year] = min(candidates)[1] if candidates else None
pd.DataFrame(training,columns=["year","policy","changes","early_gain","late_gain","eligible"]).to_csv(
    out/"hammer_hold_risk_training.csv",index=False)

original = mc["df"]
adjusted = original.copy()
delta = 0.
rows = []
for start in mc["entries"]:
    legs = [x for x in mc["legs"] if x[0]==start]
    end = max(x[1] for x in legs)
    earliest = min(x[1] for x in legs)
    assert sum(x[4] for x in legs)==2
    x = ledger.loc[start]
    m = exit_minute(x.entry,t.get_loc(earliest),x.entry_price,x.fill_risk,rules[start.year])
    adjusted.loc[start:end] += delta
    old = sum(x[-1] for x in legs)
    new = old
    if m is not None:
        new = 2*engine["cash"](x.entry_price,ro[m]-5)
        prev = adjusted.loc[adjusted.index<start,"close"]
        adjusted.loc[t[m]:end] = (prev.iloc[-1] if len(prev) else mc["capital"])+new
        delta += new-old
    path = original.loc[start:end]
    anchor = original.loc[original.index<start,"close"]
    balance = anchor.iloc[-1] if len(anchor) else mc["capital"]
    rows.append(dict(entry=start,original_exit=end,early_exit=t[m] if m is not None else pd.NaT,
        original_net=old,new_net=new,delta=new-old,peak_float=path.high.max()-balance,
        lowest_float=path.low.min()-balance,exit_reasons=";".join(x[5] for x in legs)))
d = pd.DataFrame(rows)
d.to_csv(out/"hammer_hold_risk_trades.csv",index=False)
diagnostics = []
for start in (pd.Timestamp("2026-06-26 11:46"),pd.Timestamp("2026-11-06 09:46")):
    legs = [x for x in mc["legs"] if x[0]==start]
    x = ledger.loc[start]
    end = t.get_loc(min(q[1] for q in legs))
    for policy in configs:
        m = exit_minute(x.entry,end,x.entry_price,x.fill_risk,policy)
        net = sum(q[-1] for q in legs) if m is None else 2*engine["cash"](x.entry_price,ro[m]-5)
        diagnostics.append((start,policy[0],t[m] if m is not None else pd.NaT,net))
pd.DataFrame(diagnostics,columns=["entry","policy","exit","net"]).to_csv(
    out/"hammer_hold_risk_fixed_cases.csv",index=False)
print("rules",rules)
print(d.to_string(index=False))
summary = []
for label,frame in (("original",original),("walk",adjusted)):
    seq = frame[["open","high","low","close"]].stack()
    peak = seq.cummax().clip(lower=mc["capital"])
    dd = 1-seq/peak
    net = frame.close.iloc[-1]-mc["capital"]
    summary.append(dict(method=label,net=net,annual=(1+net/mc["capital"])**(365/mc["days"])-1,
                        mdd_pct=dd.max(),mdd_cash=(peak-seq).max(),mdd_time=dd.idxmax()[0]))
summary = pd.DataFrame(summary)
summary.to_csv(out/"hammer_hold_risk_summary.csv",index=False)
print(summary.to_string(index=False))
fig, axes = plt.subplots(2,1,figsize=(10,7),layout="constrained")
for ax,day in zip(axes,("2026-06-26","2026-11-06")):
    old,new = original.loc[day],adjusted.loc[day]
    ax.plot(old.index,old.close,label="Original minute close")
    ax.fill_between(old.index,old.low,old.high,alpha=.18,label="Original minute range")
    ax.plot(new.index,new.close,linestyle="--",label="Prior-year exit rule")
    ax.set_title(day+" total account equity")
    ax.set_ylabel("NTD")
    ax.legend()
fig.savefig(out/"hammer_hold_risk_cases.png",dpi=150)
