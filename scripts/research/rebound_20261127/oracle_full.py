"""Full raw-minute oracle diagnostics. No realtime-entry claim."""
from pathlib import Path
import json
import math
import hashlib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "oracle_full"
OUT.mkdir(exist_ok=True)
SCALES = (.005,.01,.02,.03,.05)
PLANS = ("A","B","C")

def pivots(high, low, start, end, threshold):
    """Return retrospective extrema and their later confirmation timestamps."""
    result=[]
    direction=0
    hi=high[start]
    lo=low[start]
    hi_i=lo_i=start
    for i in range(start+1,end):
        if direction>=0:
            if high[i]>hi:
                hi,hi_i=high[i],i
            if low[i]<=hi*(1-threshold) and (direction==1 or hi_i<i):
                result.append((hi_i,hi,"H",i))
                direction=-1
                lo,lo_i=low[i],i
                continue
        if direction<=0:
            if low[i]<lo:
                lo,lo_i=low[i],i
            if high[i]>=lo*(1+threshold) and (direction==-1 or lo_i<i):
                result.append((lo_i,lo,"L",i))
                direction=1
                hi,hi_i=high[i],i
    return result

def execution(open_, high, low, close, entry, end, bottom, drop, slip, plan):
    """Two contracts; stop before limit on an ambiguous bar."""
    entry_price=open_[entry]+slip
    stop=math.floor(bottom)-1
    targets=[math.ceil(entry_price+drop/2)]*2
    if plan in ("B","C"):
        targets[0]=math.ceil(entry_price+drop/4)
    if plan=="C":
        targets[1]=math.inf
    active=[True,True]
    exits=[]
    reasons=[]
    ambiguity=0
    peak=entry_price
    runner_stop=stop
    for i in range(entry,end+1):
        for lot in (0,1):
            if not active[lot]:
                continue
            effective=max(stop,runner_stop) if plan=="C" and lot==1 else stop
            stop_hit=low[i]<=effective
            limit_hit=high[i]>targets[lot]
            ambiguity+=int(stop_hit and limit_hit)
            if stop_hit:
                exits.append(min(open_[i],effective)-slip)
                reasons.append("stop")
                active[lot]=False
            elif limit_hit:
                exits.append(targets[lot])
                reasons.append("limit")
                active[lot]=False
        if not any(active):
            break
        peak=max(peak,high[i])
        if plan=="C" and peak>entry_price:
            runner_stop=max(runner_stop,math.floor(entry_price+(peak-entry_price)*.5))
    for lot in (0,1):
        if active[lot]:
            exits.append(close[end]-slip)
            reasons.append("time")
    tax=sum((entry_price+x)*.00002 for x in exits)
    gross=sum(x-entry_price for x in exits)
    fee=2*70/200
    return dict(net_pts=gross-fee-tax,net_ntd=(gross-fee-tax)*200,
                gross_fill_pts=gross,fee_pts=fee,tax_pts=tax,
                slippage_pts=(2+reasons.count("stop")+reasons.count("time"))*slip,
                ambiguity=ambiguity,limits=reasons.count("limit"),
                stops=reasons.count("stop"),times=reasons.count("time"),
                exit_index=i)

def checks():
    def run(o,h,l,c,plan="B"):
        return execution(np.array(o,float),np.array(h,float),np.array(l,float),np.array(c,float),0,len(o)-1,90,40,5,plan)
    both=run([100],[140],[80],[110])
    assert both["stops"]==2 and both["limits"]==0 and both["ambiguity"]==2
    equal=run([100],[115],[95],[110])
    assert equal["limits"]==0
    jump=run([80],[90],[70],[85])
    assert jump["gross_fill_pts"]==-20
    stagger=run([100,120],[116,130],[95,110],[110,125])
    assert stagger["limits"]==2
    trailing=run([100,110],[130,120],[100,105],[120,110],"C")
    assert trailing["limits"]==1 and trailing["stops"]==1
    flat=run([100],[100],[100],[100],"A")
    assert abs(flat["net_pts"]-(-20-.7-(105+95)*.00002*2))<1e-8
    assert execution(np.array([100]),np.array([100]),np.array([100]),np.array([100]),0,0,90,40,0,"A")["net_pts"]<0
    print("synthetic checks 7 passed")

def main():
    checks()
    src=next((ROOT/".cache/quotes_merged").glob("*.txt"))
    raw=pd.read_csv(src,skipinitialspace=True)
    raw.columns=raw.columns.str.strip(" <>")
    ts=pd.DatetimeIndex(pd.to_datetime(raw.Date+" "+raw.Time,format="mixed"))
    o,h,l,c=(raw[x].to_numpy(float) for x in ("Open","High","Low","Close"))
    years=ts.year.to_numpy()
    gaps=np.r_[0,np.diff(ts.values).astype("timedelta64[m]").astype(int)]
    coverage=raw.groupby(years).size().rename("raw_rows").to_frame()
    coverage["rows_processed"]=coverage.raw_rows
    coverage.to_csv(OUT/"raw_coverage.csv",encoding="utf-8-sig")
    ledger=[]
    trades=[]
    tails=[]
    delay_audit=[]
    for gap_limit in (1,60):
        starts=np.r_[0,np.flatnonzero(gaps>gap_limit)]
        ends=np.r_[starts[1:],len(raw)]
        for scale in SCALES:
            count=0
            for start,end in zip(starts,ends):
                pp=pivots(h,l,start,end,scale)
                terminal_kind="initial_unclassified" if not pp else ("unconfirmed_low" if pp[-1][2]=="H" else "unconfirmed_high")
                tails.append(dict(gap_limit=gap_limit,scale=scale,year=int(years[end-1]),
                                  minutes=int(end-start),pivots=len(pp),terminal_kind=terminal_kind))
                for j,p in enumerate(pp):
                    low_i,bottom,kind,confirmed=p
                    if kind!="L":
                        continue
                    if j==0 or pp[j-1][2]!="H":
                        ledger.append(dict(gap_limit=gap_limit,scale=scale,year=int(years[low_i]),low_index=low_i,status="initial_low_no_prior_high"))
                        continue
                    high_i,prior_high=pp[j-1][:2]
                    entry=low_i+1
                    next_peak=pp[j+1][0] if j+1<len(pp) and pp[j+1][2]=="H" else -1
                    status="eligible" if entry<end and gaps[entry]==1 else "next_minute_missing"
                    rec=dict(gap_limit=gap_limit,scale=scale,year=int(years[low_i]),
                             low_index=low_i,low_time=str(ts[low_i]),confirmation_time=str(ts[confirmed]),
                             confirmation_delay=int(confirmed-low_i),prior_high_index=int(high_i),
                             same_bar_confirmation=confirmed==low_i,
                             drop_pts=float(prior_high-bottom),next_peak_index=int(next_peak),
                             status=status,known_peak_before_entry=next_peak>=0 and next_peak<entry)
                    if status=="eligible":
                        stop_end=min(entry+59,end-1)
                        window_h=h[entry:stop_end+1]
                        best=int(np.argmax(window_h))+entry
                        entry_fill=o[entry]+5
                        max_exit=h[best]-5
                        rec.update(year=int(years[entry]),entry_index=int(entry),end_index=int(stop_end),
                                   window_truncated=stop_end-entry+1<60,available_bars=int(stop_end-entry+1),
                                   entry_jump=float(o[entry]-bottom),mfe60=float(h[best]-o[entry]),
                                   upper_net60=float(max_exit-entry_fill-.35-(entry_fill+max_exit)*.00002),
                                   mae60=float(max(0,entry_fill-l[entry:stop_end+1].min())),
                                   mae_before_best=float(max(0,entry_fill-l[entry:best+1].min())),
                                   minutes_to_best=int(best-entry+1),
                                   prelow_max_bar_share=float(np.max(h[high_i:low_i+1]-l[high_i:low_i+1])/(prior_high-bottom)),
                                   night=int(ts[entry].hour>=15 or ts[entry].hour<6))
                        if next_peak>=entry:
                            actual_end=min(next_peak,end-1)
                            rec["rebound_peak_available"]=float(np.max(h[entry:actual_end+1])-o[entry])
                        for delay in (1,2,3,5):
                            en=low_i+delay
                            if en>=end or int((ts[en]-ts[low_i]).total_seconds()/60)!=delay:
                                delay_audit.append(dict(gap_limit=gap_limit,scale=scale,year=int(years[low_i]),delay=delay,status="minute_missing"))
                                continue
                            invalid=delay>1 and np.min(l[low_i+1:en])<bottom
                            delay_audit.append(dict(gap_limit=gap_limit,scale=scale,year=int(years[low_i]),delay=delay,status="broken_low" if invalid else "entered"))
                            for slip in (0,5,10):
                                if gap_limit==60 and (delay!=1 or slip!=5):
                                    continue
                                for plan in PLANS:
                                    if invalid:
                                        continue
                                    finish=min(en+59,end-1)
                                    execution_row=execution(o,h,l,c,en,finish,bottom,prior_high-bottom,slip,plan)
                                    execution_row.update(gap_limit=gap_limit,scale=scale,year=int(years[en]),
                                                         low_index=int(low_i),entry_index=int(en),window_end=int(finish),
                                                         delay=delay,slip=slip,plan=plan,night=rec["night"])
                                    trades.append(execution_row)
                    ledger.append(rec)
                    count+=1
            print("processed",gap_limit,scale,count,flush=True)
    events=pd.DataFrame(ledger)
    tr=pd.DataFrame(trades)
    events.to_csv(OUT/"events.csv",index=False,encoding="utf-8-sig")
    tr.to_csv(OUT/"trades.csv",index=False,encoding="utf-8-sig")
    pd.DataFrame(tails).to_csv(OUT/"segments.csv",index=False,encoding="utf-8-sig")
    pd.DataFrame(delay_audit).groupby(["gap_limit","scale","year","delay","status"]).size().unstack(fill_value=0).to_csv(OUT/"delay_coverage.csv",encoding="utf-8-sig")
    counts=events.groupby(["gap_limit","scale","year","status"]).size().unstack(fill_value=0)
    index=pd.MultiIndex.from_product([[1,60],SCALES,sorted(set(years))],names=["gap_limit","scale","year"])
    counts.reindex(index,fill_value=0).to_csv(OUT/"event_coverage.csv",encoding="utf-8-sig")
    ev=events[events.status=="eligible"]
    ev.groupby(["gap_limit","scale","year"])[["entry_jump","mfe60","upper_net60","mae60","mae_before_best","minutes_to_best"]].agg(["count","mean","median","max"]).reindex(index).to_csv(OUT/"annual_geometry.csv",encoding="utf-8-sig")
    annual=tr.groupby(["gap_limit","scale","year","delay","slip","plan"]).agg(n=("net_pts","size"),mean_pts=("net_pts","mean"),median_pts=("net_pts","median"),total_ntd=("net_ntd","sum"),worst_pts=("net_pts","min"),ambiguities=("ambiguity","sum"),limits=("limits","sum"),stops=("stops","sum"),times=("times","sum"))
    full_keys=[(gap,scale,int(year),delay,slip,plan) for gap in (1,60) for scale in SCALES for year in sorted(set(years)) for delay in (1,2,3,5) for slip in (0,5,10) for plan in PLANS if gap==1 or (delay==1 and slip==5)]
    annual=annual.reindex(pd.MultiIndex.from_tuples(full_keys,names=annual.index.names))
    for column in ("n","total_ntd","ambiguities","limits","stops","times"):
        annual[column]=annual[column].fillna(0)
    annual.to_csv(OUT/"annual_plans.csv",encoding="utf-8-sig")
    tr.groupby(["gap_limit","scale","delay","slip","plan"]).agg(n=("net_pts","size"),mean_pts=("net_pts","mean"),median_pts=("net_pts","median"),worst_pts=("net_pts","min"),ambiguities=("ambiguity","sum")).to_csv(OUT/"summary.csv",encoding="utf-8-sig")
    # One scale and one plan at a time, reject overlapping entries.
    nonoverlap=[]
    for key,g in tr[(tr.delay==1)&(tr.slip==5)].groupby(["gap_limit","scale","plan"]):
        free=-1
        for item in g.sort_values("entry_index").to_dict("records"):
            if item["entry_index"]>free:
                nonoverlap.append(item)
                free=item["exit_index"]
    pd.DataFrame(nonoverlap).groupby(["gap_limit","scale","year","plan"]).agg(n=("net_pts","size"),mean_pts=("net_pts","mean"),total_ntd=("net_ntd","sum")).to_csv(OUT/"nonoverlap_annual.csv",encoding="utf-8-sig")
    manifest=dict(raw_rows=len(raw),raw_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),years=sorted(int(y) for y in set(years)),scales=list(SCALES),fee_per_side_ntd=35,tax_rate=.00002,events=len(events),simulations=len(tr),synthetic_checks=7)
    (OUT/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(json.dumps(manifest),flush=True)

if __name__=="__main__":
    main()

