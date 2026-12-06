"""指紋補充：(1) 一般日子落在「5% 低點後 10 天內」的比例（保證金調高的基準）；
(2) 低點前、後各 4 小時，用同時段同分鐘平均標準化後的成交量倍數（3%、5% 下殺）。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_fingerprint_extra.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plunge_phenomenon as PH  # noqa: E402


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "plunge_fingerprint"
    lows5 = sorted(dt.datetime.fromisoformat(r["low_time"]).date()
                   for r in csv.DictReader((out / "legs_features_5pct.csv").open(encoding="utf-8-sig")))
    days = [dt.date(2018, 1, 1) + dt.timedelta(days=i) for i in range((dt.date(2026, 11, 25) - dt.date(2018, 1, 1)).days + 1)]
    wk = [d for d in days if d.weekday() < 5]
    within = sum(1 for d in wk if any(0 <= (d - l).days <= 10 for l in lows5))
    res = {"weekday_share_within_10d_after_5pct_low": within / len(wk)}
    ts, O, H, L, C, V, sess, sidx = PH.load(src)
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    vb = PH.vol_baseline(ts, V, sess, sidx)
    first = next(i for i, t in enumerate(ts) if t >= PH.REPORT_FROM)
    n = len(ts)
    for th in (0.03, 0.05):
        piv = PH.zigzag(H, L, th)
        pre, post = [], []
        for a in range(1, len(piv) - 2):
            (iH0, _, t0), (iL, _, t1) = piv[a - 1], piv[a]
            if t1 != "L" or t0 != "H" or iL < first or iL - 240 < 0 or iL + 241 > n:
                continue
            pre.append(np.nansum(V[iL - 240:iL]) / np.nansum(vb[iL - 240:iL]))
            post.append(np.nansum(V[iL + 1:iL + 241]) / np.nansum(vb[iL + 1:iL + 241]))
        res[str(th)] = {"n": len(pre), "vol_pre4h_median": float(np.median(pre)), "vol_post4h_median": float(np.median(post)),
                        "share_post_gt_pre": float(np.mean(np.array(post) > np.array(pre)))}
    (out / "fingerprint_extra.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
