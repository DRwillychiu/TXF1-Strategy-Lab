"""S15 多方：參數格點、樣本內外、參數高原、walk-forward。輸出 opt_out.json ＋ opt.txt。
Usage: python -X utf8 opt.py <TXF1 1 分鐘.txt>
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np

from bt import load, mc_year, run, stats

HERE = Path(__file__).parent
SL = [0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0]
DEV = [0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0]
TREND = ["up", "off"]
EOD = ["day", "off"]
MAXB = [3, 5, 8, 12]
IS_END = 2018          # 樣本內 ≤ 2018，樣本外 2019–2026（寫死在看結果前）
MIN_N = 30


def tag(s):
    return "樣本不足" if s["n"] < MIN_N else ""


def main():
    d = load(sys.argv[1])
    first_night = next(int(t) for t, x in zip(d.ts, d.t) if x >= 1500 or x <= 500)
    rows = []
    for sl, dev, tr, eod, mb in itertools.product(SL, DEV, TREND, EOD, MAXB):
        t = run(d, sl_atr=sl, dev_atr=dev, max_bars=mb, eod=eod, trend=tr)
        ins = [x for x in t if mc_year(x["e_ts"]) <= IS_END]
        oos = [x for x in t if mc_year(x["e_ts"]) > IS_END]
        yrs = {}
        for x in t:
            yrs.setdefault(mc_year(x["e_ts"]), 0.0)
            yrs[mc_year(x["e_ts"])] += x["pts"]
        rows.append(dict(sl=sl, dev=dev, trend=tr, eod=eod, mb=mb, all=stats(t), is_=stats(ins), oos=stats(oos), yrs=yrs))
    # walk-forward：每年用之前全部資料（擴張窗）選參數；選法＝高原分數（同 trend/eod/mb 下 sl±1、dev±1 鄰居 PF 平均），n≥30
    key = lambda r: (r["sl"], r["dev"], r["trend"], r["eod"], r["mb"])
    cache = {key(r): run(d, sl_atr=r["sl"], dev_atr=r["dev"], max_bars=r["mb"], eod=r["eod"], trend=r["trend"]) for r in rows}
    wf, wf_trades = [], []
    for y in range(2010, 2027):
        score = {}
        for k, t in cache.items():
            s = stats([x for x in t if mc_year(x["e_ts"]) < y])
            score[k] = s["pf"] if s["n"] >= MIN_N and np.isfinite(s["pf"]) else np.nan
        best, bv = None, -1
        for k in cache:
            i, j = SL.index(k[0]), DEV.index(k[1])
            nb = [score.get((SL[a], DEV[b]) + k[2:]) for a in range(max(0, i - 1), min(len(SL), i + 2))
                  for b in range(max(0, j - 1), min(len(DEV), j + 2))]
            nb = [v for v in nb if v is not None and np.isfinite(v)]
            if len(nb) >= 6 and np.isfinite(score[k]):
                v = float(np.mean(nb))
                if v > bv:
                    best, bv = k, v
        if best is None:
            continue
        ty = [x for x in cache[best] if mc_year(x["e_ts"]) == y]
        wf_trades += ty
        wf.append(dict(year=y, pick=best, train_plateau_pf=bv, test=stats(ty)))
    out = dict(first_night_ts=first_night, rows=rows, wf=wf, wf_all=stats(wf_trades),
               wf_oos=stats([x for x in wf_trades if mc_year(x["e_ts"]) > IS_END]))
    (HERE / "opt_out.json").write_text(json.dumps(out, default=float, ensure_ascii=False))
    print("wf_all", out["wf_all"], "\nwf_oos", out["wf_oos"])


if __name__ == "__main__":
    main()
