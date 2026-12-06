"""搶反彈總整理報告（11/28）：從 summary_out/summary.json、vnear_out/test.json、vregime_out/test.json 讀數字，寫 REBOUND_SUMMARY_20261128.md。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/rebound_summary_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

P_NOW = 37854.0
TFS = ("3", "5", "10", "15", "30", "60")


def pts(x):
    return "—" if x is None else f"{x * P_NOW / 100:+.0f}"


def main():
    base = Path(sys.argv[1])
    S = json.loads((base / "summary_out" / "summary.json").read_text(encoding="utf-8"))
    A3, A5, B = S["A"]["3"], S["A"]["5"], S["B"]
    vn = json.loads((base / "vnear_out" / "test.json").read_text(encoding="utf-8"))
    vr = json.loads((base / "vregime_out" / "test.json").read_text(encoding="utf-8"))
    hr = A3["by_hour"]
    hours = sorted(hr, key=lambda h: int(h))
    top = sorted(hours, key=lambda h: -hr[h]["all"]["lift"])[:4]
    yrs = A3["by_year"]
    wd = A3["by_weekday"]
    wname = ["一", "二", "三", "四", "五"]
    L = ["# 搶反彈總整理：看到什麼、有什麼規律、哪裡不通過（2026-11-28）", "",
         "> 範圍：11/27 一整天的搶反彈研究（`docs/research/rebound_20261127/`）。下殺低點是事後確認的（描述用）；策略數字都來自寫死標準後的回測。",
         "> 點數一律換成現在指數 37,854 點的水準，已扣成本。", "",
         "## 0. 一頁結論", "",
         "1. **現象是真的**：從一兩週高點直接急殺下來的，之後偏反彈；在跌勢裡面的急殺，之後偏續殺。前置 2000–2017、2018–2023、2024–2026 三段方向都一樣。",
         f"2. **近期盤面變了**：2026 年一段 3% 以上的下殺中位數只花 {yrs['2026']['down_hours_med']:.0f} 小時（2018 年 {yrs['2018']['down_hours_med']:.0f} 小時），"
         f"低點後 4 小時回補 {yrs['2026']['reb4h_med']:.0%}（2018 年 {yrs['2018']['reb4h_med']:.0%}）；但之後再破底的比例一直在四到五成（2026 年 {yrs['2026']['rebreak']:.0%}）。",
         f"3. **低點出現的時間有規律**：最集中在日盤開盤 08:46–09:59（出現機率是平常的 {hr['9']['all']['lift']:.1f} 倍）、夜盤收盤 05:00（{hr['5']['all']['lift']:.1f} 倍，只有 1 分鐘）、"
         f"11 點（{hr['11']['all']['lift']:.1f} 倍；近期 {hr['11']['recent']['lift']:.1f} 倍）；16–20 點最少。",
         "4. **能賺的週期是 10K 以上**：3K、5K 急殺後是續殺，成本又占每口風險三到六成，直接放棄。",
         "5. **不通過的主因（可以修的）**：",
         "   - 停損太近：10K–60K 被停損的交易裡，有一半到四分之三之後又漲到原本的停利價（被洗掉）。",
         "   - 夜盤進場：2024–2026 夜盤進場普遍虧（60K 每筆 " + pts(B["T60_OOS"]["night_mean_pct"]) + " 點、日盤 " + pts(B["T60_OOS"]["day_mean_pct"]) + " 點）——夜盤殺下來的低點，常在日盤開盤再被砍一次。",
         "   - 假期與跌停：2025-04-03 清明前夜盤進場，連假後跌停鎖死，停損單出不去，更正後一筆虧約 3,088 點。",
         "   - 第二次進場（2024–2026）：" + "、".join(f"{T}K {'更差' if (B[f'T{T}_OOS']['second_try_mean_pct'] or 0) < B[f'T{T}_OOS']['first_try_mean_pct'] else '較好'}" for T in TFS) + "；沒有一致的改善。",
         "   - 成交邏輯要照 MC：審查指出「那一分鐘沒創新低才成交」用到了未來資訊，下一版要改成 K 棒收盤下單的成交方式。",
         "6. **放寬停損不能解決**：停損放到 1–5 倍，樣本外大多更差（真的再破底時賠更多）。要解決的是「什麼時候進」，不是「停損放多遠」。", "",
         "## 1. 昨天做了哪些研究（全部照四步、先寫死標準）", "",
         "| # | 題目 | 做法 | 結果 |", "|---|---|---|---|",
         "| 1 | 收盤 ETF 再平衡（正 2、反 1） | 13:44 依再平衡量進場、21:00 出 | 不通過：資金流是真的（實際 ÷ 公式 0.82、0.91），但之後沒有反轉 |",
         "| 2 | 開盤代沖銷 | 09:00→09:30 | 樣本內有轉折、扣成本約打平，樣本外沒重現 |",
         "| 3 | 盤中急跌 S1、多日超跌 S2 | 1 分 K 與日 K | 都不通過 |",
         f"| 4 | 60K 從高點直接急殺、持有 8 根 | 時間出場 | 不通過：樣本內每筆 {vr['selected_IS']['mean']:+.0f} 點（t {vr['selected_IS']['t']:.2f}）、樣本外 {vr['selected_OOS']['mean']:+.0f} 點（t {vr['selected_OOS']['t']:.2f}）（原始點數） |",
         "| 5 | 近底進場 6 個週期（3K–60K） | 從最低點反彈 B 就買、停損在最低點下方、盈虧比 1.5–3 | 6 個都不通過（第 4 節） |",
         "| — | 盤面燈號 | 「最近急殺有沒有彈」／「最近下殺是不是比較快」 | 前者沒預測力；後者方向對、t 1.84，現在亮 |", "",
         "## 2. 時間維度：下殺低點出現在哪裡（3% 以上下殺，2018–2026 共 " + str(A3["n"]) + " 段）", "",
         "### 2.1 幾點（低點占比 ÷ 這個小時的交易時間占比；1＝平常）", "",
         "| 時段 | " + " | ".join(f"{int(h):02d}" for h in hours) + " |", "|---|" + "---|" * len(hours),
         "| 全部 | " + " | ".join(f"{hr[h]['all']['lift']:.1f}" for h in hours) + " |",
         "| 2025 下半年前 | " + " | ".join(f"{hr[h]['past']['lift']:.1f}" for h in hours) + " |",
         "| 2025 下半年起 | " + " | ".join(f"{hr[h]['recent']['lift']:.1f}" for h in hours) + " |", "",
         "- 09＝08:46–09:59；05＝夜盤最後一分鐘 05:00；15–23、00–04 是夜盤。",
         "- 最集中的四個：" + "、".join(f"{int(h):02d} 點（{hr[h]['all']['lift']:.1f} 倍）" for h in top) + "。", "",
         "![低點出現時間](summary_out/s_fig1_low_hour_lift.png)", "",
         "### 2.2 低點所在時段", "", "| 時段 | 段數 | 之後再破底 | 第一段反彈回補（中位數） | 4 小時回補 |", "|---|---|---|---|---|"]
    for w, lab in (("day_open", "日盤開盤 08:46–09:59"), ("day_other", "其他日盤"), ("night", "夜盤")):
        v = A3["by_where"][w]
        L.append(f"| {lab} | {v['n']} | {v['rebreak']:.0%} | {v['retrace_med']:.2f} 倍 | {v['reb4h_med']:.0%} |")
    L += ["", "### 2.3 星期幾", "", "| 星期 | 段數 | 之後再破底 |", "|---|---|---|"]
    for w in range(5):
        v = wd[str(w)]
        L.append(f"| 週{wname[w]} | {v['n']} | {v['rebreak']:.0%} |")
    L += ["", "### 2.4 各年度（3% 以上下殺）", "",
          "| 年 | 段數 | 下殺幅度 | 下殺花多久 | 4 小時回補 | 第一段反彈 | 再破底 | 低點在夜盤 | 低點在開盤 |", "|---|---|---|---|---|---|---|---|---|"]
    for y in sorted(yrs):
        v = yrs[y]
        L.append(f"| {y} | {v['n']} | {v['down_pct_med']:.1f}% | {v['down_hours_med']:.0f} 小時 | {v['reb4h_med']:.0%} | {v['retrace_med']:.2f} 倍 | {v['rebreak']:.0%} | {v['night_share']:.0%} | {v['open_share']:.0%} |")
    L += ["", "![年度輪廓](summary_out/s_fig2_year_profile.png)", "",
          "## 3. 各週期（近底進場，寫死標準後的回測）", "",
          "| 週期 | 樣本內每筆 | t | 樣本外每筆 | t | 停損出場（樣本外） | 被停損後又到停利（樣本外） | 判決 |", "|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        i, o = vn["tf"][T]["IS"], vn["tf"][T]["OOS"]
        bo = B[f"T{T}_OOS"]
        L.append(f"| {T}K | {i['mean_pts_today']:+.0f} | {i['t']:.2f} | {o['mean_pts_today']:+.0f} | {o['t']:.2f} | {bo['stop_share']:.0%} | {bo['stop_washed_then_target']:.0%} | 不通過 |")
    L += ["", "![週期×年度](summary_out/s_fig3_tf_year.png)", "",
          "## 4. 不通過的點逐一拆解", "",
          "### 4.1 停損放寬能不能救？（停利價不變，停損放在最低點下方 x 倍 B；每筆點數）", "",
          "| 週期 | 期間 | x＝0.5（原規則） | 1 | 2 | 3 | 5 |", "|---|---|---|---|---|---|---|"]
    for T in TFS:
        for per, lab in (("IS", "樣本內"), ("OOS", "樣本外")):
            sw = B[f"T{T}_{per}"]["sweep"]
            L.append(f"| {T}K | {lab} | " + " | ".join(pts(sw[f'x{x:g}']['mean_pct']) for x in (0.5, 1, 2, 3, 5)) + " |")
    L += ["", "- 讀法：樣本外放寬多半更差。只有 60K 放到 5 倍時樣本外轉正，但只有 38 筆，又是看完結果才挑的，不能直接用。", "",
          "![停損放寬](summary_out/s_fig4_stop_sweep.png)", "",
          "### 4.2 日盤 vs 夜盤進場（每筆點數）", "", "| 週期 | 樣本內 日盤 | 樣本內 夜盤 | 樣本外 日盤 | 樣本外 夜盤 |", "|---|---|---|---|---|"]
    for T in TFS:
        i, o = B[f"T{T}_IS"], B[f"T{T}_OOS"]
        L.append(f"| {T}K | {pts(i['day_mean_pct'])} | {pts(i['night_mean_pct'])} | {pts(o['day_mean_pct'])} | {pts(o['night_mean_pct'])} |")
    L += ["", "### 4.3 第一次 vs 第二次進場（每筆點數）", "", "| 週期 | 樣本內 第一次 | 第二次 | 樣本外 第一次 | 第二次 |", "|---|---|---|---|---|"]
    for T in TFS:
        i, o = B[f"T{T}_IS"], B[f"T{T}_OOS"]
        L.append(f"| {T}K | {pts(i['first_try_mean_pct'])} | {pts(i['second_try_mean_pct'])} | {pts(o['first_try_mean_pct'])} | {pts(o['second_try_mean_pct'])} |")
    L += ["", "### 4.4 審查抓到的兩個執行問題（下一版一定要改）", "",
          "- 「那一分鐘沒創新低才成交」用到未來：一分鐘的最低價要收完才知道。下一版用 MC 的 K 棒收盤下單邏輯（觸價單在下一根成交，同一根再看停損）。補上後 10K 樣本外每筆 +2 點變 −7 點；其他週期幾乎不變。",
          "- 跌停鎖死時停損出不去：2025-04-07 整天鎖跌停，實際要到夜盤 15:01 才出得去；這筆從 −1,689 點更正為約 −3,088 點。下一版要有「休市前不進場、休市前平倉」（L1–L6 都有）和「漲跌停鎖死延後出場」。", "",
          "## 5. 規律整理（給下一版的假設）", "",
          "1. 低點集中在三個時間：日盤開盤、11 點、夜盤收盤；夜盤殺下來的低點，常在日盤開盤再破一次。",
          "2. 從高點直接急殺的會彈；已經在跌勢裡的不會。",
          "3. 近底進場的停損，一半以上是被洗掉而不是趨勢反轉；但放寬停損會讓真的反轉賠更多。所以要改的是進場時點：避開「還會被開盤再砍一刀」的位置。",
          "4. 反彈的量：低點後 4 小時回補下殺的約三成；停利應該用「回補下殺的幾成」來定，而不是只用盈虧比倍數。",
          "5. 10K 以上才付得起成本；3K、5K 放棄。", ""]
    (base / "REBOUND_SUMMARY_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written")


if __name__ == "__main__":
    main()
