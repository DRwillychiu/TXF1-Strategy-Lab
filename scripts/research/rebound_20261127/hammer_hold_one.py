from pathlib import Path
import runpy
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

here = Path(__file__).resolve().parent
reference = runpy.run_path(str(here/"hammer_mc_hold_risk.py"))
e, mc, out = (reference[c] for c in ("engine","mc","out"))
t, ro = (reference[c] for c in ("t","ro"))
ledger, walk, locate = (reference[c] for c in ("ledger","walk","exit_minute"))
trail = [p for p in reference["configs"] if p[1]>0]
historical = []
for start,x in ledger.iterrows():
    ref = walk.loc[start]
    end = min(pd.Timestamp(x.first_time),pd.Timestamp(x.tail_time))
    old_first = x.first_net
    if pd.notna(ref.early_time) and pd.Timestamp(ref.early_time)<end:
        end = pd.Timestamp(ref.early_time)
        old_first = e["cash"](x.entry_price,ref.early_price)
    for policy in trail:
        m = locate(x.entry,t.get_loc(end),x.entry_price,x.fill_risk,policy)
        gain = e["cash"](x.entry_price,ro[m]-5)-old_first if m is not None else 0.
        historical.append((x.year,x.exit_year,policy[0],m is not None,gain))
h = pd.DataFrame(historical,columns=["year","exit_year","policy","changed","gain"])
rules, scores = {}, []
for year in (2025,2026):
    candidates = []
    for policy in trail:
        g = h[h.year.lt(year)&h.exit_year.lt(year)&h.changed&h.policy.eq(policy[0])]
        n = len(g)//2
        a,b = g.gain.iloc[:n].sum(),g.gain.iloc[n:].sum()
        ok = len(g)>=6 and g.year.nunique()>=2 and min(a,b)>0
        scores.append((year,policy[0],len(g),a,b,ok))
        if ok:
            candidates.append((-(a+b),policy))
    rules[year] = min(candidates)[1] if candidates else None
pd.DataFrame(scores,columns=["year","policy","n","early","late","eligible"]).to_csv(
    out/"hammer_hold_one_training.csv",index=False)

original = mc["df"]
adjusted = original.copy()
raw = mc["raw"]
carry = 0.
rows, cases = [], []
for at in mc["entries"]:
    legs = sorted([q for q in mc["legs"] if q[0]==at],key=lambda q:q[1])
    end = max(q[1] for q in legs)
    first = legs[0]
    assert sum(q[4] for q in legs)==2
    _,first_exit,entry,_,qty,kind,old_total = first
    old_first = old_total/qty
    x = ledger.loc[at]
    old = sum(q[-1] for q in legs)
    adjusted.loc[at:end] += carry
    m = locate(x.entry,t.get_loc(first_exit),x.entry_price,x.fill_risk,rules[at.year])
    change = 0.
    if m is not None:
        new_first = e["cash"](x.entry_price,ro[m]-5)
        change = new_first-old_first
        segment = adjusted.loc[t[m]:end]
        raw_bars = raw.loc[segment.index,["Open","High","Low","Close"]].to_numpy()
        previous = (raw_bars-entry)*200-2070-.004*(entry+raw_bars)
        previous[segment.index>first_exit] = old_first
        at_exit = segment.index==first_exit
        if kind in ("H60Target","H60MovedStop"):
            previous[at_exit,3] = old_first
        else:
            previous[at_exit] = old_first
        adjusted.loc[t[m]:end] += new_first-previous
        carry += change
    session = "day" if 845 <= at.hour*100+at.minute <= 1345 else "night"
    rows.append((at,session,2,old,t[m] if m is not None else pd.NaT,old+change))
    if str(at.date()) in ("2026-06-26","2026-11-06","2026-11-17"):
        for policy in trail:
            idx = locate(x.entry,t.get_loc(first_exit),x.entry_price,x.fill_risk,policy)
            v = e["cash"](x.entry_price,ro[idx]-5) if idx is not None else None
            cases.append((at,policy[0],t[idx] if idx is not None else pd.NaT,old,
                          old-old_first+v if v is not None else old,2*v if v is not None else old))
d = pd.DataFrame(rows,columns=["entry","session","qty","original_net","early_exit","one_lot_net"])
d.to_csv(out/"hammer_hold_one_trades.csv",index=False)
cases = pd.DataFrame(cases,columns=["entry","policy","exit","original","one_lot","two_lots"])
cases.to_csv(out/"hammer_hold_one_cases.csv",index=False)
session = d.groupby("session").agg(groups=("entry","size"),lots=("qty","sum"),
                                   net=("original_net","sum"),wins=("original_net",lambda v:(v>0).sum()))
session["expectancy_per_lot"] = session.net/session.lots
session.to_csv(out/"hammer_mc_session_expectancy.csv")
print(rules)
print(session.to_string())
print(cases[cases.policy.eq("trail_0.5_1")].to_string(index=False))
seq = adjusted[["open","high","low","close"]].stack()
peak = seq.cummax().clip(lower=mc["capital"])
net = adjusted.close.iloc[-1]-mc["capital"]
assert np.isclose(net,d.one_lot_net.sum())
summary = reference["summary"].copy()
summary.loc[summary.method.eq("walk"),"method"] = "two_lots_walk"
summary.loc[len(summary)] = ["one_lot_walk",net,(1+net/mc["capital"])**(365/mc["days"])-1,
                             (1-seq/peak).max(),(peak-seq).max(),(1-seq/peak).idxmax()[0]]
summary.to_csv(out/"hammer_hold_one_comparison.csv",index=False)
print(summary.to_string(index=False))
fig, axes = plt.subplots(3,1,figsize=(10,8),layout="constrained")
for ax,day in zip(axes,("2026-06-26","2026-11-17","2026-11-06")):
    frame = original.loc[day]
    ax.plot(frame.index,frame.close,label="Original equity")
    ax.fill_between(frame.index,frame.low,frame.high,alpha=.2)
    ax.plot(frame.index,adjusted.loc[day].close,linestyle="--",label="One-lot walk equity")
    ax.set_title(day)
    ax.legend()
fig.savefig(out/"hammer_hold_one_cases.png",dpi=150)
