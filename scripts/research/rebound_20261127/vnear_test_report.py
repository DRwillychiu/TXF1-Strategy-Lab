"""把 vnear.py test 的輸出（vnear_out/test.json）寫成第 4 步回測報告。數字全部由程式從 JSON 讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vnear_test_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

TFS = ("3", "5", "10", "15", "30", "60")


def f(x, d=2):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "—"
    return f"{x:+.{d}f}"


def g(st_, k, d=0, pct=False, sign=False):
    v = st_.get(k)
    if v is None:
        return "—"
    if pct:
        return f"{v:.0%}"
    return f"{v:+.{d}f}" if sign else f"{v:.{d}f}"


def main():
    base = Path(sys.argv[1])
    te = json.loads((base / "vnear_out" / "test.json").read_text(encoding="utf-8"))
    tf = te["tf"]
    passed = [T for T in TFS if tf[T]["IS"]["verdict"]["result"] == "通過" and tf[T]["OOS"]["verdict"]["result"] == "通過"]
    is_pass = [T for T in TFS if tf[T]["IS"]["verdict"]["result"] == "通過"]
    oos_pos = [T for T in TFS if (tf[T]["OOS"].get("mean_pct") or -1) > 0]
    L = ["# 近底搶反彈　第 4 步回測報告（2026-11-27）", "",
         f"> 標準：`{te['lock']['file']}`（SHA-256 {te['lock']['sha256'][:12]}…，寫死於 {te['lock']['locked_at']}，程式啟動時核對通過）。",
         f"> 資料：{te['data']['first'][:10]}～{te['data']['last'][:16]}，1 分 K {te['data']['n_min']:,} 根。點數＝大台 1 口，成本逐筆用當時價格。", "",
         "## 0. 結論", "",
         f"1. **判決**：6 個週期中，樣本內、樣本外都通過的：{'、'.join(T + 'K' for T in passed) if passed else '沒有'}；"
         f"樣本內通過的：{'、'.join(T + 'K' for T in is_pass) if is_pass else '沒有'}。",
         f"2. **樣本外每筆平均為正的週期**：{'、'.join(T + 'K' for T in oos_pos) if oos_pos else '沒有'}。",
         "3. 各週期的數字與沒過的關卡見下表。", ""]
    L += ["## 1. 各週期：挑出的參數與判決", "",
          "| 週期 | 挑出（k、m、R） | 期間 | 筆數 | 每筆（現在點位） | t | 勝率／打平 | 實際盈虧比 | 離最低點中位數 | 比隨機好 | 正的年數 | 判決 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        sel = tf[T]["selected"]
        for per, lab in (("IS", "樣本內"), ("OOS", "樣本外")):
            s = tf[T][per]
            if s.get("n", 0) < 2:
                L.append(f"| {T}K | k{sel['k']:g}、m{sel['m']:g}、R{sel['R']:g} | {lab} | {s.get('n', 0)} | — | — | — | — | — | — | — | {s['verdict']['result']} |")
                continue
            pl = s.get("placebo") or {}
            yrs = s.get("by_year", {})
            L.append(f"| {T}K | k{sel['k']:g}、m{sel['m']:g}、R{sel['R']:g} | {lab} | {s['n']} | {f(s['mean_pts_today'], 1)} | {f(s['t'])} | "
                     f"{s['win']:.0%}／{s['breakeven_win']:.0%} | {g(s, 'payoff', 2)} | {s['median_entry_above_low_today']:.0f} 點 | "
                     f"{pl.get('share_below', 0):.1%} | {s['verdict'].get('years_pos', '—')}/{len(yrs)} | {s['verdict']['result']} |")
    L += ["", "- 每筆（現在點位）＝扣成本後報酬 % × 37,854。m：B 是幾個 σ60（0.3 約 50 點、0.6 約 101 點）。", "",
          "## 2. 沒過的關卡", ""]
    for T in TFS:
        for per, lab in (("IS", "樣本內"), ("OOS", "樣本外")):
            v = tf[T][per]["verdict"]
            miss = [k for k, x in v.items() if x is False and not k.startswith("參考")]
            extra = ""
            if per == "OOS" and "參考：t ≥ 2.39" in v:
                extra = f"（參考：t ≥ 2.39 {'是' if v['參考：t ≥ 2.39'] else '否'}）"
            L.append(f"- {T}K {lab}：{v['result']}；" + ("沒過：" + "、".join(miss) if miss else "全部關卡都過") + extra)
    L += ["", "## 3. 出場與風險（挑出的那組）", "",
          "| 週期 | 期間 | 停利／停損／保險 | 第二次進場 | 時機優勢（z） | 每口風險 90% 分位 | 最差跳空 | 最差一筆 | 最長連虧 | 滑價 10／20 點 | 小台／微台 | 微台口數 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        for per, lab in (("IS", "樣本內"), ("OOS", "樣本外")):
            s = tf[T][per]
            if s.get("n", 0) < 2:
                continue
            kd = s["kinds"]
            L.append(f"| {T}K | {lab} | {kd['target']:.0%}／{kd['stop']:.0%}／{kd['time']:.0%} | {s['share_second_try']:.0%} | "
                     f"{s['timing_edge'] * 100:+.0f}（{f(s['timing_z'])}） | {s['risk_p90_pts']:.0f} | {s['worst_gap_pts']:.0f} | {s['worst_pts']:.0f} | "
                     f"{s['max_losing_streak']} | {f(s['mean_pts_slip10'], 1)}／{f(s['mean_pts_slip20'], 1)} | {f(s['mean_pts_MXF'], 1)}／{f(s['mean_pts_TMF'], 1)} | {s['tmf_contracts']} |")
    L += ["", "- 滑價、小台、微台欄是每筆平均淨點數（當時點數）。微台口數＝15 萬 × 15% ÷（（風險 90% 分位 ＋ 最差跳空）× 10 元）。", "",
          "## 4. 逐年（每筆扣成本後報酬 %）", "", "| 週期 | " + " | ".join(str(y) for y in range(2018, 2027)) + " |", "|---|" + "---|" * 9]
    for T in TFS:
        row = []
        for y in range(2018, 2027):
            per = "IS" if y <= 2023 else "OOS"
            v = tf[T][per].get("by_year", {}).get(str(y)) or tf[T][per].get("by_year", {}).get(y)
            row.append("—" if not v else f"{v['mean_pct']:+.2f}（{v['n']}）")
        L.append(f"| {T}K | " + " | ".join(row) + " |")
    L += ["", "## 5. 日盤／夜盤（每筆淨點數，當時點數）", "", "| 週期 | 期間 | 日盤 | 夜盤 |", "|---|---|---|---|"]
    for T in TFS:
        for per, lab in (("IS", "樣本內"), ("OOS", "樣本外")):
            s = tf[T][per]
            if s.get("n", 0) < 2:
                continue
            bs = s["by_session"]
            L.append(f"| {T}K | {lab} | {f(bs['day']['mean_pts'], 1)}（{bs['day']['n']}） | {f(bs['night']['mean_pts'], 1)}（{bs['night']['n']}） |")
    L += ["", "## 6. 樣本內 12 組格點（每筆扣成本後報酬 %；括號是 t）", "", "| 週期 | " + " | ".join(sorted(tf["3"]["grid_IS"].keys())) + " |", "|---|" + "---|" * 12]
    for T in TFS:
        gr = tf[T]["grid_IS"]
        L.append(f"| {T}K | " + " | ".join("—" if gr[k].get("mean_pct") is None else f"{gr[k]['mean_pct']:+.3f}（{f(gr[k]['t'])}）" for k in sorted(gr.keys())) + " |")
    ov = te.get("overlap", {})
    L += ["", "## 7. 和 L2、L3", "", "| 週期 | 和 L3 持倉重疊 | L3 同日損益相關 | 和 L2 持倉重疊 | L2 同日損益相關 |", "|---|---|---|---|---|"]
    for T in TFS:
        a, b_ = (ov.get("L3") or {}).get(T) or {}, (ov.get("L2") or {}).get(T) or {}
        L.append(f"| {T}K | {a.get('n_overlap_with_L3_position', '—')}/{a.get('n_trades_in_window', '—')} | {f(a.get('daily_pnl_corr_on_days_both_active'))} | "
                 f"{b_.get('n_overlap_with_L3_position', '—')}/{b_.get('n_trades_in_window', '—')} | {f(b_.get('daily_pnl_corr_on_days_both_active'))} |")
    L += ["", "- L2、L3 逐筆只涵蓋 2020-05 起的 MC 報表期間；重疊＝本策略持倉時間和對方持倉時間有交集的筆數。", "",
          "## 8. 四個漏洞", "",
          "1. **時序前視**：σ_T、σ60 都不含當根；從高點直接殺用的 95 根最高價含當根（收盤時已知）；進場用觸價單，只在那一分鐘沒有創新低時成交；停損、停利從進場下一分鐘才判斷。換月用乘比例調整，只移除換月缺口。",
          "2. **有效樣本**：每個週期的筆數見第 1 節；同一次急殺最多 2 筆。",
          "3. **信賴區間**：t 值、2,000 次隨機進場對照（同年度、同一小時、同時段、同風險、同盈虧比）；勝率對照打平勝率。",
          "4. **事後貼標**：主條件只用當下價格；樣本外用樣本內挑的參數，沒有再調。",
          "- **多重檢定**：72 組，Bonferroni 3.20；累計約 406 組要 3.67。", "",
          "## 9. 證據", "", "```",
          "python -I -X utf8 scripts/research/rebound_20261127/vnear.py test .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vnear_out --criteria docs/research/rebound_20261127/" + te["lock"]["file"] + " --lock docs/research/rebound_20261127/vnear_out/criteria_lock.json",
          "python -I -X utf8 scripts/research/rebound_20261127/vnear_test_report.py docs/research/rebound_20261127", "```", "",
          "- 輸出：`vnear_out/test.json`、`trades_T*_IS.csv`、`trades_T*_OOS.csv`、`test_run.log`", ""]
    (base / "VNEAR_STEP4_backtest_report_20261127.md").write_text("\n".join(L), encoding="utf-8")
    print("written", "passed", passed, "is_pass", is_pass, "oos_pos", oos_pos)


if __name__ == "__main__":
    main()
