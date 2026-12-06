"""近期（2025-07～2026-11）的下殺反彈 vs 過去（2018-01～2025-06）。只讀已產生的逐段檔，不重算切段。

輸入：plunge_phenomenon/legs_3pct.csv、legs_5pct.csv（含再跌多少、固定時間反彈）
      plunge_fingerprint/legs_features_3pct.csv、legs_features_5pct.csv（含量、波動、反彈初期）
輸出：plunge_recent/recent.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_recent.py docs/research/rebound_20261127
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

CUT = "2025-07-01"


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def b(x):
    return str(x).strip() == "True"


def main():
    base = Path(sys.argv[1])
    out = base / "plunge_recent"
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    for th in ("3", "5"):
        legs = list(csv.DictReader((base / "plunge_phenomenon" / f"legs_{th}pct.csv").open(encoding="utf-8-sig")))
        feats = list(csv.DictReader((base / "plunge_fingerprint" / f"legs_features_{th}pct.csv").open(encoding="utf-8-sig")))
        fmap = {r["low_time"]: r for r in feats}
        rows = []
        for r in legs:
            g = fmap.get(r["low_time"], {})
            rows.append({**r, **{f"fp_{k}": v for k, v in g.items()}})
        out_th = {}
        for name, sel in (("past_2018_2025H1", [r for r in rows if r["low_time"] < CUT]),
                          ("recent_2025H2_2026", [r for r in rows if r["low_time"] >= CUT])):
            if not sel:
                continue
            yrs = (max(r["low_time"] for r in sel)[:10], min(r["low_time"] for r in sel)[:10])

            def med(k):
                v = np.array([f(r.get(k)) for r in sel], float)
                v = v[np.isfinite(v)]
                return float(np.median(v)) if len(v) else None

            def rate(k):
                v = [b(r.get(k)) for r in sel if r.get(k) not in (None, "")]
                return float(np.mean(v)) if v else None
            open_share = float(np.mean([r.get("fp_where") == "day_open" for r in sel]))
            out_th[name] = {"n": len(sel), "first_last": [yrs[1], yrs[0]],
                            "down_pct": med("down_pct"), "down_hours": med("down_hours"), "up_hours": med("up_hours"),
                            "extra_decline_pct": med("extra_decline_pct"), "hours_cross_to_low": med("hours_cross_to_low"),
                            "retrace": med("retrace"), "p_next_low_lower": rate("next_low_lower"),
                            "max_rebound_frac_1d": med("max_rebound_frac_1d"), "max_rebound_frac_5d": med("max_rebound_frac_5d"),
                            "p_break_low_5d": rate("break_low_5d"),
                            "open_low_share": open_share, "vol_at_low": med("fp_vol_at_low"), "vola_at_low": med("fp_vola_at_low"),
                            "vol_pre_last1h": med("fp_vol_pre_last1h"), "rebound_frac_1h": med("fp_rebound_frac_1h"),
                            "rebound_frac_4h": med("fp_rebound_frac_4h"), "speed_pct_per_h": med("speed_pct_per_h")}
        res[th] = out_th
        if th == "5":
            res["recent_5pct_legs"] = [{k: r[k] for k in ("high_time", "low_time", "next_high_time", "down_pct", "down_hours",
                                                          "up_pct", "retrace", "next_low_lower", "vol_ratio_at_low", "low_session")}
                                       for r in rows if r["low_time"] >= CUT]
    (out / "recent.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for th in ("3", "5"):
        for name, v in res[th].items():
            print(th, name, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in v.items()})
    for r in res["recent_5pct_legs"]:
        print(r["high_time"][:16], "->", r["low_time"][:16], "down %.1f%% %.0fh up %.1f%% retr %.2f vol %.2f next_lower %s %s" % (
            float(r["down_pct"]), float(r["down_hours"]), float(r["up_pct"]), float(r["retrace"]), float(r["vol_ratio_at_low"]), r["next_low_lower"], r["low_session"]))


if __name__ == "__main__":
    main()
