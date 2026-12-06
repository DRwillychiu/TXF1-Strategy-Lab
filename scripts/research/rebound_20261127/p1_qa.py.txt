"""P1 RSI(2) 問答用的數字（11/28 Willy 9 題）：只描述，不當新策略判定（都是看過資料後的檢查）。

Q5 只做多頭有沒有比較好：同樣 RSI(2) < 10 進、站回 5 日線出、不設停損；
    A 收盤在 200 日線上（原版）／B 不看趨勢／C 只在 200 日線下
Q6 進場成本：訊號那天 13:45 收盤 vs 15:00 進場價的差；進場後到出場前又跌多少（最大浮虧）；
    進場後還有更低價的比例；如果改在 13:45 收盤買，每筆差多少
Q7 盈虧比、勝率、每筆期望值、MDD（原版第一階段逐筆，微台 1 口）
輸出：p1qa_out/qa.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/p1_qa.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_screen as PS  # noqa: E402


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 else None


def run_variant(m, b, mode):
    C = b["C"]
    n = len(C)
    sma200 = pd.Series(C).rolling(200).mean().values
    sma5 = pd.Series(C).rolling(5).mean().values
    rsi = PS.rsi_wilder(C, 2)
    trend = {"A": C > sma200, "B": np.isfinite(sma200), "C": C < sma200}[mode]
    ent = trend & (rsi < 10)
    ex = C > sma5
    start = np.searchsorted(b["date"], np.datetime64("2018-01-01"))
    tr, pos, j_in = [], False, None
    for t in range(max(start - 1, 200), n - 1):
        if not pos and ent[t] and b["date"][t + 1] >= np.datetime64("2018-01-01"):
            pos, j_in = True, t + 1
            continue
        if pos and ex[t] and t + 1 > j_in:
            k_in, k_out = b["i0"][j_in], b["i0"][t + 1]
            rec = PS.make_trade(m, mode, k_in, k_out, PS.n_settle_between(m, k_in, k_out))
            rec["j_in"], rec["j_sig"] = int(j_in), int(j_in - 1)
            tr.append(rec)
            pos = False
    d = pd.DataFrame(tr)
    d["pct"] = d.pnl / d.entry_raw * 100
    return d


def summ(d):
    w = d.pnl > 0
    eq = d.pnl.cumsum()
    return {"n": int(len(d)), "mean_pts": float(d.pnl.mean()), "mean_pct": float(d.pct.mean()), "t_pct": tstat(d.pct),
            "win": float(w.mean()), "avg_win_pts": float(d.pnl[w].mean()), "avg_loss_pts": float(-d.pnl[~w].mean()),
            "avg_win_pct": float(d.pct[w].mean()), "avg_loss_pct": float(-d.pct[~w].mean()),
            "mdd_pts": float((eq.cummax() - eq).max()), "sum_pts": float(d.pnl.sum()),
            "by_period": {nm: {"n": int(len(g)), "mean_pct": float(g.pct.mean()), "t": tstat(g.pct)}
                          for nm, g in (("2018-24", d[d.year < 2025]), ("2025-26", d[d.year >= 2025]))}}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "p1qa_out"
    out.mkdir(exist_ok=True)
    m = PS.load(src)
    b = PS.daily(m)
    res = {"Q5": {}}
    ds = {}
    for mode in ("A", "B", "C"):
        ds[mode] = run_variant(m, b, mode)
        res["Q5"][mode] = summ(ds[mode])
    d = ds["A"]
    rows = []
    for _, r in d.iterrows():
        ratio = PS.raw_ratio(m, r.k_in)
        k_sig_close = b["i1"][r.j_sig]
        c_sig = m["C"][k_sig_close] / ratio
        lo_after = m["L"][r.k_in:r.k_out + 1].min() / ratio
        lo_dip = min(b["L"][r.j_sig - 1], b["L"][r.j_sig]) / PS.raw_ratio(m, b["i1"][r.j_sig])
        rows.append({"gap_pts": r.entry_raw - 5 - c_sig, "gap_pct": (r.entry_raw - 5 - c_sig) / c_sig * 100,
                     "mae_pct": (lo_after - r.entry_raw) / r.entry_raw * 100, "lower_after": lo_after < r.entry_raw - 5,
                     "dip_low_to_entry_pct": (r.entry_raw - lo_dip) / r.entry_raw * 100,
                     "moc_minus_open_pts": (r.entry_raw - 5) - c_sig})
    q = pd.DataFrame(rows)
    res["Q6"] = {"gap_med_pts": float(q.gap_pts.median()), "gap_mean_pts": float(q.gap_pts.mean()),
                 "gap_up_share": float((q.gap_pts > 0).mean()), "gap_q": [float(x) for x in np.percentile(q.gap_pts, [10, 50, 90])],
                 "mae_med_pct": float(q.mae_pct.median()), "mae_q10_pct": float(np.percentile(q.mae_pct, 10)), "mae_min_pct": float(q.mae_pct.min()),
                 "lower_after_share": float(q.lower_after.mean()),
                 "dip_low_to_entry_med_pct": float(q.dip_low_to_entry_pct.median()),
                 "moc_gain_mean_pts": float(q.moc_minus_open_pts.mean())}
    a = res["Q5"]["A"]
    res["Q7"] = {"rr_pts": a["avg_win_pts"] / a["avg_loss_pts"], "rr_pct": a["avg_win_pct"] / a["avg_loss_pct"],
                 "win": a["win"], "ev_pts": a["mean_pts"], "ev_ntd": a["mean_pts"] * 10, "mdd_pts": a["mdd_pts"],
                 "mdd_ntd": a["mdd_pts"] * 10, "mdd_pct_150k": a["mdd_pts"] * 10 / 150000,
                 "worst_pts": float(d.pnl.min()), "worst_mae_pct": res["Q6"]["mae_min_pct"]}
    (out / "qa.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
