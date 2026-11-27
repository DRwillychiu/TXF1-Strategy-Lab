"""L1 三種契約路徑的口數上限（L1 單獨用整個帳戶時的上限，不是最終分配）。
Usage: python -I scripts/research/l1_mc_check_20261122/l1_lot_cap.py
來源：Willy 11/22 L1 V1.1.0 單支 MC 報表（2 口大台，2025-08-18 ~ 2026-11-21），
      docs/ops/L1_mc_check_20261122/L1_mc_check_20261122.md
口徑：回撤點數含 MC 滑價（每口每邊 1,000 元 ＝ 5 點）；換契約時點數不變、每點金額改變（推論：微台實際滑價待實盤成交校正）。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
LOTS, PV_BIG = 2, 200
DD = {"平倉最大回撤": 433200, "含持倉最大虧損": 827600}
NET = 3983200
LIMIT = 0.20  # Willy 11/22：趨勢策略最多 20%
PATHS = [("微台", 10, 1_000_000), ("小台", 50, 5_000_000), ("大台", 200, 20_000_000)]
pts = {k: v / LOTS / PV_BIG for k, v in DD.items()}
print("每口回撤點數：", {k: round(v, 1) for k, v in pts.items()}, "；每口淨利點數", NET / LOTS / PV_BIG)
print("| 路徑 | 資金 | 每點 | 20% 預算 | 口數上限（平倉） | 口數上限（含持倉） | 含持倉口數下 15 個月淨利 |")
print("|---|---|---|---|---|---|---|")
for name, pv, cap in PATHS:
    budget = cap * LIMIT
    n = {k: int(budget // (p * pv)) for k, p in pts.items()}
    net = n["含持倉最大虧損"] * NET / LOTS / PV_BIG * pv
    print(f"| {name} | {cap:,} | {pv} | {budget:,.0f} | {n['平倉最大回撤']} | {n['含持倉最大虧損']} | {net:,.0f}（{net/cap:.0%}） |")
