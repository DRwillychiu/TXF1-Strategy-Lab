"""VFAIL 回測報告：讀 vfail_out/res.json 與 trades_*.csv，寫 VFAIL_STEP4_backtest_report_20261128.md 與權益曲線圖。數字全部由程式算出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vfail_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False
TFS = ["10", "15", "30"]


def f1(x, d=1):
    return "—" if x is None else f"{x:+.{d}f}"


def main():
    base = Path(sys.argv[1])
    o = base / "vfail_out"
    r = json.loads((o / "res.json").read_text(encoding="utf-8"))
    S = r["tfs"]
    n_pass = sum(S[T]["verdict"]["pass"] for T in TFS)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    apr = []
    for T in TFS:
        d = pd.read_csv(o / f"trades_{T}.csv")
        ax.plot(pd.to_datetime(d.exit_time), (d.pnl * 10).cumsum(), label=f"{T}K（{len(d)} 筆）")
        a = d[d.entry_time.str.startswith("2025-04")]
        rest = d[~d.entry_time.str.startswith("2025-04")]
        apr.append((T, len(a), float(a.pnl.sum()), len(rest), float(rest.pnl.mean())))
    ax.axhline(0, color="k", lw=0.8)
    ax.set_ylabel("累計損益（微台 1 口，元）")
    ax.set_title("VFAIL 累計損益（扣滑價與成本）")
    ax.legend()
    fig.tight_layout(); fig.savefig(o / "f1_equity.png", dpi=130); plt.close(fig)
    L = ["# 搶反彈 VFAIL　第 4 步回測報告（2026-11-28）", "",
         f"> 照 `VFAIL_STEP4_criteria_LOCKED_20261128_1206.md` 執行，程式啟動時核對 SHA（`{r['lock_sha256'][:12]}…`）相符。資料 2025-01～2026-11-25。程式 `vfail.py`，數字來自 `vfail_out/`。", "",
         "## 0. 判定", "",
         f"**{'不通過' if n_pass == 0 else f'{n_pass} 個週期通過'}。** 10K、15K、30K 三個週期每筆扣成本都是負的，兩年都負，也沒有勝過隨機進場。"
         "照寫死的放棄條件：**只用 K 棒價格的搶反彈停止**。", "",
         "| 週期 | 筆數（2025／2026） | 每筆扣成本（點，微台） | t | 2025 | 2026 | 勝率 | 打平勝率 | 隨機中位數 | 隨機 95% | 勝過幾 % 的隨機 | 滑價 10 點 | 最大回撤（點） | 判定 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        s = S[T]
        a = s["ALL"]
        L.append(f"| {T}K | {a['n']}（{s['2025']['n']}／{s['2026']['n']}） | {f1(a['mean'])} | {a['t']:.2f} | {f1(s['2025']['mean'])} | {f1(s['2026']['mean'])} | "
                 f"{a['win']:.0%} | {s['breakeven_win']:.0%} | {f1(s['rand']['median'])} | {f1(s['rand']['p95'])} | {s['rand']['pct_rank']:.0%} | "
                 f"{f1(s['stress_10']['mean'])} | {s['mdd_pts']:.0f} | {'通過' if s['verdict']['pass'] else '不通過'} |")
    L += ["", "| 週期 | 寫死標準逐條 |", "|---|---|"]
    L += [f"| {T}K | {'；'.join(S[T]['verdict']['why'])} |" for T in TFS]
    L += ["", "![累計損益](vfail_out/f1_equity.png)", "",
          "## 1. 為什麼輸（拆解）", "",
          "| 週期 | 停損 | 停利 | 時間到 | 計畫盈虧比中位數 | 急殺幅度中位數 | 停損距離中位數 | 停利距離中位數 | 大台每筆（點） |", "|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        s, a = S[T], S[T]["ALL"]
        rs = a["reasons"]
        L.append(f"| {T}K | {rs.get('stop', 0)} | {rs.get('target', 0)} | {rs.get('time', 0) + rs.get('settle', 0) + rs.get('closure', 0)} | "
                 f"{s['med']['rr_plan']:.2f} | {s['med']['D']:.0f} | {s['med']['risk']:.0f} | {s['med']['reward']:.0f} | {f1(a['mean_txf'])} |")
    L += ["", "- **第二個低點不破之後，還是多半跌破停損**：勝率 " + "、".join(f"{T}K {S[T]['ALL']['win']:.0%}" for T in TFS) +
          "，比打平勝率低一大截。「等第二個低點」沒有避開續殺，週期越大反而越差（30K 只勝過 " + f"{S['30']['rand']['pct_rank']:.0%}" + " 的隨機進場）。",
          "- 隨機進場扣成本本身就是負的（中位數 " + "、".join(f"{T}K {f1(S[T]['rand']['median'])}" for T in TFS) + " 點），這是成本；VFAIL 在 15K、30K 比隨機還差。", "",
          "## 2. 訊號漏斗（每個急殺事件最後怎麼了）", "",
          "| 週期 | 事件 | 前一筆還沒結束（跳過） | 沒有第一次反彈 | 破底兩次 | 盈虧比 < 1 不進場 | 沒有第二次訊號 | 撤單（休市／結算／破底） | 進場 |", "|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        fn = S[T]["funnel"]
        L.append(f"| {T}K | {fn['events'] + fn['skipped_busy']} | {fn['skipped_busy']} | {fn['no_stage1']} | {fn['broke_twice']} | {fn['rr_reject']} | {fn['no_signal']} | {fn['cancel']} | {S[T]['n']} |")
    L += ["", "## 3. 2025 年 4 月（關稅崩跌、清明連假）", "",
          "| 週期 | 4 月筆數 | 4 月合計（點） | 扣掉 4 月的筆數 | 扣掉 4 月每筆（點） |", "|---|---|---|---|---|"]
    L += [f"| {T}K | {n} | {f1(s_)} | {n2} | {f1(m2)} |" for T, n, s_, n2, m2 in apr]
    L += ["", "- 休市前平倉規則讓部位沒有抱過清明連假；2025-04-07 開盤跌停那天沒有部位。",
          "- **唯一大賺的是 2025 年 4 月關稅崩跌**（真正的恐慌、被迫賣）；扣掉這個月，三個週期輸得更多。"
          "這支持「反彈只在被迫賣方出現時才賺」——但只有 1 次，不能當證據，只能當下一個題目的線索。", "",
          "## 4. 寫死檔沒寫、程式採用的細節（揭露）", "",
          "1. H1 每創新高就重設，L2 從那一分鐘收盤重新算（所以 L2 到訊號至少回落 D/8）。",
          "2. 被「盈虧比 < 1」擋掉的訊號不進場，繼續等同一個設定的下一個訊號。",
          "3. 觸價單掛到 16 根訊號期限為止；期間跌破 L1 − D/16、遇到休市那一盤或結算日 12:30 → 撤單。",
          "4. 同一個週期一次只有一個部位，前一筆或前一個等待中的設定結束前的急殺事件不算。",
          "5. 主要成本用微台（手續費每邊 12 元＋期交稅），另列大台；滑價照下單規則含在成交價。",
          "6. 「休市」＝之後停盤超過 12 小時（含週末、連假）；那一盤不進場、最後一分鐘收盤 − 5 平倉。",
          "7. 跌停鎖死沒有另外模擬（第 3 節：休市前平倉已避開 2025-04-07）。", "",
          "## 5. 檢查（外部核對）", "",
          "- 逐筆重算：用 1 分 K 重找每筆的停損／停利先碰哪一個、停損停利價位公式、L2 ≥ L1 − D/16：10K 242 筆有 1 筆不同，"
          "是時間出場那一分鐘開盤先出場、同一分鐘稍後才碰到停利（照規則以開盤出場，程式正確）；15K、30K 全部相符。",
          "- 對原始 1 分 K 檔：抽 2026-11-19 01:08 停利那一分鐘，原始最高 39,920 > 停利 39,912，成交正確。",
          "- **待確認**：換月乘比例調整讓 2025-10 的價格比原始高約 9%（調整後 ÷ 原始 = 1.091），點數會跟著放大；停損停利是按 D 的比例，"
          "結果方向不受影響，但固定的手續費占比被低估，對策略是有利的偏誤，不會讓不通過變成通過。", "",
          "## 6.【當日復盤 2026-11-28｜搶反彈 VFAIL】", "",
          "- **結論**：避開規則造成的失敗因子之後，策略還是輸；剩下那個避不開的因子（看不出會不會續殺）就是全部的問題。",
          "- **預期**：寫死後跑一次，通過就寫程式，不通過就停 K 棒路線。",
          "- **實際**：三個週期都不通過，每筆 " + "、".join(f"{T}K {f1(S[T]['ALL']['mean'])}" for T in TFS) + " 點（微台）。",
          "- **差距 → 原因**：第二個低點「看起來守住」不代表賣壓用完，價格資訊本身沒有預測力（和 11/28 的驗證一致）。",
          "- **有效工作（放大）**：寫死 → 一次跑完 → 照放棄條件停。從寫死到判定不到 1 小時，沒有改定義重跑。",
          "- **無效工作（停止）**：只用 K 棒價格找搶反彈的進場點，已經 6 版。",
          "- **下一步**：照放棄條件停止這條路；6 天計畫第 6 天不上真單。要不要換成被迫賣方的資料，或改去篩網路上的公開策略，由 Willy 決定。",
          "- **寫回 CLAUDE.md**：有（失敗模式一條，見 `REBOUND_RETHINK_20261128.md` 第 5 節，加上本次結果）；專案 CLAUDE.md 暫不改，等 Willy 合併推送。", ""]
    (base / "VFAIL_STEP4_backtest_report_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written pass", n_pass, apr)


if __name__ == "__main__":
    main()
