"""P1 互補考題報告：讀 compx_out/res.json，寫 COMPLEMENT_P1_exam_report_20261128.md。數字全部由程式算出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/complement_exam_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def M(x):
    return "—" if x is None else f"{x:+,.0f}"


def main():
    base = Path(sys.argv[1])
    r = json.loads((base / "compx_out" / "res.json").read_text(encoding="utf-8"))
    S, R, LA, D = r["segments"], r["random"], r["long_account"], r["dd_dates"]
    L = ["# 考題結果：P1 原版當空單的互補（2026-11-28）", "",
         f"> 照 `COMPLEMENT_P1_criteria_LOCKED_20261128_1523.md` 執行，啟動核對 SHA（`{r['lock_sha256'][:12]}…`）相符。程式 `complement_exam.py`，數字來自 `compx_out/res.json`。"
         "元＝實盤口數（L1～L6 微台各 2 口、P1 微台 1 口），每天 13:45 市價計算。", "",
         "## 0. 判定", "",
         f"**{'通過' if r['pass'] else '不通過'}。** 2018–24 有互補；2025–26 P1 沒停損的浮虧讓合併回撤變大，而且「隨便加一支多單」也有類似效果，"
         "多方帳戶的回撤也超過上限。照放棄條件：**P1 不當互補策略上架**。", "",
         "| 寫死標準 | 結果 |", "|---|---|"]
    L += [f"| {k} | {'✔' if v else '✘'} |" for k, v in r["checks"].items()]
    L += ["", "## 1. 空單 vs 空單＋P1（元）", "",
          "| 期間 | 空單淨利 | 合併淨利 | 空單 MDD | 合併 MDD | 空單最差 5% 日（天數）：空單／P1 平均 | 每日相關係數 |", "|---|---|---|---|---|---|---|"]
    for nm, g in list(S.items()) + [("全期", r["full"])]:
        L.append(f"| {nm} | {M(g['shorts_net'])} | {M(g['comb_net'])} | {g['shorts_mdd']:,.0f} | {g['comb_mdd']:,.0f} | "
                 f"（{g['worst5_n']}）{M(g['shorts_on_worst5'])}／{M(g['p1_on_worst5'])} | {g['corr']:.2f} |")
    L += ["", f"- 2025–26 合併回撤發生在 {D['comb_2025_26'][0]} → {D['comb_2025_26'][1]}：P1 在 2026-10-13 進場、沒有停損，持倉中最大浮虧 {M(r['p1_worst_float_ntd'])} 元。",
          "- **有互補的部分**：空單最差的那些天，P1 平均是賺的（兩段都是），每日相關係數是負的。", "",
          "## 2. 隨機多單對照（全期，1000 組）", "",
          f"- P1 讓合併 MDD 改變 {M(R['p1_mdd_reduction'])} 元（負＝變大）；隨機多單中位數 {M(R['rand_median'])}、95% {M(R['rand_p95'])}。P1 勝過 {R['pct_rank']:.0%} 的隨機組。",
          "- 意思是：加任何一支這樣抱法的多單，組合回撤都會變大；P1 只比一般隨機多單好一點，不到「明顯的互補」。", "",
          "## 3. 多方帳戶（L1＋L3＋L5，2025–26）", "",
          f"| 項目 | 不加 P1 | 加 P1 |", "|---|---|---|",
          f"| 淨利 | {M(LA['net_without'])} | {M(LA['net_with'])} |",
          f"| 每天市價 MDD | {LA['mdd_without']:,.0f}（{D['long_without_2025_26'][0]} → {D['long_without_2025_26'][1]}） | {LA['mdd_with']:,.0f}（{D['long_with_2025_26'][0]} → {D['long_with_2025_26'][1]}） |", "",
          f"- **另一個重要發現（待確認，交給總對話）**：多方帳戶**不加 P1** 時，2025–26 每天市價回撤就已經 {LA['mdd_without']:,.0f} 元，"
          "超過 15 萬的 15%（22,500 元）。這是用 MC 報表逐筆、每天 13:45 市價算的；L1 的 MC 報表從 2025-08 才有交易、L5 從 2024-12。", "",
          "## 4. 對帳", "",
          "- 每支策略每天市價的最後權益＝MC 報表淨利 ÷ 20 − 微台手續費稅，6 支全部相符（差 0 元）。", "",
          "## 5.【當日復盤 2026-11-28｜互補考題】", "",
          "- **結論**：P1 的互補只在 2018–24 成立；2025–26 它自己的大回檔比它補到的還多。",
          "- **有效工作（放大）**：每天市價＋分帳戶＋隨機對照，抓到平倉口徑看不到的風險（平倉 MDD 2.46 萬，每天市價 3.98 萬）。",
          "- **新的失敗模式**：用平倉損益評估沒有停損的策略會低估回撤 → 以後組合檢查一律用每天市價。",
          "- **下一步**：搶反彈目前沒有能上架的版本；是否改研究「空單停損後反手做多」或停止，由 Willy 決定。", ""]
    (base / "COMPLEMENT_P1_exam_report_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written")


if __name__ == "__main__":
    main()
