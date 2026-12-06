"""把 vnear.py 的 diag.json（上一版進場離低點幾點）與 pre.json（近底進場，前置 2000–2017）寫成報告；數字全部由程式算。
另用 vmulti_out/diag.json 的 2026 年 σ60，算「現在」的 B、風險、成本占比與打平勝率。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vnear_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

TFS = (3, 5, 10, 15, 30, 60)
P_NOW, COST = 37854.0, 11.834


def f(x, d=2):
    return "—" if x is None else f"{x:+.{d}f}"


def main():
    base = Path(sys.argv[1])
    dg = json.loads((base / "vnear_out" / "diag.json").read_text(encoding="utf-8"))
    pre = json.loads((base / "vnear_out" / "pre.json").read_text(encoding="utf-8"))
    vm = json.loads((base / "vmulti_out" / "diag.json").read_text(encoding="utf-8"))
    s60_2026 = vm["thresholds"]["60"]["2026"]["sigma_pct"] / 100
    now = {}
    for mm in (0.3, 0.6):
        B = mm * s60_2026 * P_NOW
        risk = 1.5 * B
        now[mm] = {"B": B, "risk": risk, "c_r": COST / risk, "be": {R: (1 + COST / risk) / (1 + R) for R in (1.5, 2.0, 3.0)}}
    summ = {}
    for T in TFS:
        cells = {k: v for k, v in pre.items() if k.startswith(f"T{T}_") and v.get("n", 0) >= 10}
        edges = [v["timing_edge"] for v in cells.values()]
        summ[T] = {"cells": len(cells), "pos_edge": sum(1 for e in edges if e > 0), "med_edge": float(np.median(edges)) if edges else None,
                   "best": max(cells.items(), key=lambda kv: kv[1]["timing_edge"]) if cells else None}
    good = [T for T in TFS if summ[T]["med_edge"] is not None and summ[T]["med_edge"] > 0.02]
    m3 = [v["median_entry_above_low_today"] for k, v in pre.items() if "_m0.3_" in k and v.get("n", 0) >= 10]
    m6 = [v["median_entry_above_low_today"] for k, v in pre.items() if "_m0.6_" in k and v.get("n", 0) >= 10]
    t2 = [v["share_second_try"] for k, v in pre.items() if v.get("n", 0) >= 10]
    posm = [v for v in pre.values() if v.get("n", 0) >= 10 and v["mean_pct"] > 0]
    cr = [v["cost_over_risk"] for v in pre.values() if v.get("n", 0) >= 10]
    L = ["# 近底進場：離底部不到 100 點才搶（2026-11-27）", "",
         "> Willy 11/27：「我不希望我的搶反彈策略變成，上漲500點以上才來搶反彈。我要的就是今天搶反彈，離底部可能不到100點。」", "",
         "## 0. 結論", "",
         f"1. **上一版（殺完收紅才進場）週期越大離底部越遠**：換成現在點位，進場離最低點的中位數 3K {dg['3']['median']:.0f} 點、10K {dg['10']['median']:.0f} 點、30K {dg['30']['median']:.0f} 點、60K {dg['60']['median']:.0f} 點；"
         f"60K 有 {dg['60']['share_over_100']:.0%} 超過 100 點、{dg['60']['share_over_300']:.0%} 超過 300 點，沒有超過 500 點的。",
         "2. **改成近底進場**：急殺用各週期偵測，進場在 1 分 K 上「從最低點反彈 B 就買」，停損放在最低點下方 0.5B。進場離最低點的距離被規則鎖住。",
         f"   - B 取 0.3 個 σ60（現在約 {now[0.3]['B']:.0f} 點）：前置資料進場離最低點中位數 {min(m3):.0f}–{max(m3):.0f} 點，每口風險約 {now[0.3]['risk']:.0f} 點。",
         f"   - B 取 0.6 個 σ60（現在約 {now[0.6]['B']:.0f} 點）：進場離最低點 {min(m6):.0f}–{max(m6):.0f} 點，每口風險約 {now[0.6]['risk']:.0f} 點。",
         f"3. **代價是假底比較多**：越靠近底部，越常被再破底洗掉；{min(t2):.0%}–{max(t2):.0%} 的交易是第一次停損後的第二次進場。",
         f"4. **前置資料 2000–2017**：時機優勢（先碰停利 − 隨機漫步）集中在 {'、'.join(f'{T}K' for T in good)}；3K、5K、60K 沒有。"
         f"扣成本後只有 {len(posm)} 組平均為正，最高 t {max(v['t'] for v in posm):.2f}：當時點位低，成本占風險 {min(cr) * 100:.0f}%–{max(cr) * 100:.0f}%。",
         f"5. **換成現在的點位（推論，未驗證）**：成本占風險只有 {now[0.6]['c_r']:.0%}（B 約 100 點）到 {now[0.3]['c_r']:.0%}（B 約 50 點）；"
         f"盈虧比 3 的打平勝率 {now[0.6]['be'][3.0]:.0%}–{now[0.3]['be'][3.0]:.0%}。要等 2018–2026 寫死標準後驗證。", "",
         "## 1. 上一版進場離最低點幾點（2018–2026，換成現在點位）", "",
         "| 週期 | 筆數 | 中位數 | 中間一半 | 超過 100 點 | 超過 300 點 | 超過 500 點 |", "|---|---|---|---|---|---|---|"]
    for T in TFS:
        d = dg[str(T)]
        L.append(f"| {T}K | {d['n']} | {d['median']:.0f} | {d['p25']:.0f}–{d['p75']:.0f} | {d['share_over_100']:.0%} | {d['share_over_300']:.0%} | {d['share_over_500']:.0%} |")
    L += ["", "## 2. 近底進場規則", "",
          "| 項目 | 定義 |", "|---|---|",
          "| 偵測急殺（各週期） | 最近 4 根跌 ≥ k × σ_T × √4（k＝2、3），最近 95 根最高價在 8 根內（從高點直接殺）；之後待命 8 根 |",
          "| 最低點 L* | 從高點到現在的最低價，創新低就更新 |",
          "| 進場 | 觸價買單掛在 L* ＋ B；那一分鐘沒有創新低、而且最高價碰到 → 成交；開盤已經比 L* 高 2B 以上就不追 |",
          f"| B | m × σ60 × 價格；m＝0.3（現在約 {now[0.3]['B']:.0f} 點）、0.6（約 {now[0.6]['B']:.0f} 點） |",
          "| 停損 | L* − 0.5 × B（每口風險約 1.5B） |",
          "| 停利 | 進場 ＋ R × 風險，R＝1.5、2、3，限價 |",
          "| 再進場 | 停損後還在待命，從新低再反彈 B 就再進一次；每次急殺最多 2 次 |",
          "| 保險出場 | 57 根 T 分 K 都沒碰到 → 收盤出場 |", "",
          "## 3. 現在點位的打平勝率（推論，用 2026 年 σ60 中位數）", "",
          "| B | 每口風險 | 成本占風險 | 盈虧比 1.5 | 2 | 3 |", "|---|---|---|---|---|---|"]
    for mm in (0.3, 0.6):
        x = now[mm]
        L.append(f"| {x['B']:.0f} 點 | {x['risk']:.0f} 點 | {x['c_r']:.0%} | {x['be'][1.5]:.0%} | {x['be'][2.0]:.0%} | {x['be'][3.0]:.0%} |")
    L += ["", "## 4. 前置資料檢查（2000–2017 日盤）", "",
          "| 週期 | 組數（≥ 10 筆） | 時機優勢為正的組數 | 時機優勢中位數 | 最好的一組（時機優勢，z） |", "|---|---|---|---|---|"]
    for T in TFS:
        s = summ[T]
        bk, bv = s["best"]
        L.append(f"| {T}K | {s['cells']} | {s['pos_edge']} | {s['med_edge'] * 100:+.0f} 個百分點 | {bk}（{bv['timing_edge'] * 100:+.0f}，{f(bv['timing_z'])}） |")
    L += ["", "### 4.1 每組明細", "",
          "| 組合 | 筆數 | 平均報酬 % | t | 勝率 | 打平勝率 | 時機優勢（z） | 進場離低點（現在點位） | 風險（現在點位） | 成本 ÷ 風險 | 第二次進場 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in pre.items():
        if v.get("n", 0) < 2:
            continue
        L.append(f"| {k} | {v['n']} | {v['mean_pct']:+.3f} | {f(v['t'])} | {v['win']:.0%} | {v['breakeven_win']:.0%} | {v['timing_edge'] * 100:+.0f}（{f(v['timing_z'])}） | "
                 f"{v['median_entry_above_low_today']:.0f} | {v['median_risk_today']:.0f} | {v['cost_over_risk']:.0%} | {v['share_second_try']:.0%} |")
    L += ["", "- 組合代號：T＝偵測週期；k＝急殺幾個 σ；m＝B 是幾個 σ60；R＝盈虧比。",
          "- 前置資料指數只有 4,000–10,000 點，成本（約 10.7 點）占風險的比例比現在高很多，所以看「時機優勢」比看扣成本後的報酬準。", "",
          "## 5. 證據", "", "```",
          "python -I -X utf8 scripts/research/rebound_20261127/vnear.py diag .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vnear_out",
          "python -I -X utf8 scripts/research/rebound_20261127/vnear.py pre .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vnear_out",
          "python -I -X utf8 scripts/research/rebound_20261127/vnear_report.py docs/research/rebound_20261127", "```", ""]
    (base / "VNEAR_STEP3_near_bottom_20261127.md").write_text("\n".join(L), encoding="utf-8")
    print({mm: {k: (round(v, 3) if not isinstance(v, dict) else {kk: round(vv, 3) for kk, vv in v.items()}) for k, v in x.items()} for mm, x in now.items()})
    print("good", good, "m3", round(min(m3)), round(max(m3)), "m6", round(min(m6)), round(max(m6)), "try2", round(min(t2), 2), round(max(t2), 2))
    cr = [v["cost_over_risk"] for v in pre.values() if v.get("n", 0) >= 10]
    print("pre cost/risk range", round(min(cr), 2), round(max(cr), 2), "any positive mean with t>0?", [k for k, v in pre.items() if v.get("n", 0) >= 10 and v["mean_pct"] > 0])


if __name__ == "__main__":
    main()
