import sys, datetime as D; sys.path.insert(0,"."); sys.path.insert(0,"tools")
import mc_report
from pathlib import Path
DL = Path(r"C:/Users/WILLY CHIU/Downloads")
def trades(f):
    wb = mc_report._open(DL / f); out=[]; cur=None
    for r in list(wb["交易明細"].iter_rows(values_only=True))[3:]:
        t=str(r[2] or "")
        dt = D.datetime.combine(r[4].date(), r[5]) if r[4] else None
        if "進入" in t: cur=[dt.isoformat(" ")[:16], r[3], r[6], r[8] or 0]
        elif "離開" in t and cur: out.append((cur[0], cur[1], cur[2], dt.isoformat(" ")[:16], str(r[3]), r[6], cur[3])); cur=None
    st=[r for r in wb["設定"].iter_rows(values_only=True) if any(c is not None for c in r)]
    return out, st, wb

import sys; sys.path.insert(0,"."); sys.path.insert(0,"tools")
T,_,_ = trades("TXF1  L6_MACrossShort_v1.0.0 策略回測績效報告.xls")
B,_,_ = trades("TXF1  L6_MACrossShort_v020_RESEARCH 策略回測績效報告.xls")
print("筆數", len(T), "11/20 基準", len(B), "前段逐筆相同:", T[:len(B)]==B)
micro = lambda t: t[6]/20 - (t[2]+t[5])*10*0.00002*2 - 12*2*2   # 同 tools/l6_stopline_check.py
def stats(ts, f):
    v=[f(t) for t in ts]; w=[x for x in v if x>0]; l=[x for x in v if x<=0]
    eq=pk=mdd=0; st=best=0; sa=besta=0
    for x in v:
        eq+=x; pk=max(pk,eq); mdd=min(mdd,eq-pk)
        if x<=0: st+=1; sa+=x
        else: st=0; sa=0
        if st>best or (st==best and sa<besta): best,besta=st,sa
    return dict(n=len(v), net=round(sum(v)), win=f"{len(w)/len(v):.1%}" if v else "-", pf=round(sum(w)/-sum(l),2) if l else None,
                mdd=round(mdd), streak=best, streak_amt=round(besta), worst=round(min(v)) if v else None, best=round(max(v)) if v else None, dd_now=round(eq-pk))
print("全期 MC口徑", stats(T, lambda t:t[6]))
print("全期 微台2口", stats(T, micro))
for y in range(2020,2027):
    print(y, stats([t for t in T if t[3][:4]==str(y)], micro))
s=stats([t for t in T if t[3]>="2025"], micro); print("2025-26 微台", s, "MDD/120k", f"{-s['mdd']/120000:.1%}")
s=stats([t for t in T if t[3]>="2023"], micro); print("2023-26 微台", s, "MDD/120k", f"{-s['mdd']/120000:.1%}")
print("最後 5 筆:")
for t in T[-5:]: print(t[0], t[4][:20], t[6], round(micro(t)))
