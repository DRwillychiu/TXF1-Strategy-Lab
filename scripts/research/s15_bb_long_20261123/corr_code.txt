"""S15 多方 vs L1–L6（MC 11/22 單支報表）：日損益相關、急跌後 5 個交易日損益。微台 2 口口徑（L 用 MC 淨值 ÷20；S15 點數×10×2）。輸出 corr.txt"""
import sys, datetime as dt, collections
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"account_dd_20261122"))
import account_dd as A
from bt import *
d=load(sys.argv[1])
cfgs={"A(up,sl1.75,dev0.3,mb8)":dict(sl_atr=1.75,dev_atr=0.3,trend="up",eod="day",max_bars=8),
      "B(無趨勢,sl1.5)":dict(sl_atr=1.5,dev_atr=0,trend="off",eod="day",max_bars=5)}
def tday(t):  # 夜盤 15:00 起歸下一交易日
    return (t+dt.timedelta(hours=9)).date()
L={}
for k in ("L1","L2","L3","L4","L5","L6"):
    tr,_=A.single(k); dd=collections.defaultdict(float)
    for t in tr: dd[tday(t["x"])]+=t["net"]
    L[k]=dd
start=max(min(v) for v in L.values()); end=min(max(v) for v in L.values())
# 日 K 收盤（MC 日 K 口徑）
m=fast.load_minutes(sys.argv[1]); db=m.daily()
days=[(np.datetime64(int(x),"m").astype(dt.datetime)).date() for x in db.ts]; cl=dict(zip(days,db.c))
D=[x for x in days if start<=x<=end]
out=[f"共同期間 {start} ~ {end}，交易日 {len(D)}"]
for name,k in cfgs.items():
    s=collections.defaultdict(float)
    for t in run(d,**k):
        s[tday(np.datetime64(t["x_ts"],"m").astype(dt.datetime))]+=t["pts"]*10*2
    S=np.array([s.get(x,0) for x in D]); P=sum(np.array([L[k].get(x,0) for x in D]) for k in L)
    out.append(f"\n{name}：期間 S15 淨 {S.sum():,.0f} 元（微台2口）、組合 L1–L6 淨 {P.sum():,.0f}")
    for k in L:
        v=np.array([L[k].get(x,0) for x in D]); out.append(f"  日損益相關 vs {k}: {np.corrcoef(S,v)[0,1]:+.3f}")
    out.append(f"  vs L1–L6 合計: {np.corrcoef(S,P)[0,1]:+.3f}")
    # 急跌：日 K 收盤對前一日 ≤ −2%，看當日起 5 個交易日
    ix={x:i for i,x in enumerate(D)}; ev=[]
    for i in range(1,len(D)):
        r=cl[D[i]]/cl[D[i-1]]-1
        if r<=-0.02: ev.append(i)
    sS=sum(S[i:i+5].sum() for i in ev); sP=sum(P[i:i+5].sum() for i in ev)
    out.append(f"  急跌日（日K ≤ −2%）{len(ev)} 次，之後 5 日：S15 {sS:,.0f}、L1–L6 {sP:,.0f}；組合在這些窗口虧的次數 {sum(P[i:i+5].sum()<0 for i in ev)}，其中 S15 為正 {sum((P[i:i+5].sum()<0) and (S[i:i+5].sum()>0) for i in ev)}")
    # 組合合併 MDD 比較
    def mdd(x): e=np.cumsum(x); return float((np.maximum.accumulate(np.r_[0,e])-np.r_[0,e]).max())
    out.append(f"  平倉日 MDD：L1–L6 {mdd(P):,.0f} → 加 S15 {mdd(P+S):,.0f}")
open("corr.txt","w",encoding="utf-8").write("\n".join(out)); print("\n".join(out))
