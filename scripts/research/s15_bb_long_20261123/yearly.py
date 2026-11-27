"""逐年：代表組合＋ trend=down（真正急跌趨勢中搶反彈）。輸出 yearly.txt"""
import sys; from bt import *
d=load(sys.argv[1]); L=[]
cfg=[("原稿 sl1.5 dev0 up orig mb5",dict(sl_atr=1.5,dev_atr=0,trend="up",eod="orig",max_bars=5)),
     ("A sl1.75 dev0.3 up day mb8",dict(sl_atr=1.75,dev_atr=0.3,trend="up",eod="day",max_bars=8)),
     ("B sl1.5 dev0 off day mb5",dict(sl_atr=1.5,dev_atr=0,trend="off",eod="day",max_bars=5)),
     ("C sl1.5 dev0 down day mb5",dict(sl_atr=1.5,dev_atr=0,trend="down",eod="day",max_bars=5)),
     ("D sl2.0 dev0.5 down day mb8",dict(sl_atr=2.0,dev_atr=0.5,trend="down",eod="day",max_bars=8))]
for name,k in cfg:
    t=run(d,**k); s=stats(t); L.append(f"\n{name}: 全 n={s['n']} PF={s['pf']:.2f} 淨={s['net']:.0f} MDD={s['mdd']:.0f}")
    for lo,hi in ((2000,2018),(2019,2026),(2017,2026)):
        ss=stats([x for x in t if lo<=mc_year(x['e_ts'])<=hi]); L.append(f"  {lo}-{hi} n={ss['n']} PF={ss['pf']:.2f} 淨={ss['net']:.0f} MDD={ss['mdd']:.0f}"+(" 樣本不足" if ss['n']<30 else ""))
    yrs={}
    for x in t: yrs.setdefault(mc_year(x['e_ts']),[]).append(x['pts'])
    L.append("  "+" ".join(f"{y}:{sum(v):+.0f}({len(v)})" for y,v in sorted(yrs.items())))
open("yearly.txt","w",encoding="utf-8").write("\n".join(L)); print("\n".join(L))
