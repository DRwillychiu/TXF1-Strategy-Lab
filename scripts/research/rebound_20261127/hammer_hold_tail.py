from itertools import product
from pathlib import Path
import runpy
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

here = Path(__file__).resolve().parent
ref = runpy.run_path(str(here/"hammer_mc_hold_risk.py"))
e, mc, out = (ref[key] for key in ("engine","mc","out"))
t, ro, rc = (ref[key] for key in ("t","ro","rc"))
ledger, walk = ref["ledger"], ref["walk"]
cash = e["cash"]
first_rule = ("trail_0.5_1",.5,1.)
policies = [("keep",0)]+list(product(("entry","signal","wick"),(1,3,5)))


def exit_plan(x, first, tail, policy):
    earlier = ref["exit_minute"](x.entry,first,x.entry_price,x.fill_risk,first_rule)
    if earlier is None:
        return None,None
    anchor,n = policy
    if n == 0:
        return earlier,None
    levels = {"entry":x.entry_price,"signal":rc[earlier-1],
              "wick":x.entry_price-x.fill_risk}
    line = levels[anchor]
    # Use exactly n completed, contiguous minutes after the first fill.
    decision = earlier+n-1
    if decision+1>=tail or t[decision+1]-t[earlier]!=pd.Timedelta(minutes=n):
        return earlier,None
    weaker = rc[earlier:decision+1] <= line
    return earlier,decision+1 if weaker.all() else None


history = []
for at,x in ledger.iterrows():
    r = walk.loc[at]
    first,tail = (t.get_loc(pd.Timestamp(v)) for v in (x.first_time,x.tail_time))
    first_net = x.first_net
    if pd.notna(r.early_time):
        first = min(first,t.get_loc(pd.Timestamp(r.early_time)))
        first_net = r.net-x.tail_net
    for policy in policies:
        a,b = exit_plan(x,first,tail,policy)
        d1 = cash(x.entry_price,ro[a]-5)-first_net if a is not None else 0.
        d2 = cash(x.entry_price,ro[b]-5)-x.tail_net if b is not None else 0.
        history.append((x.year,x.exit_year,policy,a is not None,d1+d2,d2))
h = pd.DataFrame(history,columns=["year","exit_year","policy","changed","delta","tail_delta"])
rules, scores = {}, []
for year in (2025,2026):
    candidates = []
    for policy in policies:
        g = h[h.year.lt(year)&h.exit_year.lt(year)&h.changed&h.policy.map(lambda p:p==policy)]
        n = len(g)//2
        left,right = g.delta.iloc[:n].sum(),g.delta.iloc[n:].sum()
        ok = len(g)>=6 and g.year.nunique()>=2 and min(left,right)>0
        scores.append((year,*policy,len(g),left,right,g.tail_delta.sum(),ok))
        if ok:
            candidates.append((-(left+right),policy))
    rules[year] = min(candidates)[1] if candidates else None
pd.DataFrame(scores,columns=["year","line","wait","n","early","late","tail_delta","eligible"]).to_csv(
    out/"hammer_tail_reclaim_training.csv",index=False)

original = mc["df"]
raw = mc["raw"]
curves, all_rows = {}, []
for mode, policy in [("walk",None),("keep",("keep",0))]+[(f"{line}_{n}",(line,n)) for line,n in policies if n]:
    result = original.copy()
    carry = 0.
    for start in mc["entries"]:
        old_legs = sorted([q for q in mc["legs"] if q[0]==start],key=lambda q:q[1])
        legs = [q for q in old_legs for _ in range(q[4])]
        leg_nets = [q[-1]/q[4] for q in legs]
        x = ledger.loc[start]
        end = max(q[1] for q in legs)
        result.loc[start:end] += carry
        rule = rules[start.year] if mode=="walk" else policy
        first,tail = (t.get_loc(q[1]) for q in legs)
        a,b = exit_plan(x,first,tail,rule) if rule else (None,None)
        net_delta = 0.
        modified = leg_nets.copy()
        for i,m in enumerate((a,b)):
            if m is None:
                continue
            q = legs[i]
            part = result.loc[t[m]:end]
            prices = raw.loc[part.index,["Open","High","Low","Close"]].to_numpy()
            prev = (prices-q[2])*200-2070-.004*(q[2]+prices)
            prev[part.index>q[1]] = leg_nets[i]
            mask = part.index==q[1]
            if q[5] in ("H60Target","H60MovedStop"):
                prev[mask,3] = leg_nets[i]
            else:
                prev[mask] = leg_nets[i]
            modified[i] = cash(x.entry_price,ro[m]-5)
            result.loc[t[m]:end] += modified[i]-prev
            net_delta += modified[i]-leg_nets[i]
        carry += net_delta
        all_rows.append((mode,start,t[a] if a is not None else pd.NaT,t[b] if b is not None else pd.NaT,
                         sum(leg_nets),sum(modified),leg_nets[1],modified[1]))
    curves[mode] = result

d = pd.DataFrame(all_rows,columns=["mode","entry","early_first","early_tail","original_net","net",
                                  "original_tail","tail_net"])
d.to_csv(out/"hammer_tail_reclaim_trades.csv",index=False)
summary = []
for mode,frame in {"original":original,**curves}.items():
    seq = frame[["open","high","low","close"]].stack()
    peak = seq.cummax().clip(lower=mc["capital"])
    dd = 1-seq/peak
    net = frame.close.iloc[-1]-mc["capital"]
    if mode!="original":
        assert np.isclose(net,d.loc[d["mode"].eq(mode),"net"].sum())
    summary.append((mode,net,(1+net/mc["capital"])**(365/mc["days"])-1,dd.max(),
                    (peak-seq).max(),dd.idxmax()[0]))
s = pd.DataFrame(summary,columns=["mode","net","annual","mdd_pct","mdd_cash","mdd_time"])
s.to_csv(out/"hammer_tail_reclaim_summary.csv",index=False)
print(rules)
print(s.to_string(index=False))
print(d[d["mode"].isin(["walk","signal_5"])&d.entry.dt.strftime("%m-%d").isin(["06-26","11-06","11-17"])].to_string(index=False))
fig, axes = plt.subplots(3,1,figsize=(10,8),layout="constrained")
for ax,day in zip(axes,("2026-11-17","2026-06-26","2026-11-06")):
    for name,frame in (("Original",original),("Keep tail",curves["keep"]),
                       ("Five closes below signal (fixed)",curves["signal_5"])):
        ax.plot(frame.loc[day].index,frame.loc[day].close,label=name)
    ax.set_title(day)
    ax.legend()
fig.savefig(out/"hammer_tail_reclaim_cases.png",dpi=150)
