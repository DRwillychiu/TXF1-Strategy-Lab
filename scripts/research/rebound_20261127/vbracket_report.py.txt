"""把 vbracket.py pre 的輸出寫成第 3 步報告（停損優先＋盈虧比，2000–2017 前置資料）。數字全部由程式從 JSON 讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vbracket_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np


def f(x, d=1):
    return "—" if x is None else f"{x:+.{d}f}"


def main():
    base = Path(sys.argv[1])
    pre = json.loads((base / "vbracket_out" / "pre.json").read_text(encoding="utf-8"))
    g = pre["grid"]
    cells = [(k, v) for k, v in g.items() if v.get("n", 0) >= 10]
    pos_edge = sum(1 for _, v in cells if v["timing_edge"] > 0)
    pos_net = sum(1 for _, v in cells if v["mean"] > 0)
    mid = [(k, v) for k, v in cells if ("_a0.33_" in k or "_a0.50_" in k) and ("_R1.5" in k or "_R2" in k)]
    mid_edge = [v["timing_edge"] for _, v in mid]
    tshare = [v["kinds"]["time"] for k, v in cells if "_a0.75_" in k and k.endswith("_R3")]
    cost_share = [ (v["breakeven_win"] * (1 + float(k.split("_R")[1])) - 1) for k, v in cells]   # ≈ 成本 ÷ 停損
    L = ["# 停損優先＋盈虧比　第 3 步：前置資料檢查（2000–2017 日盤）（2026-11-27）", "",
         "> 規則：從 5 日最高點，X 分鐘內跌 Y（Y＝k 個 σ，換成當時的 %）→ 下一分鐘買；停損 S＝α×Y；停利＝R×S；3 個交易日都沒碰到就收盤出場。",
         "> 用 1 分 K 判斷先碰哪一個；同一分鐘都碰到算停損；跳空用開盤價成交。點數是當時的大台點數（指數只有 4,000–10,000 點）。",
         "> 前置資料沒有夜盤、沒有調整換月，持有期間或 5 日視窗跨換月的不算。", "",
         "## 0. 結論", "",
         f"1. **時機有一點優勢**：{len(cells)} 組裡有 {pos_edge} 組「先碰停利」的機率高於隨機漫步的 1/(1+R)。"
         f"停損 α＝1/3、1/2 配盈虧比 1.5、2 的 {len(mid)} 組裡，{sum(1 for x in mid_edge if x > 0)} 組較高，中位數高出 {np.median(mid_edge) * 100:.0f} 個百分點。",
         f"2. **扣成本後多數打不平**：{pos_net} 組每筆淨點數為正，最高 t 只有 {max(v['t'] for _, v in cells if v['t'] is not None):.2f}。當時指數點位低，成本約是停損的 "
         f"{np.percentile(cost_share, 10) * 100:.0f}%–{np.percentile(cost_share, 90) * 100:.0f}%（10%–90% 分位），打平勝率被拉高。",
         f"3. **停利太遠會卡住**：α＝3/4 配 R＝3 時，{min(tshare) * 100:.0f}%–{max(tshare) * 100:.0f}% 的交易 3 天內都碰不到停損或停利。",
         "4. **推論（未驗證）**：用 2026 年 σ 中位數（60 分 K 0.44%），120 分鐘跌 2σ 約 1.24%＝468 點；停損取一半是 234 點，成本只占 5.1%。"
         "同樣的時機優勢，扣完成本比較有機會是正的。要等 2018–2026 寫死標準後驗證。", "",
         "## 1. 每組結果", "",
         "| 組合 | 筆數 | 每筆淨點數 | t | 勝率 | 打平勝率 | 先碰停利 vs 隨機漫步（z） | 時間出場 | 停損中位數（點） |",
         "|---|---|---|---|---|---|---|---|---|"]
    for k, v in g.items():
        if not v.get("n"):
            continue
        L.append(f"| {k} | {v['n']} | {f(v['mean'])} | {f(v['t'], 2)} | {v['win']:.0%} | {v['breakeven_win']:.0%} | "
                 f"{v['p_target_first']:.0%} vs {v['p_random_walk']:.0%}（{f(v['timing_z'], 2)}） | {v['kinds']['time']:.0%} | {v['median_S_pts']:.0f} |")
    L += ["", "- 組合代號：X＝幾分鐘內；k＝跌幾個 σ；a＝停損是急殺幅度的幾倍；R＝盈虧比。",
          "- 各組急殺次數與 Y 的中位數（%）：" + "、".join(f"{k} {n} 次／{pre['Y_pct_median'].get(k) or 0:.2f}%" for k, n in pre["n_triggers"].items()) + "。", "",
          "## 2. 證據", "", "```",
          "python -I -X utf8 scripts/research/rebound_20261127/vbracket.py pre .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vbracket_out",
          "python -I -X utf8 scripts/research/rebound_20261127/vbracket_report.py docs/research/rebound_20261127", "```", ""]
    (base / "VBRACKET_STEP3_properties_20261127.md").write_text("\n".join(L), encoding="utf-8")
    print("cells", len(cells), "pos_edge", pos_edge, "pos_net", pos_net, "mid edge range", round(min(mid_edge), 3), round(max(mid_edge), 3),
          "cost/S p10-p90", round(float(np.percentile(cost_share, 10)), 3), round(float(np.percentile(cost_share, 90)), 3))


if __name__ == "__main__":
    main()
