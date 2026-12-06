"""L7_ReboundLong｜停損研究：獨立審查重算（2026-12-04）。
由沒看過 l7_stop_run.py 的子 agent 只照 L7_STOP_CRITERIA_20261204.md 原文從原始 1 分 K 另寫；下面程式碼原封不動。
重算：壓力測試（k＝1.5／2／2.5）、防線①各組每口名目 % 合計、原版最賺 5 組保留。
執行（約 30 秒）：python -I -X utf8 scripts/research/rebound_20261127/l7_stop_review_indep.py
預期：k 最大值 10.620／13.690／16.811；regress 1.830／13.078／14.908；net20_s5 1.284／13.078／14.361；保留全部 1.000
"""
import pandas as pd, numpy as np, math
D="C:/Users/WILLY CHIU/Desktop/"
df=pd.read_csv(D+"Multichart_9/報價/近月數據/TXF1 1 分鐘.txt",skipinitialspace=True)
df.columns=[c.strip('<> ') for c in df.columns]
df['ts']=pd.to_datetime(df['Date'].str.strip()+' '+df['Time'].str.strip())
df=df.reset_index(drop=True)
gap=df.ts.diff()>pd.Timedelta(minutes=60)
df['sess']=gap.cumsum()
mod=df.ts.dt.hour*60+df.ts.dt.minute
day=(mod>=526)&(mod<=825)
el=np.where(day,mod-525,np.where(mod>900,mod-900,mod+540))
df['el']=el; df['day']=day
df['slot']=(df.el-1)//60
n=len(df)
g=df.groupby(['sess','slot'],sort=True)
bars=g.agg(o=('Open','first'),h=('High','max'),l=('Low','min'),c=('Close','last'),first=('ts','first'),last=('ts','last'),lel=('el','last'),day=('day','first'),i0=('ts',lambda s:s.index[0]),i1=('ts',lambda s:s.index[-1])).reset_index()
end=np.minimum((bars.slot+1)*60,np.where(bars.day,300,840))
bars['closed']=(bars.i1!=n-1)|(bars.lel==end)
pc=bars.c.shift(1)
tr=np.maximum(bars.h-bars.l,np.maximum((bars.h-pc).abs(),(bars.l-pc).abs()))
tr.iloc[0]=bars.h.iloc[0]-bars.l.iloc[0]
bars['atr']=tr.rolling(14).mean()
cb=bars[bars.closed]
lastb=cb.iloc[-1]
now=df.Close.iloc[-1]
atr=lastb.atr; atrp=atr/lastb.c
print("now",now,"ATR",atr,"pct",atrp,"lastbar",lastb['last'])
cand=cb[cb['first']>=pd.Timestamp('2018-01-01')].copy()
cand['drop']=(cand.o-cand.c)/cand.o
top=cand.nlargest(5,'drop')
rows=[]
for _,b in top.iterrows():
    entry=df.Open.iloc[int(b.i0)]
    r={'end':str(b['last']),'drop%':round(b['drop']*100,3)}
    for k in (1.5,2,2.5):
        net=math.floor(entry*(1-k*atrp))
        ex=None
        for i in range(int(b.i0)+1,int(b.i1)+1):
            if df.Low.iloc[i]<=net:
                ex=min(df.Open.iloc[i],net)-20;break
        if ex is None: ex=b.c+5
        loss=entry-ex+5
        r[f'k{k}']=round(loss/entry*now*2*200/2e6*100,3)
    rows.append(r)
t=pd.DataFrame(rows);print(t.to_string());print(t[['k1.5','k2','k2.5']].max())
B=D+"TXF1-Strategy-Lab/docs/research/rebound_20261127/l7_stop/"
tg={}
for tag in ['regress','net15_s5','net20_s5','net25_s5','net15_s20','net20_s20','net25_s20']:
    x=pd.read_csv(B+tag+"/trades.csv",encoding='utf-8-sig');x['pct']=x.net_pts/2/x.entry*100
    y=pd.to_datetime(x.entry_time).dt.year;tg[tag]=x
    print(tag,round(x.pct[y<=2025].sum(),3),round(x.pct[y==2026].sum(),3),round(x.pct.sum(),3),len(x))
R=tg['regress'].nlargest(5,'net_pts')
for tag,x in tg.items():
    m=x.set_index('entry_time').net_pts
    print(tag,round(min(m.get(e,0)/p for e,p in zip(R.entry_time,R.net_pts)),3))
