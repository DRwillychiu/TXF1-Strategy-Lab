"""把第 4 步的「急殺」「高點」換成 Willy 的說法：X 分鐘內跌 Y%。

(1) 急殺門檻（最近 4 根 60 分 K 跌 ≥ 2σ×√4）換算成百分比：Y ＝ 1 − exp(−2 × σ × 2)，σ 是當時前 20 日 60 分 K 標準差。
    依年份列中位數（全部 K 棒），以及 k＝2、2.5、3 的門檻。
(2) 實際觸發的急殺事件（k＝2）：從 5 日最高點到事件那根收盤，花了多少交易分鐘、跌了多少 %；
    「從高點直接殺」（最高點在 8 根內）和「跌勢中的急殺」分開，依期間列中位數與四分位。
只讀 2017-05-15 以後的資料（和第 4 步相同的資料與調整）。
輸出：vregime_out/definitions.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vregime_definitions.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vregime_out
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vregime as VR  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402


def q(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if not len(x):
        return None
    return {"n": int(len(x)), "p25": float(np.percentile(x, 25)), "median": float(np.median(x)), "p75": float(np.percentile(x, 75))}


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    Craw = C.copy()
    Oa, Ha, La, Ca, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    b = VR.bars60(ts, Oa, Ha, La, Ca, Craw, V, sess, sidx)
    b["roll"] = VR.roll_bars(b, sorted({t.date() for t, s in zip(ts, sess) if s == 0}), "test")
    lc, sig, z4, csr = VR.core(b, "test", 19)
    years = b["ts"].astype("datetime64[Y]").astype(int) + 1970
    res = {"threshold_pct_by_year": {}}
    for y in range(2018, 2027):
        m = (years == y) & np.isfinite(sig)
        res["threshold_pct_by_year"][y] = {f"k{k:g}": float(np.median(1 - np.exp(-k * sig[m] * 2)) * 100) for k in (2.0, 2.5, 3.0)}
        res["threshold_pct_by_year"][y]["sigma60_pct"] = float(np.median(sig[m]) * 100)
    E = VR.events(z4, 2.0)
    T_hi = VR.bars_since_high(b["H"], 95)
    # 5 日最高價（含當根）
    win = np.lib.stride_tricks.sliding_window_view(b["H"], 95)
    hmax = np.full(len(b["H"]), np.nan)
    hmax[94:] = win.max(axis=1)
    drop_pct = (1 - b["C"][E] / hmax[E]) * 100
    # 從最高點那根到事件那根收盤的交易分鐘（最高點那根算一整根 60 分鐘，所以是上限）
    mins = (T_hi[E] + 1) * 60
    d = b["ts"].astype("datetime64[D]")
    for pn, (a, z) in {"IS": ("2018-01-01", "2023-12-31"), "OOS": ("2024-01-01", "2026-11-25"),
                       "recent_2025H2": ("2025-07-01", "2026-11-25")}.items():
        sel = (d[E] >= np.datetime64(a)) & (d[E] <= np.datetime64(z))
        fr = sel & (T_hi[E] <= VR.FRESH_BARS)
        ol = sel & (T_hi[E] > VR.FRESH_BARS)
        res[pn] = {"fresh": {"minutes_from_high": q(mins[fr]), "drop_from_5day_high_pct": q(drop_pct[fr]),
                             "last4bars_drop_pct": q((1 - np.exp(lc[E][fr] - lc[E - 4][fr])) * 100)},
                   "older": {"minutes_from_high": q(mins[ol]), "drop_from_5day_high_pct": q(drop_pct[ol]),
                             "last4bars_drop_pct": q((1 - np.exp(lc[E][ol] - lc[E - 4][ol])) * 100)}}
    (out / "definitions.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("門檻（%）與 σ60（%）中位數：")
    for y, v in res["threshold_pct_by_year"].items():
        print(y, {k: round(x, 2) for k, x in v.items()})
    for pn in ("IS", "OOS", "recent_2025H2"):
        for g in ("fresh", "older"):
            v = res[pn][g]
            print(pn, g, "分鐘", v["minutes_from_high"], "| 距5日高點跌%", v["drop_from_5day_high_pct"], "| 最近4根跌%", v["last4bars_drop_pct"])


if __name__ == "__main__":
    main()
