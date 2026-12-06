"""操作週期比較：5 分、15 分、60 分、日 K，各自看「下殺後之後幾根 K 棒」的現象。

同一套定義（每個週期都一樣）：
  下殺：最近 4 根 K 棒的對數報酬 ÷（前 20 個交易日的單根報酬標準差 × √4）≤ −k，k ＝ 2、3
  去重：事件之間至少隔 4 根
  之後：第 1、2、4、8 根收盤的報酬；換成現在指數（37,854）的點數；扣大台來回成本 11.83 點
  對照：同一週期、全部 K 棒的平均（無條件）→ 超額
  再破底：之後 h 根內最低價跌破訊號那根的最低價的比例
  分三段：2018–2023、2024–2026-11、近期 2025-07～2026-11
K 棒：日盤、夜盤都算（各自在時段內切，不跨時段）；日 K 只用日盤（收盤到收盤，含夜盤變化）。
價格：乘比例換月調整（plunge_phenomenon.roll_adjust）。

輸出：plunge_timeframes/timeframes.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_timeframes.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plunge_phenomenon as PH  # noqa: E402

P_NOW, COST = 37854.0, 11.834
BARS_PER_DAY = {5: 60 + 168, 15: 20 + 56, 60: 5 + 14, "D": 1}
PERIODS = {"IS_2018_2023": ("2018-01-01", "2023-12-31"), "OOS_2024_2026": ("2024-01-01", "2026-11-25"),
           "recent_2025H2_2026": ("2025-07-01", "2026-11-25")}


def bars(ts, O, H, L, C, V, sess, sidx, T):
    df = pd.DataFrame({"ts": ts, "O": O, "H": H, "L": L, "C": C, "V": V, "sess": sess, "sidx": sidx})
    if T == "D":
        df = df[df.sess == 0].copy()
        df["key"] = df.ts.dt.date
        g = df.groupby("key", sort=True)
    else:
        skey = np.where(df.sess == 0, df.ts.dt.date, (df.ts - pd.Timedelta(hours=6)).dt.date)
        df["key"] = [f"{k}_{s}_{(i - 1) // T:04d}" for k, s, i in zip(skey, df.sess, df.sidx)]
        g = df.groupby("key", sort=False)
    b = g.agg(ts=("ts", "first"), O=("O", "first"), H=("H", "max"), L=("L", "min"), C=("C", "last"),
              V=("V", "sum"), sess=("sess", "first"), sidx=("sidx", "first")).sort_values("ts").reset_index(drop=True)
    return b


def analyse(b, T):
    lc = np.log(b.C.values)
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * BARS_PER_DAY[T]
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z4 = np.full(len(lc), np.nan)
    z4[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    ts = b.ts.values
    Cv, Lv = b.C.values, b.L.values
    hh = b.ts.dt.hour.values * 100 + b.ts.dt.minute.values
    is_open = (b.sess.values == 0) & (hh <= 959) if T != "D" else np.zeros(len(b), bool)
    out = {}
    for k in (2.0, 3.0):
        ev, last = [], -99
        for t in np.flatnonzero(np.nan_to_num(z4, nan=0) <= -k):
            if t - last >= 4:
                ev.append(t)
                last = t
        ev = np.array(ev)
        for pname, (a, z) in PERIODS.items():
            lo, hi = np.datetime64(a), np.datetime64(z) + np.timedelta64(1, "D")
            for h in (1, 2, 4, 8):
                sel = ev[(ts[ev] >= lo) & (ts[ev] < hi) & (ev + h < len(Cv))]
                if len(sel) < 5:
                    continue
                fwd = (Cv[sel + h] / Cv[sel] - 1) * P_NOW
                allb = np.arange(len(Cv) - h)
                allb = allb[(ts[allb] >= lo) & (ts[allb] < hi)]
                base = float(np.mean((Cv[allb + h] / Cv[allb] - 1) * P_NOW))
                brk = np.array([Lv[t + 1:t + h + 1].min() < Lv[t] for t in sel])
                op = is_open[sel]
                key = f"k{k:g}_{pname}_h{h}"
                out[key] = {"n": int(len(sel)), "gross_pts": float(fwd.mean()), "median_pts": float(np.median(fwd)),
                            "excess_pts": float(fwd.mean() - base),
                            "t_excess": float((fwd.mean() - base) / (fwd.std(ddof=1) / math.sqrt(len(fwd)))) if len(fwd) > 1 else None,
                            "net_pts": float(fwd.mean() - COST), "win_net": float(np.mean(fwd - COST > 0)),
                            "p_break_low": float(brk.mean()),
                            "open_share": float(op.mean()),
                            "net_open": float(np.mean(fwd[op]) - COST) if op.any() else None,
                            "net_other": float(np.mean(fwd[~op]) - COST) if (~op).any() else None}
    return out


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "plunge_timeframes"
    out.mkdir(parents=True, exist_ok=True)
    ts, O, H, L, C, V, sess, sidx = PH.load(src)
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    res = {}
    for T in (5, 15, 60, "D"):
        b = bars(ts, O, H, L, C, V, sess, sidx, T)
        res[str(T)] = {"n_bars": len(b), "results": analyse(b, T)}
        print("TF", T, "bars", len(b))
    (out / "timeframes.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for T, v in res.items():
        for key, x in v["results"].items():
            if key.startswith("k2") or key.startswith("k3"):
                print(T, key, "n", x["n"], "gross %.1f excess %.1f (t %.2f) net %.1f win %.2f brk %.2f open %.2f" % (
                    x["gross_pts"], x["excess_pts"], x["t_excess"] or 0, x["net_pts"], x["win_net"], x["p_break_low"], x["open_share"]))


if __name__ == "__main__":
    main()
