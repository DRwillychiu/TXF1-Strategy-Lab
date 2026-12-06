from datetime import date
from io import BytesIO
from pathlib import Path
import sys

import numpy as np
import openpyxl
import pandas as pd

root = Path(__file__).resolve().parents[3]
source = root / "docs/research/rebound_20261127"
report = openpyxl.load_workbook(BytesIO(Path(sys.argv[1]).read_bytes()), read_only=True, data_only=True)
orders = [r for r in list(report["\u4ea4\u6613\u660e\u7d30"].values)[3:] if r[2]]
legs = []
for a,b in zip(orders[::2],orders[1::2]):
    start,end = (pd.Timestamp.combine(r[4],r[5]) for r in (a,b))
    assert a[7]==b[7] and start<=end
    if 2025<=start.year<=2026:
        qty = a[7]
        slip = (b[6]-a[6])*200-a[8]/qty
        assert slip in (1000,2000)
        legs.append((start,end,a[6],b[6],qty,b[3],a[8]-qty*(70+.004*(a[6]+b[6])),a[8]))
raw = pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True,
                  usecols=["<Date>","<Time>","<Open>","<High>","<Low>","<Close>"])
raw.columns = raw.columns.str.strip("<>")
raw.index = pd.to_datetime(raw.Date+" "+raw.Time,format="mixed")
capital = 2e6
balance = capital
frames, groups = [], []
intrabar = {"HM_Target","HM_MovedStop"}
for start in sorted({q[0] for q in legs}):
    group = [q for q in legs if q[0]==start]
    end = max(q[1] for q in group)
    path = raw.loc[start:end,["Open","High","Low","Close"]]
    assert path.index[0]==start and path.index[-1]==end
    marks = np.full(path.shape,balance)
    for begin,exit_at,buy,sell,qty,kind,net,_ in group:
        assert raw.at[begin,"Open"]==buy
        if kind not in intrabar:
            assert raw.at[exit_at,"Open"]==sell, (exit_at,kind,sell,raw.at[exit_at,"Open"])
        component = qty*((path.to_numpy()-buy)*200-2070-.004*(buy+path.to_numpy()))
        component[path.index>exit_at] = net
        if kind in intrabar:
            component[path.index==exit_at,3] = net
        else:
            component[path.index==exit_at] = net
        marks += component
    net = sum(q[6] for q in group)
    groups.append((start,sum(q[4] for q in group),net,sum(q[7] for q in group)))
    frames.append(pd.DataFrame(marks,index=path.index,columns=["open","high","low","close"]))
    balance += net
equity = pd.concat(frames)
assert equity.index.is_unique and equity.index.is_monotonic_increasing
assert np.isclose(equity.close.iloc[-1],balance)
for points in (["open","close"],["open","high","low","close"]):
    sequential = equity[points].stack()
    peak = sequential.cummax().clip(lower=capital)
    dd = 1-sequential/peak
    print("mdd",points,(peak-sequential).max(),dd.max(),dd.idxmax())
old = pd.read_csv(source/"hammer_hold_risk_trades.csv")
ref = pd.read_csv(source/"hammer_hold_risk_summary.csv").query("method=='original'").iloc[0]
end_date = list(report["\u8a2d\u5b9a"].values)[17][1].date()
days = (end_date-date(2025,1,1)).days+1


def stats(net,lots):
    total = net.sum()
    return [len(net),lots,total,(1+total/capital)**(365/days)-1,(net>0).mean(),
            net.clip(lower=0).sum()/-net.clip(upper=0).sum(),total/lots]


d = pd.DataFrame(groups,columns=["entry","lots","net","reported"])
assert np.isclose(d.reported.sum(),574800)
a = stats(old.original_net,2*len(old))
b = stats(d.net,d.lots.sum())
a += [ref.mdd_cash,ref.mdd_pct]
b += [(peak-sequential).max(),dd.max()]
for name,orig,new in zip(("groups","lots","net","annual","win","pf","per_lot","mdd","mdd_pct"),a,b):
    print(name,orig,new,new-orig,(new/orig-1)*100)
print("days",days,"annual nets",d.groupby(d.entry.dt.year).net.sum().to_dict())
