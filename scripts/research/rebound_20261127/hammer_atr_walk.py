from pathlib import Path
import runpy
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

here = Path(__file__).resolve().parent
fixed_atr = "--fixed-atr" in sys.argv[1:]
full_stop = "--full-stop" in sys.argv[1:]
assert not full_stop or fixed_atr
b = runpy.run_path(str(here/"bullish_structure_backtest.py"))
k, out, t, s, e, ro, rh, rl, rc = (b[x] for x in ("k","out","t","s","e","ro","rh","rl","rc"))
o,h,l,c,v,run = (k[x].to_numpy() for x in ("o","h","l","c","v","run"))
ma = k.c.rolling(5).mean().to_numpy()
goal = k.h.shift().rolling(5).max().to_numpy()
last = np.searchsorted(run,run,side="right")-1
prev = k.c.shift()
tr = pd.concat([k.h-k.l,(k.h-prev).abs(),(k.l-prev).abs()],axis=1).max(axis=1)
atr = pd.Series(np.nan,index=k.index)
atr.iloc[13] = tr.iloc[:14].mean()
for i in range(14,len(k)):
    atr.iloc[i] = (13*atr.iloc[i-1]+tr.iloc[i])/14
drop = k.c.shift(5)-k.c.shift(1)
pct = drop/k.c.shift(5)*100
normalized = drop/atr.shift()
body = k.o-k.c
trend = k.c.shift().rolling(20).mean()
wave = (drop.gt(0)&~drop.gt(0).shift(fill_value=False)).cumsum()
vol = k.v.shift().rolling(14).median()
eligible = (drop.gt(0)&trend.le(trend.shift(5))&body.gt(0)&(k.c-k.l).ge(2*body)
            &(k.h-k.o).le(body)&vol.gt(0)&k.v.ge(1.5*vol)&k.run.eq(k.run.shift(-1)))


def replay(signal):
    start = signal+1
    j0 = s[start]
    entry = ro[j0]+5
    initial = np.floor(c[signal]-(c[signal]-l[signal])/3)
    if ro[j0]<=initial or goal[signal]<=entry:
        return None
    stop, moved, peak, first_break = initial,False,-np.inf,False
    fills, pending, armed = {}, "", False
    for bar in range(start,last[start]+1):
        if pending=="half" and 0 not in fills:
            fills[0] = (s[bar],ro[s[bar]]-5,True)
        if pending=="all":
            for slot in (0,1):
                fills.setdefault(slot,(s[bar],ro[s[bar]]-5,True))
        for j in range(s[bar],e[bar]+1):
            if len(fills)==2:
                break
            if not full_stop and bar==start and not first_break and 0 not in fills:
                if rc[j]<=initial:
                    first_break = True
                    if j<e[bar] and peak-entry>=entry-initial:
                        fills[0] = (j+1,ro[j+1]-5,True)
                peak = max(peak,rh[j])
            if moved and rl[j]<=stop:
                for slot in (0,1):
                    fills.setdefault(slot,(j,min(ro[j],stop)-5,False))
            elif armed and 0 in fills and fills[0][0]<=j and rh[j]>goal[signal]:
                fills.setdefault(1,(j,goal[signal],False))
        if len(fills)==2:
            break
        pending = ""
        if c[bar]<=stop or (bar>start and c[bar]<=l[bar-1]):
            pending = "all"
        elif not armed and c[bar]>ma[bar]:
            pending, armed = "half",True
        if bar==start+1 and pending!="all" and l[bar]<=initial<c[bar]:
            stop,moved = l[bar],True
    if len(fills)<2:
        after = last[start]+1
        j,p = (s[after],ro[s[after]]-5) if after<len(s) else (e[-1],rc[e[-1]]-5)
        for slot in (0,1):
            fills.setdefault(slot,(j,p,True))
    final = max(q[0] for q in fills.values())
    ix = np.unique(np.r_[np.arange(j0,min(final,e[last[start]])+1),final])
    px = np.column_stack((ro[ix],rh[ix],rl[ix],rc[ix]))
    marks = np.zeros_like(px,dtype=float)
    for j,price,at_open in fills.values():
        net = b["cash"](entry,price)
        component = b["cash"](entry,px-5)
        component[ix>j] = net
        if at_open:
            component[ix==j] = net
        else:
            component[ix==j,3] = net
        marks += component
    return final,marks[-1,3],pd.DataFrame(marks,index=t[ix],columns=["open","high","low","close"]),entry,fills


events = []
cache, fill_details = {}, {}
for j in k.index[eligible]:
    r = replay(j)
    if r is not None:
        cache[j] = r[2]
        fill_details[j] = (r[3],r[4])
        start, end = t[s[j+1]], t[r[0]]
        events.append((j,start,end,start.year,r[1],wave.iloc[j],pct.iloc[j],normalized.iloc[j]))
d = pd.DataFrame(events,columns=["key","entry","exit","year","net","wave","pct","atr_mult"])
if fixed_atr:
    d = d[d.atr_mult.gt(1.5)].copy()


def schedule(g, previous_exit=pd.Timestamp.min, previous_wave=-1):
    picked = []
    for x in g.itertuples():
        if x.wave!=previous_wave and x.entry>previous_exit:
            previous_wave,previous_exit = x.wave,x.exit
            picked.append(x.Index)
    return g.loc[picked],previous_exit,previous_wave


annual,training,picks = [],[],[]
states = {mode:(pd.Timestamp.min,-1) for mode in (("atr15",) if fixed_atr else ("fixed","down","atr"))}
for year in range(2000,2027):
    hist = d[d.year.lt(year)&d.exit.dt.year.lt(year)]
    choices = []
    for cut in (() if fixed_atr else (.25,.5,.75,1.,1.25,1.5,2.)):
        train,_,_ = schedule(hist[hist.atr_mult.gt(cut)])
        n = len(train)//2
        first,second = train.net.iloc[:n].sum(),train.net.iloc[n:].sum()
        ok = len(train)>=20 and train.year.nunique()>=3 and min(first,second)>0
        training.append((year,cut,len(train),first,second,ok))
        if ok:
            choices.append((-(first+second),cut))
    cut = min(choices)[1] if choices else None
    this = d[d.year.eq(year)]
    ranges = {"fixed":this[this.pct.gt(.37632523647990723)],"down":this,
              "atr":this[this.atr_mult.gt(cut)] if cut is not None else this[this.pct.gt(.37632523647990723)]}
    if fixed_atr:
        ranges = {"atr15":this}
    for mode,g in ranges.items():
        trades,end,w = schedule(g,*states[mode])
        states[mode] = (end,w)
        frames = b["stream"]([cache[j] for j in trades.key])
        dd,p = b["joint"](frames,frames.iloc[:0])
        annual.append((year,mode,1.5 if fixed_atr else cut if mode=="atr" else np.nan,len(trades),trades.net.sum(),dd,p))
        picks.append(trades.assign(mode=mode))
a = pd.DataFrame(annual,columns=["year","mode","atr_threshold","trades","net","mdd_upper","mdd_pct"])
if fixed_atr:
    selected = pd.concat(picks)
    details = []
    for x in selected.itertuples():
        entry_price,fills = fill_details[x.key]
        q = dict(year=x.year,signal_time=t[e[x.key]],entry_time=x.entry,exit_time=x.exit,
                 prior_fall_points=drop.iloc[x.key],prior_atr=atr.iloc[x.key-1],
                 atr_trigger_points=1.5*atr.iloc[x.key-1],atr_multiple=x.atr_mult,
                 entry_open=ro[s[x.key+1]],entry_price_with_slip=entry_price,net=x.net)
        for slot,(j,price,at_open) in sorted(fills.items()):
            q.update({f"exit{slot+1}_time":t[j],f"exit{slot+1}_price":price,
                      f"exit{slot+1}_net":b["cash"](entry_price,price)})
        details.append(q)
    details = pd.DataFrame(details)
    assert len(a)==27 and details.signal_time.lt(details.entry_time).all()
    assert details.prior_fall_points.gt(details.atr_trigger_points).all()
    np.testing.assert_allclose(details.exit1_net+details.exit2_net,details.net,atol=1e-7)
    prefix = "hammer_atr15_full_stop" if full_stop else "hammer_atr15_fixed"
    details.to_csv(out/f"{prefix}_trades.csv",index=False)
    a.to_csv(out/f"{prefix}_annual.csv",index=False)
    print(a.tail().to_string(index=False))
    print("Total:",len(details),details.net.sum())
    sys.exit(0)
a.to_csv(out/"hammer_atr_annual.csv",index=False)
pd.concat(picks).to_csv(out/"hammer_atr_trades.csv",index=False)
pd.DataFrame(training,columns=["year","cut","n","first","second","eligible"]).to_csv(
    out/"hammer_atr_training.csv",index=False)
print(a[a.year.ge(2025)].round(4).to_string(index=False))
print(a[a.year.lt(2025)].groupby("mode")[["trades","net"]].sum().to_string())
print(a[a["mode"].eq("atr")].atr_threshold.notna().sum())
fig,axes = plt.subplots(3,1,figsize=(11,8),sharex=True,layout="constrained")
for ax,field,title in zip(axes,("trades","net","mdd_upper"),("Trades","Net after costs (NTD)","Minute drawdown upper bound (NTD)")):
    for name,g in a.groupby("mode"):
        ax.plot(g.year,g[field],label=name)
    ax.set_ylabel(title)
axes[0].legend()
fig.savefig(out/"hammer_atr_annual.png",dpi=150)
