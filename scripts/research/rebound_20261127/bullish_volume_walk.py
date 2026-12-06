from pathlib import Path
import runpy

import matplotlib.pyplot as plt
import pandas as pd

here = Path(__file__).resolve().parent
r = runpy.run_path(str(here/"bullish_structure_backtest.py"))
k, out, screen = (r[x] for x in ("k","out","screen"))
k["slot"] = k.start.dt.strftime("%H:%M")
k["day"] = k.start.dt.normalize()
day = k.start.dt.hour*60+k.start.dt.minute
k["session"] = day.between(525,825).map({True:"day",False:"night"})
slot_daily = k.groupby(["slot","day"],sort=True).v.median().reset_index()
slot_daily["reference"] = slot_daily.groupby("slot").v.transform(
    lambda v:v.shift().rolling(20,min_periods=20).median())
key = pd.MultiIndex.from_frame(k[["slot","day"]])
ratio = k.v/slot_daily.set_index(["slot","day"]).reference.reindex(key).to_numpy()
base = []
for name, mask in screen["patterns"].items():
    valid = mask & screen["falling"] & screen["next_in_run"]
    for j in k.index[valid]:
        if not (k.run.iloc[j]==k.run.iloc[j-2] and pd.notna(ratio.iloc[j-2:j+1]).all()):
            continue
        result = r["trade"](j)
        if result is None:
            continue
        end,net,frame = result
        start = k.start.iloc[j+1]
        base.append(dict(key=j,entry=start,year=start.year,exit=r["t"][end],session=k.session.iloc[j+1],
            pattern=name,wave=k.wave.iloc[j],volume=k.v.iloc[j],ratio=ratio.iloc[j],
            sell_ratio=ratio.iloc[j-2],pause_ratio=ratio.iloc[j-1],net=net,
            duration=(r["t"][end]-start).total_seconds()/60,
            continued_low=int(end>r["s"][j+1] and
                r["rl"][r["s"][j+1]:end].min()<k.l.iloc[j-2:j+1].min())))
events = pd.DataFrame(base).sort_values(["entry","pattern"])
# Freeze the earliest eligible entry of each wave before volume filtering.
events = events.drop_duplicates("wave").reset_index(drop=True)
families = {
    "fixed_confirm_1.5": [1.5],
    "relative": [1.25,1.5,2.0],
    "absolute": [.50,.75,.90],
    "three_stage": [(1.25,.8,1.25),(1.5,.8,1.5),(1.5,.6,1.5),(2.,.6,2.)],
    "fixed_three_stage": [(1.5,.8,1.5)],
}


def filter_rows(g,family,rule):
    if family=="absolute":
        return g.volume.ge(rule)
    if family in ("three_stage","fixed_three_stage"):
        a,b,c = rule
        return g.sell_ratio.ge(a)&g.pause_ratio.le(b)&g.ratio.ge(c)&g.ratio.gt(g.pause_ratio)
    return g.ratio.ge(rule)


def schedule(g):
    ids, closed = [], pd.Timestamp.min
    for row in g.itertuples():
        if row.entry > closed:
            ids.append(row.Index)
            closed = row.exit
    return g.loc[ids]


rows, trains, picks = [], [], []
mc = r["mc"]
for year in range(2000,2027):
    for session in ("day","night"):
        pool = events[(events.session==session)&(events.year==year)]
        hist = events[(events.session==session)&(events.year<year)&(events.exit.dt.year<year)]
        control = schedule(pool)
        hist_control = schedule(hist)
        for family, candidates in {"price_only":[None],**families}.items():
            rule = None
            if family.startswith("fixed_"):
                rule = candidates[0]
            elif family!="price_only":
                qualified = []
                for q in candidates:
                    cut = hist.volume.quantile(q) if family=="absolute" else q
                    trial = schedule(hist[filter_rows(hist,family,cut)])
                    # Compare paired event P/L on both chronological halves, including reallocated entries.
                    ledger = hist_control.net.mul(-1).add(trial.net,fill_value=0).sort_index()
                    n = len(ledger)//2
                    left,right = ledger.iloc[:n].sum(),ledger.iloc[n:].sum()
                    ok = len(trial)>=20 and trial.year.nunique()>=3 and min(left,right)>0
                    trains.append((year,session,family,str(cut),len(trial),left,right,ok))
                    if ok:
                        qualified.append((left+right,cut))
                if qualified:
                    rule = max(qualified)[1]
            g = control if rule is None else schedule(pool[filter_rows(pool,family,rule)])
            removed = control.loc[~control.index.isin(g.index)]
            added = g.loc[~g.index.isin(control.index)]
            rows.append(dict(year=year,session=session,family=family,rule=str(rule),trades=len(g),
                net=g.net.sum(), avoided_continuation=((removed.net<0)&removed.continued_low.eq(1)).sum(),
                avoided_loss=-removed.net.clip(upper=0).sum(),missed_profit=removed.net.clip(lower=0).sum(),
                replacement_net=added.net.sum()))
            picks.append(g.assign(family=family))
a = pd.DataFrame(rows)
picked = pd.concat(picks)
a.to_csv(out/"bullish_volume_session_annual.csv",index=False)
picked.to_csv(out/"bullish_volume_trades.csv",index=False)
pd.DataFrame(trains,columns=["year","session","family","cut","n","early","late","eligible"]).to_csv(
    out/"bullish_volume_training.csv",index=False)
pd.DataFrame(events).to_csv(out/"bullish_volume_events.csv",index=False)

def sleeve(g):
    return r["stream"]([r["trade"](key)[2] for key in g.key])

def baseline(year):
    if year>=2025:
        offset = 29163.78 if year==2026 else 0
        return mc.loc[mc.index.year==year]+offset
    frames = []
    for x in r["recent_starts"][r["recent_starts"].year.eq(year)].itertuples():
        ix,op,close,high,low = r["base"]["paths"][x.policy,x.entry]
        frames.append(pd.DataFrame(dict(open=op,high=high,low=low,close=close),index=r["t"][ix]))
    return r["stream"](frames)

totals = []
for (year,family), g in a.groupby(["year","family"]):
    subset = picked[(picked.year==year)&picked.family.eq(family)]
    orig = baseline(year)
    both = [sleeve(subset[subset.session.eq(name)]) for name in ("day","night")]
    idx = orig.index.union(both[0].index).union(both[1].index).sort_values()
    aligned = [frame.reindex(idx) for frame in (orig,*both)]
    combined = sum(frame.fillna(pd.DataFrame({col:frame.close.ffill().fillna(0) for col in frame}))
                   for frame in aligned)
    dd,pct = r["joint"](combined,combined.iloc[:0])
    totals.append((year,family,g.net.sum(),dd,pct))
totals = pd.DataFrame(totals,columns=["year","family","net","total_mdd","total_mdd_pct"])
totals.to_csv(out/"bullish_volume_portfolio_annual.csv",index=False)
print(a[a.year.ge(2025)].round(2).to_string(index=False))
print(totals[totals.year.ge(2025)].round(4).to_string(index=False))
fig,axes = plt.subplots(3,1,figsize=(12,9),layout="constrained",sharex=True)
for ax,session in zip(axes,("day","night")):
    for family,g in a[a.session.eq(session)].groupby("family"):
        ax.plot(g.year,g.net/1000,label=family)
    ax.set_title(session+" incremental net (NTD thousands)")
for family,g in totals.groupby("family"):
    axes[2].plot(g.year,g.total_mdd_pct*100,label=family)
axes[2].set_title("Hammer plus both sessions: minute drawdown upper bound (%)")
axes[0].legend(ncol=3)
fig.savefig(out/"bullish_volume_walk.png",dpi=155)
