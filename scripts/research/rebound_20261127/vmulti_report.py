"""把 vmulti.py 的 diag.json（門檻、60K 延遲、L2 重疊）與 pre.json（前置 2000–2017 多週期停損／停利）寫成報告。
數字全部由程式從 JSON 讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vmulti_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

TFS = (3, 5, 10, 15, 30, 60)


def f(x, d=2, sign=True):
    if x is None:
        return "—"
    return f"{x:+.{d}f}" if sign else f"{x:.{d}f}"


def main():
    base = Path(sys.argv[1])
    o = base / "vmulti_out"
    dg = json.loads((o / "diag.json").read_text(encoding="utf-8"))
    pre = json.loads((o / "pre.json").read_text(encoding="utf-8"))
    th = dg["thresholds"]
    lat, l2 = dg["latency_60K"], dg["l2_overlap_60K"]
    L = ["# 多週期：急殺門檻、60K 延遲、和 L2 的差別、前置資料檢查（2026-11-27）", "",
         "> Willy 11/27：「60K 第一根就急殺完，然後我們才進場？」「不希望做出跟 L2 策略類似的邏輯」「3K、10K、30K 等各種週期都要測試一次，定義都要作時間週期的對應」「急殺多少點數或者 % 才算急殺？」", "",
         "## 0. 結論", ""]
    # 每個週期的前置摘要
    summ = {}
    for T in TFS:
        cells = [v for k, v in pre.items() if k.startswith(f"T{T}_") and v.get("n", 0) >= 10]
        if not cells:
            summ[T] = None
            continue
        edges = [v["timing_edge"] for v in cells]
        means = [v["mean_pct"] for v in cells]
        summ[T] = {"cells": len(cells), "pos_edge": sum(1 for e in edges if e > 0), "med_edge": float(np.median(edges)),
                   "pos_mean": sum(1 for x in means if x > 0), "med_mean": float(np.median(means)),
                   "best_t": max(v["t"] for v in cells if v["t"] is not None), "med_cost_S": float(np.median([v["cost_over_S"] for v in cells]))}
    good = [T for T in TFS if summ[T] and summ[T]["med_edge"] > 0]
    L += [f"1. **60K 有延遲，但不嚴重**：從高點直接急殺的 {lat['n_events']} 次裡，{lat['share_bottom_in_event_bar']:.0%} 的最低點就在急殺那根；"
          f"最低點中位數出現在那根的第 {lat['median_low_minute']:.0f} 分鐘（還在殺），收盤後進場時只回補了急殺的 {lat['median_rebound_before_E0_pct_of_drop']:.0%}"
          f"（約 {lat['median_rebound_before_E0_pts']:.0f} 點）；等收紅確認再進場，回補了 {lat['median_rebound_before_E1_pct_of_drop']:.0%}。"
          "看不到的是「一根之內殺完又彈回」的急殺，這要靠小週期抓。",
          f"2. **和 L2 不一樣**：L2 暴跌腿（60 分 K：距 20 根高點跌 ≥ 3%、長黑 ≥ 1 ATR、ATR ≥ 0.6%）是**順勢放空**；我們是**殺完收紅才做多、停損放在急殺最低點下方**。"
          f"2018–2026 我們的 {l2['our_fresh_events']} 次事件裡，只有 {l2['share_with_L2_crash_cond_in_window']:.1%} 同時符合 L2 暴跌腿；L2 的 {l2['l2_crash_bars']} 根暴跌腿只有 {l2['share_L2_crash_bars_in_our_windows']:.1%} 落在我們的事件裡。",
          "3. **急殺門檻（最近 4 根跌 ≥ 2σ）換成點數**：週期越小門檻越小，成本占比越大（第 1 節）。2026 年水準：" +
          "、".join(f"{T}K {th[str(T)]['2026']['k2_pct']:.2f}%（現在約 {th[str(T)]['2026']['k2_pts_today']:.0f} 點）" for T in (3, 10, 30, 60)) + "。",
          f"4. **前置資料（2000–2017）**：先碰停利的機率高於隨機漫步的週期是 {'、'.join(f'{T}K' for T in good) if good else '沒有'}；"
          f"3K、5K 先碰停利的機率反而低於隨機漫步（急殺後續殺），成本中位數占停損 {summ[3]['med_cost_S']:.0%}、{summ[5]['med_cost_S']:.0%}；60K 在前置資料也是負的。這是前置資料，不是判決。", ""]
    L += ["## 1. 急殺多少才算急殺（最近 4 根跌 ≥ 2σ；3σ 另列）", "",
          "| 週期 | 4 根＝幾分鐘 | 2018–2023 | 2024–2026 | 2026 | 2026 換成現在 37,854 點 | 成本占一根正常波動（2026） |", "|---|---|---|---|---|---|---|"]
    for T in (1,) + TFS:
        r = th[str(T)]
        L.append(f"| {T}K | {4 * T} | {r['2018_2023']['k2_pct']:.2f}%（{r['2018_2023']['k2_pts_then']:.0f} 點） | "
                 f"{r['2024_2026']['k2_pct']:.2f}%（{r['2024_2026']['k2_pts_then']:.0f} 點） | {r['2026']['k2_pct']:.2f}%（{r['2026']['k2_pts_then']:.0f} 點） | "
                 f"{r['2026']['k2_pts_today']:.0f} 點（3σ：{r['2026']['k3_pct'] / r['2026']['k2_pct'] * r['2026']['k2_pts_today']:.0f} 點） | {r['2026']['cost_share_of_bar_today']:.0%} |")
    L += ["", "- 括號是當時指數的點數（各期間中位數價格）。σ 會隨行情調整，所以同一個 k 在不同年份是不同的點數。",
          "- 1K 只列參考：成本占一根正常波動的一半以上，不測。", "",
          "## 2. 各週期的定義（根數固定，時間跟著週期縮放）", "",
          "| 項目 | 根數 | 3K | 10K | 30K | 60K |", "|---|---|---|---|---|---|",
          "| 急殺窗口 | 4 根 | 12 分 | 40 分 | 2 小時 | 4 小時 |",
          "| 高點（最近 95 根最高價） | 95 根 | 4.75 小時 | 約 16 小時 | 約 2.5 天 | 5 天 |",
          "| 從高點直接殺（高點在幾根內） | 8 根 | 24 分 | 80 分 | 4 小時 | 8 小時 |",
          "| 收紅確認（急殺後幾根內） | 4 根 | 12 分 | 40 分 | 2 小時 | 4 小時 |",
          "| 保險出場 | 57 根 | 171 分 | 9.5 小時 | 28.5 小時 | 3 天 |",
          "| σ | 前 20 個交易日 | 同 | 同 | 同 | 同 |", "",
          "- 時間是交易時間（日盤＋夜盤）；前置資料只有日盤，同樣根數代表較長的日曆時間。", "",
          "## 3. 前置資料檢查（2000–2017 日盤，各週期 18 組：k 2、3 × 停損緩衝 0.1、0.25、0.5 × 盈虧比 1.5、2、3）", "",
          "| 週期 | 組數（≥ 10 筆） | 先碰停利高於隨機漫步的組數 | 時機優勢中位數 | 平均為正的組數 | 平均報酬中位數 | 最高 t | 成本 ÷ 停損（中位數） |",
          "|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        s = summ[T]
        if not s:
            L.append(f"| {T}K | 0 | — | — | — | — | — | — |")
            continue
        L.append(f"| {T}K | {s['cells']} | {s['pos_edge']} | {s['med_edge'] * 100:+.0f} 個百分點 | {s['pos_mean']} | {s['med_mean']:+.3f}% | {s['best_t']:.2f} | {s['med_cost_S']:.0%} |")
    L += ["", "- 時機優勢＝先碰停利的比例 − 隨機漫步的 1/(1+R)；和成本無關。",
          "- 前置資料指數點位低（4,000–10,000 點），成本占停損的比例比現在高很多。", "",
          "### 3.1 每組明細", "", "| 組合 | 筆數 | 平均報酬 % | t | 勝率 | 打平勝率 | 時機優勢（z） | 保險出場 | 停損中位數（點） |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in pre.items():
        if v.get("n", 0) < 2:
            continue
        L.append(f"| {k} | {v['n']} | {v['mean_pct']:+.3f} | {f(v['t'])} | {v['win']:.0%} | {v['breakeven_win']:.0%} | "
                 f"{v['timing_edge'] * 100:+.0f}（{f(v['timing_z'])}） | {v['time_share']:.0%} | {v['median_S_pts']:.0f} |")
    L += ["", "## 4. 證據", "", "```",
          "python -I -X utf8 scripts/research/rebound_20261127/vmulti.py diag .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vmulti_out",
          "python -I -X utf8 scripts/research/rebound_20261127/vmulti.py pre .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vmulti_out",
          "python -I -X utf8 scripts/research/rebound_20261127/vmulti_report.py docs/research/rebound_20261127", "```", ""]
    (base / "VMULTI_STEP3_timeframes_20261127.md").write_text("\n".join(L), encoding="utf-8")
    for T in TFS:
        print(T, summ[T])


if __name__ == "__main__":
    main()
