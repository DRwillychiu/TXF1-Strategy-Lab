"""60 分 K 的下殺反彈現象（建議的操作週期），加上各週期「一般波動 vs 成本」的比較。

(1) 各週期：單根 K 棒報酬標準差換成現在指數的點數（中位數），和來回成本 11.83 點比。
(2) 60 分 K 下殺事件（最近 4 根跌 ≥ kσ，k＝2、3；事件間隔 ≥ 4 根），之後 4、8 根（約半天、一天）的報酬：
    依 a. 波動格局：當下 σ ÷ 過去一年 σ 的中位數（只用過去）→ 低／中／高三組
       b. 訊號那根在：日盤開盤（08:46–09:59）／其他日盤／夜盤
       c. 趨勢：收盤在過去 20 個交易日（380 根）均價之上／之下
    分 2018–2023、2024–2026、全部；超額＝減去同期間全部 K 棒的平均。
輸出：plunge_timeframes/h60_phenomenon.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_60m.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plunge_phenomenon as PH  # noqa: E402
import plunge_timeframes as TF  # noqa: E402

P_NOW, COST = 37854.0, 11.834
PERIODS = {"IS_2018_2023": ("2018-01-01", "2023-12-31"), "OOS_2024_2026": ("2024-01-01", "2026-11-25"),
           "ALL_2018_2026": ("2018-01-01", "2026-11-25")}


def stats(x):
    x = np.asarray(x, float)
    if len(x) < 5:
        return {"n": int(len(x))}
    return {"n": int(len(x)), "mean": float(x.mean()), "t": float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "plunge_timeframes"
    ts, O, H, L, C, V, sess, sidx = PH.load(src)
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    res = {"typical_move": {}}
    b60 = None
    for T in (5, 15, 60, "D"):
        b = TF.bars(ts, O, H, L, C, V, sess, sidx, T)
        r = np.diff(np.log(b.C.values))
        recent = b.ts.values[1:] >= np.datetime64("2025-07-01")
        res["typical_move"][str(T)] = {"bar_sd_pts_all": float(np.std(r) * P_NOW),
                                       "bar_sd_pts_recent": float(np.std(r[recent]) * P_NOW),
                                       "cost_over_bar_sd_recent": float(COST / (np.std(r[recent]) * P_NOW))}
        if T == 60:
            b60 = b
    b = b60
    lc = np.log(b.C.values)
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * 19
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    regime = sig / pd.Series(sig).rolling(250 * 19, min_periods=60 * 19).median().values      # 只用過去
    z4 = np.full(len(lc), np.nan)
    z4[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    ma = pd.Series(b.C.values).rolling(W, min_periods=W // 2).mean().shift(1).values
    tsv = b.ts.values
    hh = b.ts.dt.hour.values * 100 + b.ts.dt.minute.values
    where = np.where(b.sess.values == 1, "night", np.where(hh <= 959, "day_open", "day_other"))
    Cv = b.C.values
    q1, q2 = np.nanpercentile(regime, [33.3, 66.7])
    res["regime_cuts"] = [float(q1), float(q2)]
    res["h60"] = {}
    for k in (2.0, 3.0):
        ev, last = [], -99
        for t in np.flatnonzero(np.nan_to_num(z4, nan=0) <= -k):
            if t - last >= 4:
                ev.append(t)
                last = t
        ev = np.array(ev)
        for pname, (a, z) in PERIODS.items():
            lo, hi = np.datetime64(a), np.datetime64(z) + np.timedelta64(1, "D")
            for h in (4, 8):
                sel = ev[(tsv[ev] >= lo) & (tsv[ev] < hi) & (ev + h < len(Cv))]
                allb = np.arange(len(Cv) - h)
                allb = allb[(tsv[allb] >= lo) & (tsv[allb] < hi)]
                base_ = float(np.mean((Cv[allb + h] / Cv[allb] - 1) * P_NOW))
                exc = (Cv[sel + h] / Cv[sel] - 1) * P_NOW - base_
                net = (Cv[sel + h] / Cv[sel] - 1) * P_NOW - COST
                key = f"k{k:g}_{pname}_h{h}"
                g = {"all": stats(exc), "net_all": stats(net)}
                rg = regime[sel]
                for lab, m in (("vol_low", rg <= q1), ("vol_mid", (rg > q1) & (rg <= q2)), ("vol_high", rg > q2)):
                    g[lab] = stats(exc[m])
                    g[lab + "_net"] = stats(net[m])
                for lab in ("day_open", "day_other", "night"):
                    g[lab] = stats(exc[where[sel] == lab])
                above = Cv[sel] >= ma[sel]
                g["above_ma"] = stats(exc[above])
                g["below_ma"] = stats(exc[~above])
                res["h60"][key] = g
    (out / "h60_phenomenon.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("typical", {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in res["typical_move"].items()})
    print("regime cuts", res["regime_cuts"])
    for key, g in res["h60"].items():
        def s(x):
            return f"{x['n']}:{x.get('mean', float('nan')):+.0f}({x.get('t', float('nan')):+.1f})"
        print(key, "all", s(g["all"]), "net", s(g["net_all"]), "| vol L/M/H", s(g["vol_low"]), s(g["vol_mid"]), s(g["vol_high"]),
              "| open/other/night", s(g["day_open"]), s(g["day_other"]), s(g["night"]), "| above/below MA", s(g["above_ma"]), s(g["below_ma"]))


if __name__ == "__main__":
    main()
