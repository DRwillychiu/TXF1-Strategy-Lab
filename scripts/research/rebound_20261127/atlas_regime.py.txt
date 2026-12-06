"""下殺與反彈：分多頭、空頭、盤整（11/28 Willy：空頭下殺呢？盤整下殺呢？）。只描述。

行情定義（前一個交易日收盤時就知道，事先定死）：
  效率比 ER20＝|收盤 − 20 天前收盤| ÷ 20 天每日收盤變動絕對值的總和（0＝來回盤整，1＝單邊）
  盤整：ER20 < 0.25
  多頭：ER20 ≥ 0.25 且 收盤 > 60 日均線 且 60 日均線比 10 天前高
  空頭：ER20 ≥ 0.25 且 收盤 < 60 日均線 且 60 日均線比 10 天前低
  其他：趨勢不一致（轉折中）
事件：atlas_out/events_{fast,slow}_{T}.csv
輸出：atlas_out/regime.json；報告 REBOUND_REGIME_20261128.md
執行：
  python -I -X utf8 scripts/research/rebound_20261127/atlas_regime.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_screen as PS  # noqa: E402

TFS = [5, 10, 15, 20, 30, 45, 60]
REG = ["多頭", "空頭", "盤整", "其他"]


def regime_series(b):
    C = pd.Series(b["C"])
    er = (C - C.shift(20)).abs() / C.diff().abs().rolling(20).sum()
    sma60 = C.rolling(60).mean()
    up = (C > sma60) & (sma60 > sma60.shift(10))
    dn = (C < sma60) & (sma60 < sma60.shift(10))
    reg = np.where(er < 0.25, "盤整", np.where((er >= 0.25) & up, "多頭", np.where((er >= 0.25) & dn, "空頭", "其他")))
    reg = np.where(er.isna() | sma60.isna(), "無", reg)
    return pd.Series(reg, index=pd.to_datetime(b["date"]))


def summ(d):
    if len(d) < 10:
        return {"n": int(len(d))}
    rc = d[d["first"].isin(["rebound", "continue"])]
    return {"n": int(len(d)), "new_low": float(d.new_low.mean()), "ext_med": float(d.ext_D.median()), "retrace_med": float(d.retrace.median()),
            "ret50": float((d.retrace >= 0.5).mean()), "ret100": float((d.retrace >= 1.0).mean()),
            "p_first": float((rc["first"] == "rebound").mean()) if len(rc) else None,
            "D_med": float(d.D_pts.median()), "reb_med": float(d.rebound_pts.median()), "end_med": float(d.end_D.median())}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    m = PS.load(src)
    b = PS.daily(m)
    reg = regime_series(b)
    days = reg.index.values
    share = reg[(reg.index >= "2018-01-01") & (reg != "無")].value_counts(normalize=True).to_dict()
    res = {"day_share": {k: float(v) for k, v in share.items()}, "tfs": {}}
    for kind in ("fast", "slow"):
        for T in TFS:
            d = pd.read_csv(base / "atlas_out" / f"events_{kind}_{T}.csv")
            t = pd.to_datetime(d.time).values.astype("datetime64[m]")
            k = np.searchsorted(m["ts"], t)
            td = m["tdate"][np.minimum(k, len(m["ts"]) - 1)]
            j = np.searchsorted(days, td) - 1                          # 前一個交易日
            d["regime"] = np.where(j >= 0, reg.values[np.maximum(j, 0)], "無")
            g = {}
            for r in REG:
                s = d[d.regime == r]
                g[r] = summ(s) | {"2018-24": summ(s[s.year <= 2024]), "2025-26": summ(s[s.year >= 2025])}
            res["tfs"][f"{kind}_{T}"] = g
            print(kind, T, {r: (g[r]["n"], round(g[r].get("retrace_med", 0), 2), round(g[r].get("p_first") or 0, 2), round(g[r].get("new_low", 0), 2)) for r in REG}, flush=True)
    (base / "atlas_out" / "regime.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    p = lambda x: "—" if x is None else f"{x:.0%}"
    L = ["# 下殺與反彈：多頭、空頭、盤整分開看（2026-11-28）", "",
         "> 程式 `atlas_regime.py`，數字來自 `atlas_out/regime.json`。行情用「前一個交易日」的日 K 判斷：效率比 ER20 < 0.25＝盤整；"
         "否則收盤在 60 日線上且 60 日線上彎＝多頭、在下且下彎＝空頭；其他＝轉折中。只描述，不判定。", "",
         "2018–2026 交易日占比：" + "、".join(f"{k} {v:.0%}" for k, v in sorted(share.items(), key=lambda kv: -kv[1])), ""]
    for kind, title in (("fast", "急殺"), ("slow", "緩跌")):
        L += [f"## {title}", "", "| 週期 | 行情 | 次數 | 再破低 | 再殺多深 | 回補中位 | 回補 ≥ 50% | 完全收復 | 先彈 D/3 | 先彈（2018–24／2025–26） | 16 根後收在哪（D 倍） |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for T in TFS:
            for r in REG:
                s = res["tfs"][f"{kind}_{T}"][r]
                if s["n"] < 10:
                    L.append(f"| {T}K | {r} | {s['n']} | — | — | — | — | — | — | — | — |")
                    continue
                a, z = s["2018-24"], s["2025-26"]
                L.append(f"| {T}K | {r} | {s['n']} | {p(s['new_low'])} | {s['ext_med']:.2f} | {p(s['retrace_med'])} | {p(s['ret50'])} | {p(s['ret100'])} | {p(s['p_first'])} | "
                         f"{p(a.get('p_first'))}／{p(z.get('p_first'))} | {s['end_med']:+.2f} |")
        L.append("")
    (base / "REBOUND_REGIME_20261128.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
