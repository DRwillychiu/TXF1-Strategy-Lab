from pathlib import Path

import pandas as pd

root = Path(__file__).resolve().parents[3]
source = root / "docs/research/rebound_20261127"
raw = pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True)
raw.columns = raw.columns.str.strip("<>")
raw["stamp"] = pd.to_datetime(raw.Date + " " + raw.Time, format="mixed")
raw["run"] = raw.stamp.diff().ne(pd.Timedelta(minutes=1)).cumsum()
blocks = raw.groupby([raw.run, raw.groupby("run").cumcount()//60], sort=False)
k = blocks.agg(n=("Open","size"), o=("Open","first"), h=("High","max"), l=("Low","min"),
               c=("Close","last"), v=("TotalVolume","sum"), start=("stamp","first"), end=("stamp","last"))
k = k[k.n.eq(60)].reset_index()
o,h,l,c,v = (k[col] for col in ("o","h","l","c","v"))
body = (c-o).abs()
same_three = k.run.eq(k.run.shift(2))
next_in_run = k.run.eq(k.run.shift(-1))
ma = c.shift().rolling(20).mean()
falling = c.shift().lt(c.shift(5)) & ma.le(ma.shift(5))
volume = v.ge(1.5*v.shift().rolling(14).median())
prior_low = l.shift().rolling(5).min()
patterns = {
    "morning_star": same_three & c.shift(2).lt(o.shift(2))
    & body.shift(1).le(body.shift(2)*.5) & c.gt(o)
    & c.ge((o.shift(2)+c.shift(2))*.5) & l.shift(1).le(l.shift(2)),
    "bullish_engulfing": k.run.eq(k.run.shift()) & c.shift().lt(o.shift())
    & c.gt(o) & o.le(c.shift()) & c.ge(o.shift()),
    "failed_breakdown": l.lt(prior_low) & c.gt(prior_low) & c.gt(o),
}
ref = pd.read_csv(source/"hammer_mc_2025_missing.csv", parse_dates=["entry"])
positions = pd.read_csv(source/"hammer60_filter/trades.csv", parse_dates=["entry_time"])
existing = set(positions.loc[~positions.skip,"entry_time"])
parts = []
for name, signal in patterns.items():
    g = k.loc[falling & volume & next_in_run & signal, ["end"]].copy()
    g["entry"] = k.start.shift(-1).reindex(g.index)
    g["pattern"] = name
    g["same_hammer_entry"] = g.entry.isin(existing)
    g["same_missed_entry"] = g.entry.isin(ref.entry)
    parts.append(g)
d = pd.concat(parts).sort_values("entry")
d["year"] = d.entry.dt.year
d["unique_to_pattern_screen"] = ~d.same_hammer_entry
d.to_csv(source/"bullish_structure_signals.csv",index=False)
annual = d.groupby(["year","pattern"]).agg(signals=("entry","size"),
    non_hammer=("unique_to_pattern_screen","sum"), missed=("same_missed_entry","sum"))
annual.to_csv(source/"bullish_structure_annual.csv")
print(annual.loc[2025:].to_string())
print("distinct",d[d.year.ge(2025)].groupby("year").entry.nunique().to_dict())
