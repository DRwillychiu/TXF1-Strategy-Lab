"""敏感度（只報告，不影響判決）：「從高點直接急殺」的定義換一換，事件層級的差還在不在。

改兩個數字：
  多近算「從高點直接殺」：最高點距今 ≤ 4、6、8（寫死值）、12、16 根
  看多久的高點：過去 3、5（寫死值）、10 個交易日
事件：k＝2 急殺（最近 4 根 ≤ −2σ，間隔 ≥ 4 根）；結果：之後 8 根報酬 ÷（σ × √8）。
三段：前置 2000–2017（日盤，每天 5 根）、樣本內 2018–2023、樣本外 2024–2026（日盤＋夜盤，每天 19 根）。
輸出：vregime_out/sensitivity.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vregime_sensitivity.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vregime_out
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vregime as VR  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402

FRESH = (4, 6, 8, 12, 16)
DAYS = (3, 5, 10)


def table(b, mode, bpd, periods):
    lc, sig, z4, csr = VR.core(b, mode, bpd)
    E = VR.events(z4, 2.0)
    y = VR.fwd(lc, csr, mode, E, 8) / (sig[E] * math.sqrt(8))
    d = b["ts"].astype("datetime64[D]")
    out = {}
    for days in DAYS:
        win = days * bpd
        T = VR.bars_since_high(b["H"], win)
        if mode == "pre":                                  # 審查修正：未調整價格，高點窗口跨換月的事件不算
            span = np.zeros(len(T), bool)
            span[win - 1:] = (csr[win - 1:] - csr[:len(T) - (win - 1)]) > 0
            T[span] = np.nan
        for fb in FRESH:
            for pn, (a, z) in periods.items():
                sel = (d[E] >= np.datetime64(a)) & (d[E] <= np.datetime64(z)) & np.isfinite(y) & np.isfinite(T[E])
                fr = sel & (T[E] <= fb)
                ol = sel & (T[E] > fb)
                w = VR.welch(y[fr], y[ol])
                out[f"{pn}_d{days}_f{fb}"] = {"n_fresh": int(fr.sum()), "fresh": float(y[fr].mean()) if fr.any() else None,
                                              "older": float(y[ol].mean()) if ol.any() else None,
                                              "diff": w["diff"] if w else None, "t": w["t"] if w else None}
    return out


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2000, 1, 1), dt.date(2017, 12, 31), day_only=True)
    b = VR.bars60(ts, O, H, L, C, C, V, sess, sidx)
    b["roll"] = VR.roll_bars(b, sorted({t.date() for t in ts}), "pre")
    res = table(b, "pre", 5, {"pre": ("2000-01-01", "2017-12-31")})
    ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    Craw = C.copy()
    Oa, Ha, La, Ca, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    b = VR.bars60(ts, Oa, Ha, La, Ca, Craw, V, sess, sidx)
    b["roll"] = VR.roll_bars(b, sorted({t.date() for t, s in zip(ts, sess) if s == 0}), "test")
    res.update(table(b, "test", 19, {"IS": ("2018-01-01", "2023-12-31"), "OOS": ("2024-01-01", "2026-11-25")}))
    (out / "sensitivity.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("期間 | 高點視窗 | 幾根內 | 從高點直接殺 n | 差 | t")
    for key, v in res.items():
        print(key, v["n_fresh"], None if v["diff"] is None else round(v["diff"], 2), None if v["t"] is None else round(v["t"], 2))
    for pn in ("pre", "IS", "OOS"):
        diffs = [v["diff"] for k, v in res.items() if k.startswith(pn + "_") and v["diff"] is not None]
        print(pn, "15 種定義中差為正的有", sum(1 for x in diffs if x > 0), "/", len(diffs))


if __name__ == "__main__":
    main()
