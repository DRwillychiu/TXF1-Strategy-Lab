import openpyxl,sys,io,shutil,tempfile,re,datetime as dt,collections
rep,pf,pla,outp=sys.argv[1:5]
o=io.open(outp,'w',encoding='utf-8')
def wbk(p):
    t=tempfile.mkdtemp(); return openpyxl.load_workbook(shutil.copy(p,t+'/x.xlsx'),read_only=True,data_only=True)
# --- params vs pla defaults (in order)
w=wbk(rep)
cfg={r[0]:r[1] for r in w['設定'].iter_rows(values_only=True) if r and r[0]}
vals=[v.strip() for v in cfg['策略參數'].strip('()').split(',')]
txt=open(pla,encoding='ascii').read()
txt=re.sub(r'\{.*?\}','',txt,flags=re.S); txt=re.sub(r'//[^\n]*','',txt)
m=re.search(r'\binputs?\s*:(.*?);',txt,flags=re.S|re.I)
ins=re.findall(r'([A-Za-z_]\w*)\s*\(\s*([^()]*?)\s*\)',m.group(1))
o.write('params report %d, pla %d\n'%(len(vals),len(ins)))
bad=0
for (n,d),v in zip(ins,vals):
    try: same=float(d)==float(v)
    except ValueError: same=d.lower()==v.lower()
    if not same: bad+=1; o.write('  DIFF %s pla=%s report=%s\n'%(n,d,v))
o.write('param diffs: %d\n'%bad)
for k in ('開始日期','結束日期','滑價','佣金','壓縮','細部資料','每點的契約價值','原始資本'): o.write('%s: %s\n'%(k,cfg.get(k)))
# --- trades
def trades(rows,off):
    out=[]; cur=None
    for r in rows:
        r=r[off:]
        if r[1] is None or not isinstance(r[2],str): continue
        if r[2].startswith('進入'): cur=[r[2],r[3],r[4],r[5],r[6],r[7],r[12],r[14]]
        elif r[2].startswith('離開') and cur: out.append(tuple(cur+[r[3],r[4],r[5],r[6],r[7]])); cur=None
    return out
rr=list(w['交易明細'].iter_rows(values_only=True))[3:]
A=trades([(r[0],)+r for r in rr],1)  # pad not needed
A=[]
cur=None
for r in rr:
    if isinstance(r[2],str) and r[2].startswith('進入'): cur=dict(sig=r[3],d=r[4],t=r[5],px=r[6],q=r[7],pnl=r[8],mfe=r[12],mae=r[14])
    elif isinstance(r[2],str) and r[2].startswith('離開') and cur: cur.update(xs=r[3],xd=r[4],xt=r[5],xp=r[6]); A.append(cur); cur=None
o.write('report trades %d\n'%len(A))
wp=wbk(pf); pr=list(wp['交易明細'].iter_rows(values_only=True))[3:]
B=[];cur=None
for r in pr:
    if not isinstance(r[3],str): continue
    if r[3].startswith('進入'):
        cur=dict(sig=r[4],d=r[5],t=r[6],px=r[7],q=r[8],mfe=r[13],mae=r[15]) if (r[1]=='TXF1' and str(r[4])[:2]=='BL') else None
    elif r[3].startswith('離開') and cur: cur.update(xs=r[4],xd=r[5],xt=r[6],xp=r[7]); B.append(cur); cur=None
o.write('portfolio L5 trades total %d\n'%len(B))
start=A[0]['d']
Bw=[b for b in B if b['d']>=start]
o.write('portfolio L5 trades from %s: %d\n'%(start.date(),len(Bw)))
K=('sig','d','t','px','q','xs','xd','xt','xp','mfe','mae')
diff=0
for i in range(max(len(A),len(Bw))):
    a=A[i] if i<len(A) else None; b=Bw[i] if i<len(Bw) else None
    if a is None or b is None or any(a[k]!=b[k] for k in K):
        diff+=1
        if diff<=10: o.write('  DIFF #%d\n    rep %s\n    pf  %s\n'%(i+1,a and {k:a[k] for k in K},b and {k:b[k] for k in K}))
o.write('trade-by-trade diffs: %d\n'%diff)
# --- yearly + per-trade points
yr=collections.defaultdict(lambda:[0,0,0])
for a in A:
    y=a['xd'].year; yr[y][0]+=1; yr[y][1]+=a['pnl']; yr[y][2]+=a['pnl']>0
for y in sorted(yr): o.write('year %d: trades %d net %d wins %d\n'%(y,*yr[y]))
o.write('net total %d\n'%sum(a['pnl'] for a in A))
big=[(a['d'].date(),a['sig'],a['q'],a['px']-a['xp'],a['pnl']) for a in A if (a['px']-a['xp'])>=300]
o.write('losses >=300 pts per contract: %s\n'%big)
post=[(a['d'].date(),a['sig'],a['xs'],a['xp']-a['px'],a['pnl']) for a in A if a['d']>=dt.datetime(2026,10,5)]
o.write('trades since 2026-10-05: %s\n'%post)
o.write('last trade entry %s exit %s %s\n'%(A[-1]['d'],A[-1]['xd'],A[-1]['xt']))
# --- closed-trade drawdown, micro conversion
eq=pk=0; mdd=0; pkd=trd=None; cpk=None
for a in A:
    eq+=a['pnl']
    if eq>pk: pk=eq; cpk=a['xd']
    if pk-eq>mdd: mdd=pk-eq; pkd=cpk; trd=a['xd']
o.write('closed-trade MDD %d (micro %d, %.1f%% of 150k) peak %s trough %s\n'%(mdd,mdd/20,mdd/20/150000*100,pkd,trd))
o.write('report MaxDD intraday -1308400 -> micro %d = %.1f%% of 150k\n'%(1308400/20,1308400/20/150000*100))
o.write('net micro %d; 2026 micro %d\n'%(1315800/20,1006800/20))
o.write('since 10/5 net %d micro %d\n'%(sum(x[4] for x in post),sum(x[4] for x in post)/20))
o.write('max single loss %d micro %d = %.1f%% of 150k\n'%(min(a['pnl'] for a in A),min(a['pnl'] for a in A)/20,-min(a['pnl'] for a in A)/20/150000*100))
