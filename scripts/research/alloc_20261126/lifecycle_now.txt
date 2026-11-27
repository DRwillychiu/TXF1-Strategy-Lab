"""規格 v0.1 第 4 節的生命週期規則，套到今天（只描述現況，不回測）＋資金與口數換算。
Usage: python -X utf8 scripts/research/alloc_20261126/lifecycle_now.py   （要先跑過 alloc.py）
"""
import json, runpy, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
g = runpy.run_path(str(HERE / "alloc_rows.py"))
ROWS, NAMES, mi = g["ROWS"], g["NAMES"], g["mi"]
print("== 最近 12 個月的 u（每月第一個交易日檢查；筆數≥20 且平均≤0 連續 2 個月 → 降為模擬）")
for n in NAMES:
    line = []
    for chk in ("2026-10-01 00:00", "2026-11-01 00:00", "2026-11-26 00:00"):
        hi = mi(chk); lo = hi - 365 * 1440
        us = [r["u"] for r in ROWS if r["st"] == n and lo <= r["xy_ts"] < hi]
        line.append(f"{chk[:10]}: {len(us)} 筆 平均 {np.mean(us):+.3f}" if us else f"{chk[:10]}: 0 筆")
    print(f"  {n:5s}", " | ".join(line))
A = json.loads((HERE / "out/alloc.json").read_text(encoding="utf-8"))
dd2 = A["configs"]["A"]["dd"]; ann2 = A["configs"]["A"]["annual"]
per1 = dd2 / 2
print("\n== 資金與口數（七支每支 n 口；歷史回撤每『各 1 口』=", round(per1), "；安全係數 2；上限 20%）")
for cap in (300_000, 1_000_000, 3_000_000):
    n = int((cap * 0.20 / 2) // per1)
    print(f"  資金 {cap:>9,}: 規則允許每支 {n} 口；若每支 2 口→歷史回撤 {dd2:,.0f} = {dd2/cap:.1%}，乘 2 後 {2*dd2/cap:.1%}")
for n in (1, 2, 6):
    print(f"  每支 {n} 口：歷史回撤 {per1*n:,.0f}，規劃回撤（×2）{2*per1*n:,.0f}，需要資金 {2*per1*n/0.20:,.0f}；樣本外年化（2022–2026）{ann2/2*n:,.0f}")
B = A["configs"]["B"]
print("\nB 樣本外：2026 佔淨利", round(B["yearly"]["2026"] / B["net"], 3), "；樣本外回撤 ÷ 樣本內目標 300,000 =", round(B["dd"] / 300000, 2), "；年化÷資金", round(B["annual"] / 3_000_000, 3), "；回撤÷資金", round(B["dd"] / 3_000_000, 3))
