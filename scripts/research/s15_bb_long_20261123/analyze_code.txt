"""讀 opt_out.json，印報告用表格到 analyze.txt。"""
import json, numpy as np
from pathlib import Path
H=Path(__file__).parent; o=json.loads((H/"opt_out.json").read_text(encoding="utf-8"))
R=o["rows"]; L=[]
p=lambda *a: L.append(" ".join(str(x) for x in a))
f=lambda s:f"n={s['n']} PF={s['pf']:.2f} 淨={s['net']:.0f}點 MDD={s['mdd']:.0f}點"+(" 樣本不足" if s['n']<30 else "")
p("首根夜盤 ts(min)",o["first_night_ts"], np.datetime64(o["first_night_ts"],"m"))
base=[r for r in R if r["sl"]==1.5 and r["dev"]==0 and r["trend"]=="up" and r["mb"]==5]
for r in base: p("原稿參數 eod",r["eod"],"全",f(r["all"]),"| IS",f(r["is_"]),"| OOS",f(r["oos"]))
p("\n== 樣本內 PF 前 10（n≥30）及其樣本外 ==")
ok=[r for r in R if r["is_"]["n"]>=30]
for r in sorted(ok,key=lambda r:-r["is_"]["pf"])[:10]: p(r["sl"],r["dev"],r["trend"],r["eod"],r["mb"],"IS",f(r["is_"]),"| OOS",f(r["oos"]))
p("\n== 樣本內 PF>1 的組合比例；其中樣本外 PF>1 比例 ==")
a=[r for r in ok if r["is_"]["pf"]>1]; p(len(ok),len(a), sum(r["oos"]["pf"]>1 for r in a))
p("全部組合樣本外 PF>1：",sum(r["oos"]["pf"]>1 for r in R),"/",len(R))
for tr in ("up","off"):
  for eod in ("day","off"):
    for mb in (5,8):
      p(f"\n== 高原 PF（樣本內/樣本外）trend={tr} eod={eod} maxbars={mb}；列=停損ATR倍數 欄=偏離ATR門檻 ==")
      devs=sorted({r['dev'] for r in R}); p("sl\dev "+" ".join(f"{d:>11}" for d in devs))
      for sl in sorted({r['sl'] for r in R}):
        cells=[]
        for dv in devs:
          r=next(r for r in R if r["sl"]==sl and r["dev"]==dv and r["trend"]==tr and r["eod"]==eod and r["mb"]==mb)
          cells.append(f"{r['is_']['pf']:.2f}/{r['oos']['pf']:.2f}"+("*" if r['oos']['n']<30 else " "))
        p(f"{sl:>5} "+" ".join(f"{c:>11}" for c in cells))
      r0=next(r for r in R if r["sl"]==1.5 and r["dev"]==0 and r["trend"]==tr and r["eod"]==eod and r["mb"]==mb)
      p("  筆數 dev=0 sl=1.5：IS",r0['is_']['n'],"OOS",r0['oos']['n'])
p("\n== walk-forward 每年 ==")
for w in o["wf"]: p(w["year"],w["pick"],f"訓練高原PF={w['train_plateau_pf']:.2f}","測試",f(w["test"]))
p("WF 全",f(o["wf_all"])); p("WF 2019+",f(o["wf_oos"]))
(H/"analyze.txt").write_text("\n".join(L),encoding="utf-8"); print("\n".join(L))
