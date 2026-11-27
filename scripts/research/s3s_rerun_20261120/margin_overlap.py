"""S3_S 加進空方帳戶的保證金重疊：L2/L4/L6（投組報表）＋S3_S（單支報表 CSV）。
Usage: python -I scripts/research/s3s_rerun_20261120/margin_overlap.py <投組報表.xls> <S3_S trades.csv>
"""
import sys,csv,shutil,tempfile,datetime as dt,collections,openpyxl
tmp=tempfile.mkdtemp(); wb=openpyxl.load_workbook(shutil.copy(sys.argv[1],tmp+"/r.xlsx"),read_only=True,data_only=True)
rows=list(wb["交易明細"].iter_rows(values_only=True))[3:]
SIG={"TL":"L1","CR":"L2","TS":"L2","CL":"L3","CS":"L4","BL":"L5","SE":"L6"}
ev=[];cur=None
for r in rows:
    if r[1]=="TXF1": cur=(SIG[r[4][:2]], dt.datetime.combine(r[5].date(),r[6]), r[8])
    elif r[3] and "離開" in str(r[3]) and cur:
        s,t0,q=cur; ev+=[(t0,q,s),(dt.datetime.combine(r[5].date(),r[6]),-q,s)]; cur=None
S3=list(csv.DictReader(open(sys.argv[2],encoding="utf-8")))
for r in S3:
    q=int(r["qty"]); ev+=[(dt.datetime.strptime(r["entry_dt"],"%Y-%m-%d %H:%M"),q,"S3S"),(dt.datetime.strptime(r["exit_dt"],"%Y-%m-%d %H:%M"),-q,"S3S")]
ev=[e for e in ev if e[2] in ("L2","L4","L6","S3S")]; ev.sort(key=lambda e:(e[0],e[1]))
pos=collections.Counter(); blocked=[]
for t,q,s in ev:
    others=sum(v for k,v in pos.items() if k!=s)
    if q>0 and s=="S3S" and others+q>4: blocked.append((t,dict(pos)))
    pos[s]+=q
print("S3_S 進場時其他空方已有部位、合計會超過 4 口（14 萬）的次數：",len(blocked),"/",len(S3))
for t,p in blocked: print(" ",t,{k:v for k,v in p.items() if v})
