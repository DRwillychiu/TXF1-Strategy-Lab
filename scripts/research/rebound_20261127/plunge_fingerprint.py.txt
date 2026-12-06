"""下殺後反彈行情的「數據指紋」：低點前、低點當下、反彈初期，各項數據怎麼變；守住的低點 vs 之後被跌破的低點差在哪。

資料與切段沿用 plunge_phenomenon.py（2018–2026、日盤＋夜盤、乘比例換月調整、zigzag 3% 與 5%）。
所有「倍數」都是和前 20 個同類時段（日盤／夜盤）同一分鐘的平均比。

每個低點計算：
  低點前：下殺幅度、花多久、最後 20% 時間跌掉幾成（加速）、前 4 小時～前 1 小時與最後 1 小時的成交量倍數、
          最後 1 小時的波動倍數（|1 分 K 報酬|）、前一晚夜盤跌幅（低點在日盤開盤時）
  低點當下：時段（日盤開盤 08:46–09:59／其他日盤／夜盤）、前後 15 分鐘成交量倍數、波動倍數
  反彈初期：低點後 1 小時、4 小時回補下殺幾成；這兩段的成交量倍數；「量價」：反彈 4 小時量 ÷ 下殺最後 4 小時量
  結果：之後的下一個低點有沒有更低（被跌破）；第一段反彈回補幾成

輸出：plunge_fingerprint/fingerprint.json、legs_features_3pct.csv、legs_features_5pct.csv、2 張圖
執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_fingerprint.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from bisect import bisect_right
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plunge_phenomenon as PH  # noqa: E402

THETAS = (0.03, 0.05)


def nanmean_ratio(a, b):
    s = np.nansum(b)
    return float(np.nansum(a) / s) if s > 0 else np.nan


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "plunge_fingerprint"
    out.mkdir(parents=True, exist_ok=True)
    ts, O, H, L, C, V, sess, sidx = PH.load(src)
    O, H, L, C, gaps = PH.roll_adjust(ts, O, H, L, C, sess)
    vb = PH.vol_baseline(ts, V, sess, sidx)
    absr = np.zeros(len(C))
    absr[1:] = np.abs(np.diff(np.log(C)))
    ab = PH.vol_baseline(ts, absr, sess, sidx)
    n = len(ts)
    first_rep = next(i for i, t in enumerate(ts) if t >= PH.REPORT_FROM)
    res = {"data": {"first": ts[0].isoformat(), "last": ts[-1].isoformat()}}
    # 保證金調整（非春節暫時調整）
    mrows = list(csv.DictReader((base / "data" / "processed" / "tx_margin_history.csv").open(encoding="utf-8-sig")))
    raises = []
    for r in mrows:
        if r["effective"].startswith("?") or not r["init_after"] or not r["init_before"] or r["temporary_until"]:
            continue
        if "回調" in r["title"] or "春節" in r["title"]:
            continue
        e = dt.date.fromisoformat(r["effective"])
        if e.year >= 2018:
            raises.append((e, int(r["init_after"]) > int(r["init_before"]), int(r["init_before"]), int(r["init_after"])))
    for th in THETAS:
        piv = PH.zigzag(H, L, th)
        feats = []
        for a in range(1, len(piv) - 2):
            (iH0, pH0, t0), (iL, pL, t1), (iH1, pH1, t2), (iL2, pL2, t3) = piv[a - 1], piv[a], piv[a + 1], piv[a + 2]
            if t1 != "L" or t0 != "H" or iL < first_rep or iL - 300 < 0 or iL + 300 >= n:
                continue
            d = pH0 - pL
            span = iL - iH0
            i80 = iH0 + int(0.8 * span)
            accel = (C[i80] - pL) / d if span > 5 else np.nan                     # 最後 20% 時間跌掉的比例
            hr = ts[iL].hour * 100 + ts[iL].minute
            if sess[iL] == 0 and hr <= 959:
                where = "day_open"
            elif sess[iL] == 0:
                where = "day_other"
            else:
                where = "night"
            # 前一晚夜盤跌幅（只對日盤低點）：前一個夜盤收盤 vs 前一個日盤收盤
            night_drop = np.nan
            if sess[iL] == 0:
                j = iL
                while j > 0 and sess[j] == 0:
                    j -= 1                                  # j＝前一晚夜盤最後一根
                k = j
                while k > 0 and sess[k] == 1:
                    k -= 1                                  # k＝前一個日盤最後一根
                if k > 0 and j > k:
                    night_drop = (C[j] / C[k] - 1) * 100
            f = {"low_time": ts[iL].isoformat(), "where": where, "down_pct": d / pH0 * 100, "down_hours": span / 60,
                 "accel_last20pct_time": accel,
                 "vol_pre_4h_to_1h": nanmean_ratio(V[iL - 240:iL - 60], vb[iL - 240:iL - 60]),
                 "vol_pre_last1h": nanmean_ratio(V[iL - 60:iL], vb[iL - 60:iL]),
                 "vol_at_low": nanmean_ratio(V[iL - 15:iL + 16], vb[iL - 15:iL + 16]),
                 "vol_post_1h": nanmean_ratio(V[iL + 1:iL + 61], vb[iL + 1:iL + 61]),
                 "vol_post_1h_to_4h": nanmean_ratio(V[iL + 61:iL + 241], vb[iL + 61:iL + 241]),
                 "vola_pre_last1h": nanmean_ratio(absr[iL - 60:iL], ab[iL - 60:iL]),
                 "vola_at_low": nanmean_ratio(absr[iL - 15:iL + 16], ab[iL - 15:iL + 16]),
                 "vola_post_1h_to_4h": nanmean_ratio(absr[iL + 61:iL + 241], ab[iL + 61:iL + 241]),
                 "rebound_frac_1h": (C[iL + 60] - pL) / d, "rebound_frac_4h": (C[iL + 240] - pL) / d,
                 "vol_rebound4h_over_decline4h": float(np.nansum(V[iL + 1:iL + 241]) / max(np.nansum(V[iL - 240:iL]), 1)),
                 "night_drop_pct_before_day_low": night_drop,
                 "retrace": (pH1 - pL) / d, "next_low_lower": bool(pL2 < pL)}
            feats.append(f)
        # 守住 vs 被跌破
        held = [f for f in feats if not f["next_low_lower"]]
        broke = [f for f in feats if f["next_low_lower"]]
        keys = ["down_pct", "down_hours", "accel_last20pct_time", "vol_pre_4h_to_1h", "vol_pre_last1h", "vol_at_low",
                "vol_post_1h", "vol_post_1h_to_4h", "vola_pre_last1h", "vola_at_low", "vola_post_1h_to_4h",
                "rebound_frac_1h", "rebound_frac_4h", "vol_rebound4h_over_decline4h", "retrace"]
        comp = {}
        for k in keys:
            a_ = np.array([f[k] for f in held], float)
            b_ = np.array([f[k] for f in broke], float)
            a_, b_ = a_[np.isfinite(a_)], b_[np.isfinite(b_)]
            # 機率優勢：隨機抽一個「守住」與一個「被跌破」，前者數值較大的機率（0.5 ＝ 分不出來）
            if len(a_) and len(b_):
                gt = (a_[:, None] > b_[None, :]).mean() + 0.5 * (a_[:, None] == b_[None, :]).mean()
            else:
                gt = np.nan
            comp[k] = {"all_median": float(np.nanmedian([f[k] for f in feats])),
                       "held_median": float(np.median(a_)) if len(a_) else None,
                       "broke_median": float(np.median(b_)) if len(b_) else None,
                       "p_held_greater": float(gt)}
        where = {}
        for w_ in ("day_open", "day_other", "night"):
            g = [f for f in feats if f["where"] == w_]
            where[w_] = {"n": len(g), "share": len(g) / len(feats),
                         "p_next_low_lower": float(np.mean([f["next_low_lower"] for f in g])) if g else None,
                         "retrace_median": float(np.median([f["retrace"] for f in g])) if g else None}
        nd = [f["night_drop_pct_before_day_low"] for f in feats if f["where"] == "day_open" and np.isfinite(f["night_drop_pct_before_day_low"])]
        res[str(th)] = {"n": len(feats), "n_held": len(held), "n_broke": len(broke), "compare": comp, "where": where,
                        "day_open_lows_prev_night_drop_median_pct": float(np.median(nd)) if nd else None,
                        "day_open_lows_prev_night_down_share": float(np.mean(np.array(nd) < 0)) if nd else None}
        with (out / f"legs_features_{int(th*100)}pct.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(feats[0].keys()))
            wr.writeheader()
            wr.writerows(feats)
        if th == 0.05:
            lows5 = [dt.datetime.fromisoformat(f["low_time"]).date() for f in feats]
    # 保證金調高 vs 5% 低點
    lows5 = sorted(lows5)
    rel = []
    for e, up, b, a_ in raises:
        i = bisect_right(lows5, e)
        prev_low = lows5[i - 1] if i > 0 else None
        next_low = lows5[i] if i < len(lows5) else None
        rel.append({"effective": e.isoformat(), "raise": up, "before": b, "after": a_,
                    "days_after_prev_5pct_low": (e - prev_low).days if prev_low else None,
                    "days_before_next_5pct_low": (next_low - e).days if next_low else None})
    ups = [x for x in rel if x["raise"]]
    res["margin_raises_vs_5pct_lows"] = {
        "n_raises": len(ups), "n_cuts": len(rel) - len(ups),
        "raises_within_10d_after_low": sum(1 for x in ups if x["days_after_prev_5pct_low"] is not None and x["days_after_prev_5pct_low"] <= 10),
        "cuts_within_10d_after_low": sum(1 for x in rel if not x["raise"] and x["days_after_prev_5pct_low"] is not None and x["days_after_prev_5pct_low"] <= 10),
        "detail": rel}
    (out / "fingerprint.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for th in THETAS:
        r = res[str(th)]
        print("==", th, "n", r["n"], "held", r["n_held"], "broke", r["n_broke"], "where", {k: (v["n"], round(v["p_next_low_lower"] or 0, 2)) for k, v in r["where"].items()},
              "night_drop", r["day_open_lows_prev_night_drop_median_pct"], r["day_open_lows_prev_night_down_share"])
        for k, v in r["compare"].items():
            print(f"  {k:32s} all {v['all_median']:.3f} held {v['held_median']:.3f} broke {v['broke_median']:.3f} P(held>broke) {v['p_held_greater']:.2f}")
    m = res["margin_raises_vs_5pct_lows"]
    print("margin", {k: m[k] for k in ("n_raises", "n_cuts", "raises_within_10d_after_low", "cuts_within_10d_after_low")})


if __name__ == "__main__":
    main()
