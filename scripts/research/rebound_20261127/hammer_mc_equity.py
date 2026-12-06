import io
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[3]
book = openpyxl.load_workbook(io.BytesIO(Path(sys.argv[1]).read_bytes()), read_only=True, data_only=True)
orders = [r for r in list(book.worksheets[1].values)[3:] if r[2]]
legs = []
for a, b in zip(orders[::2], orders[1::2]):
    start, end = (pd.Timestamp.combine(r[4], r[5]) for r in (a, b))
    qty = a[7]
    slip = (b[6]-a[6])*200-a[8]/qty
    assert slip == (1000 if b[3]=="H60Target" else 2000)
    net = a[8]-qty*(70+.004*(a[6]+b[6]))
    legs.append((start,end,a[6],b[6],qty,b[3],net))
raw = pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True)
raw.columns = raw.columns.str.strip("<>")
raw.index = pd.to_datetime(raw.Date+" "+raw.Time, format="mixed")
assert raw.index.is_unique and raw.index.is_monotonic_increasing
capital = 2_000_000
cash = capital
points = []
for start in sorted({x[0] for x in legs}):
    trade = [x for x in legs if x[0]==start]
    final = max(x[1] for x in trade)
    frame = raw.loc[start:final, ["Open","High","Low","Close"]]
    assert len(frame) and frame.index[0]==start and frame.index[-1]==final
    assert all(x[1] in frame.index for x in trade)
    assert all(raw.loc[x[0],"Open"]==x[2] for x in trade)
    assert all(raw.loc[x[1],"Open"]==x[3] for x in trade if x[5] not in ("H60Target","H60MovedStop"))
    for t,o,h,l,c in frame.itertuples():
        bound = []
        for phase, price in enumerate((o,h,l,c)):
            value = cash
            for _, end, buy, sell, qty, kind, net in trade:
                at_open = kind not in ("H60Target","H60MovedStop")
                if end < t or (end==t and (at_open or phase==3)):
                    value += net
                else:
                    value += qty*((price-buy)*200-2000-70-.004*(buy+price))
            bound.append(value)
        points.append((t,*bound))
    cash += sum(x[-1] for x in trade)
df = pd.DataFrame(points, columns=["time","open","high","low","close"]).set_index("time")
assert df.index.is_unique and abs(cash-capital-1032654.14)<.01
results = []
for name, sequence in (("open_close",["open","close"]),("high_first",["open","high","low","close"])):
    equity = df[sequence].stack()
    peak = equity.cummax().clip(lower=capital)
    dd = peak-equity
    for unit, criterion in (("cash",dd),("percent",dd/peak)):
        key = criterion.idxmax()
        results.append(dict(path=name, ranking=unit, time=key[0], phase=key[1], cash=dd.loc[key],
                            percent=dd.loc[key]/peak.loc[key], peak=peak.loc[key]))
out = root/"docs/research/rebound_20261127"
pd.DataFrame(results).to_csv(out/"hammer_mc_equity_mdd.csv",index=False)
df.to_csv(out/"hammer_mc_minute_equity.csv")
print(pd.DataFrame(results).to_string(index=False))

# Train on completed historical trades, then gate matched MC entries.
base = pd.read_csv(out/"hammer60_filter/trades.csv", parse_dates=["entry_time"])
base = base[~base.skip].sort_values("entry").set_index("entry_time")
prior = pd.read_csv(out/"hammer60_prebreak/selected_trades.csv", parse_dates=["entry_time"])
prior = prior[prior.method.eq("walk")].set_index("entry_time")
base["ref_net"] = prior.net.reindex(base.index)
assert base.ref_net.notna().all()
entries = sorted({x[0] for x in legs})
assert set(entries).issubset(base.index)
rejected = set()
trials = []
fields = ("signal_risk","wick","volume_ratio","prior_decline_pct")
for year in (2025,2026):
    hist = base[(base.year<year)&(base.exit_year<year)]
    options = []
    for field in fields:
        for q in (.75,.90):
            cut = hist[field].quantile(q)
            drop = hist[hist[field]>cut]
            split = len(drop)//2
            left, right = -drop.ref_net.iloc[:split].sum(), -drop.ref_net.iloc[split:].sum()
            allowed = len(drop)>=6 and drop.year.nunique()>=2 and min(left,right)>0
            trials.append((year,field,q,cut,len(drop),left,right,allowed))
            if allowed:
                options.append((-(left+right),field,cut))
    if options:
        _, field, cut = min(options)
        rejected.update(t for t in entries if t.year==year and base.at[t,field]>cut)
        print("selected",year,field,cut)
    else:
        print("selected",year,"original")
pd.DataFrame(trials,columns=["year","field","quantile","cut","n","first_gain","last_gain","eligible"]).to_csv(
    out/"hammer_mc_risk_training.csv",index=False)
alt = df.copy()
offset = 0.
for start in entries:
    trade = [x for x in legs if x[0]==start]
    end = max(x[1] for x in trade)
    alt.loc[start:end] -= offset
    if start in rejected:
        stop_net = sum(x[-1] for x in trade)
        # The running balance before this rejected trade is flat throughout it.
        preceding = alt.loc[alt.index<start,"close"]
        alt.loc[start:end] = preceding.iloc[-1] if len(preceding) else capital
        offset += stop_net
print("skips",sorted(rejected))
days = (list(book.worksheets[4].values)[17][1].date()-pd.Timestamp("2025-01-01").date()).days+1
comparison = []
curves = {}
for name, frame in (("original",df),("historical_risk_gate",alt)):
    equity = frame[["open","high","low","close"]].stack()
    top = equity.cummax().clip(lower=capital)
    dd = 1-equity/top
    curves[name] = dd.groupby(level=0).max()
    net = frame.close.iloc[-1]-capital
    comparison.append(dict(method=name,net=net,annual=(1+net/capital)**(365/days)-1,
                           mdd=dd.max(),mdd_cash=(top-equity).max(),mdd_at=dd.idxmax()[0]))
print(pd.DataFrame(comparison).to_string(index=False))
pd.DataFrame(comparison).to_csv(out/"hammer_mc_risk_comparison.csv",index=False)
case = df.loc["2026-06-26"]
case.to_csv(out/"hammer_mc_june26_replay.csv")
print(case.loc[[case.high.idxmax(),case.low.idxmin(),case.index[-1]]])
fig, (a,b) = plt.subplots(2,1,figsize=(10,7),layout="constrained")
a.plot(case.index,case.close,label="Minute close")
a.fill_between(case.index,case.low,case.high,alpha=.2)
a.set_title("June 26: total equity before and after the session gap")
a.legend()
for name, curve in curves.items():
    b.plot(curve.index,curve*100,label=name,linestyle="--" if name!="original" else "-")
b.set(ylabel="Drawdown (%)",title="Original and prior-year risk gate")
b.legend()
fig.savefig(out/"hammer_mc_risk_review.png",dpi=150)
