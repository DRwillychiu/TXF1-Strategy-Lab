import io
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

root = Path(__file__).resolve().parents[3]
report = Path.home() / "Downloads/TXF1  Hammer_Long_v0.0.1 \u7b56\u7565\u56de\u6e2c\u7e3e\u6548\u5831\u544a.xls"
book = openpyxl.load_workbook(io.BytesIO(report.read_bytes()), read_only=True, data_only=True)
mc = {pd.Timestamp.combine(r[4], r[5]) for r in list(book.worksheets[1].values)[3:] if r[0] is not None}
source = root / "docs/research/rebound_20261127"
ledger = pd.read_csv(source/"hammer60_filter/trades.csv", parse_dates=["entry_time", "tail_time"])
py = set(ledger.loc[(ledger.year >= 2025) & ~ledger.skip, "entry_time"])
raw = pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True)
raw.columns = raw.columns.str.strip("<>")
t = pd.to_datetime(raw.Date+" "+raw.Time, format="mixed")
run = (t.diff() != pd.Timedelta(minutes=1)).cumsum()
age = raw.groupby(run).cumcount()
raw["ts"] = t
k = raw.groupby(run*(len(raw)+1)+age//60, sort=False).agg(
    n=("Open","size"), start=("ts","first"), end=("ts","last"), o=("Open","first"),
    h=("High","max"), l=("Low","min"), c=("Close","last"), v=("TotalVolume","sum"))
k = k[k.n.eq(60)].reset_index(drop=True)
c = k.c
k["drop"] = 100*(c.shift(5)-c.shift(1))/c.shift(5)
k["volume"] = k.v/k.v.shift().rolling(14).median()
k["wick_body"] = (k[["o","c"]].min(axis=1)-k.l)/(k.o-k.c)
k["nonup"] = c.shift().rolling(20).mean() <= c.shift(6).rolling(20).mean()
k["stop"] = np.floor(k.c-(k.c-k.l)/3)
k["target"] = k.h.shift().rolling(5).max()
rows = []
for stamp in sorted(mc ^ py):
    j = k.index[k.start.eq(stamp)]
    detail = {}
    if len(j) and j[0] > 0:
        now, sig = k.iloc[j[0]], k.iloc[j[0]-1]
        detail = dict(signal_end=sig.end, contiguous=now.start-sig.end==pd.Timedelta(minutes=1),
            decline=sig["drop"], vol_ratio=sig.volume, wick_body=sig.wick_body, nonup=sig.nonup,
            next_open=now.o, stop=sig.stop, target=sig.target)
    raw_trade = ledger[ledger.entry_time.eq(stamp)]
    blockers = ledger[(ledger.entry_time < stamp) & (ledger.tail_time >= stamp)]
    near = k[k.start.between(stamp-pd.Timedelta(minutes=90), stamp+pd.Timedelta(minutes=90))].start
    rows.append(dict(entry=stamp, side="MC" if stamp in mc else "Python",
        in_original_ledger=not raw_trade.empty,
        raw_minute_present=stamp in pd.Index(t),
        nearby_full_starts="; ".join(near.astype(str)),
        other_open_positions="; ".join(blockers.entry_time.astype(str)), **detail))
d = pd.DataFrame(rows)
assert len(d)==10 and d.side.eq("Python").all()
d.to_csv(source/"hammer_mc_2025_missing.csv", index=False)
print(d.round(4).to_string(index=False))
