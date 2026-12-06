"""turn_profile.py 的統計與報告：軌跡摘要＋確認當下特徵分 5 組的成功率（比隨機基準多幾個百分點）。
分組切點只用 2018–24；2025–26 套同一切點。區間＝依日期叢集 bootstrap 1000 次。Bonferroni：17 特徵 × 5 週期 ＝ 85 次。
執行：python -I -X utf8 scripts/research/rebound_20261127/turn_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TFS = [5, 15, 30, 45, 60]
NTEST = 17 * 5
ZB = 3.24   # 0.05/85 雙尾


def spread(df, cuts, f):
    q = np.digitize(df[f].values, cuts)
    ex = (df.succ - df.p0).values
    e = [float(ex[q == i].mean()) if (q == i).sum() >= 20 else np.nan for i in range(5)]
    return q, ex, e


def boot(df, q, ex, rng, B=1000):
    d = pd.factorize(df.date)[0]
    nd = d.max() + 1
    hi, lo = (q == 4), (q == 0)
    sh = np.bincount(d, ex * hi, nd); ch = np.bincount(d, hi, nd)
    sl = np.bincount(d, ex * lo, nd); cl = np.bincount(d, lo, nd)
    w = rng.multinomial(nd, np.ones(nd) / nd, size=B).astype(float)
    s = (w @ sh) / (w @ ch) - (w @ sl) / (w @ cl)
    return float(np.std(s))


def main():
    base = Path(sys.argv[1]); out = base / "turn_out"
    rng = np.random.default_rng(20261128)
    prof = json.loads((out / "profiles.json").read_text(encoding="utf-8"))
    res = {"feat": {}, "prof": {}}
    feats = None
    for T in TFS:
        ff = pd.read_csv(out / f"features_{T}.csv", encoding="utf-8-sig")
        feats = [c for c in ff.columns if c not in ("succ", "p0", "year", "regime", "date", "legs")]
        ins, oos = ff[ff.year <= 2024], ff[ff.year >= 2025]
        rows = []
        for f in feats:
            x = ins[f].dropna()
            if x.nunique() < 5:
                continue
            cuts = np.unique(np.quantile(x, [0.2, 0.4, 0.6, 0.8]))
            if len(cuts) < 4:
                # 離散特徵（例如次數、分鐘）：用中位數切兩半，最小/最大組仍記在 q0/q4
                cuts = np.quantile(x, [0.2, 0.4, 0.6, 0.8], method="nearest")
            a = ins.dropna(subset=[f]); b = oos.dropna(subset=[f])
            qa, exa, ea = spread(a, cuts, f)
            qb, exb, eb = spread(b, cuts, f)
            sa = ea[4] - ea[0]; sb = eb[4] - eb[0]
            se = boot(a, qa, exa, rng)
            row = {"f": f, "T": T, "ins": [round(v * 100, 1) for v in ea], "oos": [round(v * 100, 1) for v in eb],
                   "sp_in": round(sa * 100, 1), "sp_oos": round(sb * 100, 1) if not np.isnan(sb) else None,
                   "z": round(sa / se, 2), "cuts": [round(float(c), 3) for c in cuts],
                   "n_in": int(len(a)), "n_oos": int(len(b))}
            row["pass"] = bool(abs(row["z"]) >= ZB and row["sp_oos"] is not None and np.sign(sa) == np.sign(sb))
            rows.append(row)
        res["feat"][str(T)] = rows
        # 多頭／空頭分開（只看 2018–26 全部，描述用）
        for zh in ("多頭", "空頭", "盤整"):
            g = ff[ff.regime == zh]
            res.setdefault("by_reg", {}).setdefault(str(T), {})[zh] = {
                "n": int(len(g)), "succ": round(float(g.succ.mean()) * 100, 1), "edge": round(float((g.succ - g.p0).mean()) * 100, 1)}
    # 軌跡摘要
    o = np.arange(-60, 61)
    for T in TFS:
        P = prof[str(T)]
        S = {}
        for gk, d in P.items():
            v, r, up, clv, px = (np.array(d[k], float) for k in ("vol", "rng", "upshare", "clv", "px"))
            def at(arr, lo, hi):
                mk = (o >= lo) & (o <= hi)
                return round(float(np.nanmean(arr[mk])), 2)
            S[gk] = {"n": d["n"], "vol_-60_-31": at(v, -60, -31), "vol_-10_-1": at(v, -10, -1), "vol_0": round(float(v[60]), 2),
                     "vol_1_10": at(v, 1, 10), "vol_31_60": at(v, 31, 60), "vol_peak_at": int(o[np.nanargmax(v)]),
                     "rng_-60_-31": at(r, -60, -31), "rng_-10_-1": at(r, -10, -1), "rng_0": round(float(r[60]), 2),
                     "rng_1_10": at(r, 1, 10), "rng_31_60": at(r, 31, 60),
                     "up_-10_-1": at(up, -10, -1), "up_0": round(float(up[60]), 2), "up_1_10": at(up, 1, 10), "up_31_60": at(up, 31, 60),
                     "clv_0": round(float(clv[60]), 2), "clv_-10_-1": at(clv, -10, -1),
                     "px_-60": round(float(px[0]), 2), "px_-10": round(float(px[50]), 2), "px_+10": round(float(px[70]), 2),
                     "px_+30": round(float(px[90]), 2), "px_+60": round(float(px[120]), 2)}
        res["prof"][str(T)] = S
    (out / "feat_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    # 主控台摘要
    for T in TFS:
        print("== T", T)
        for gk in ("all_s", "all_f", "bull_s", "bull_f", "bear_s", "bear_f"):
            if gk in res["prof"][str(T)]:
                print(gk, res["prof"][str(T)][gk])
        for r in sorted(res["feat"][str(T)], key=lambda r: -abs(r["z"]))[:6]:
            print("  ", r["f"], "in", r["ins"], "oos", r["oos"], "sp", r["sp_in"], r["sp_oos"], "z", r["z"], "PASS" if r["pass"] else "")
    print("by_reg", res["by_reg"])


if __name__ == "__main__":
    main()
