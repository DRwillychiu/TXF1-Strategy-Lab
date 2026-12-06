"""Hammer_Long v0.0.11 機構級盡職審查｜報告用的衍生數字（百分比、佔本金、所需樣本數）全部由這支程式算，報告不心算。
只讀 inst_review/ 底下前三支審查程式的輸出與 MC 報表。
執行（在專案根目錄，約 5 秒；先跑完 hammer_v011_inst_review.py、_trials.py、_lookahead.py）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_inst_review_numbers.py
預期最後一行：INST_NUMBERS 完成：自我檢查通過，輸出 inst_review/REPORT_NUMBERS.csv
"""
import json
import shutil
from pathlib import Path
from statistics import NormalDist

import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
IR = DOC / "inst_review"
PT, CAP, PTM, CAPM = 200, 2_000_000, 10, 150_000

xl = pd.read_excel(DOC / "mc_reports/20261203_2153_v0.0.11_frozen_72trades.xls", sheet_name="交易明細", header=None).iloc[3:]
rows = [(str(r[4])[:10] + str(r[5])[:5], float(r[8])) for r in xl.itertuples(index=False) if isinstance(r[2], str) and r[2].startswith("進入")]
g = pd.DataFrame(rows, columns=["k", "m"]).groupby("k").m.sum()
SELF = {"MC 72 組": len(g) == 72, "MC 9,850 點": abs(g.sum() / PT - 9850) < 1e-9, "MC 1,970,000 元": abs(g.sum() - 1_970_000) < 1e-6}
for k, v in SELF.items():
    print(("通過｜" if v else "不通過｜") + "自我檢查：" + k)
assert all(SELF.values())

M = json.loads((IR / "RESULTS_main.json").read_text(encoding="utf-8"))
T = json.loads((IR / "RESULTS_trials.json").read_text(encoding="utf-8"))
B4 = pd.read_csv(IR / "B4_trade_stats.csv")
B5 = pd.read_csv(IR / "B5_concentration.csv")
C9 = pd.read_csv(IR / "C9_placebo.csv")
E16 = pd.read_csv(IR / "E16_forward_timing.csv")
out = []


def add(k, v, note=""):
    out.append(dict(項目=k, 數值=v, 說明=note))
    print(f"{k}：{v}  {note}")


d11 = M["D11"]
for lab, pts in (("平倉後 MDD", d11["closed_mdd"]), ("MC 盤中 MDD", d11["mc_intraday_dd"]), ("本程式盤中 MDD（收盤標價）", d11["my_dd_close_close"]),
                 ("單筆最差浮動（2 口）", -d11["worst_mtm_2lots"])):
    add(f"{lab} 點", round(pts, 0))
    add(f"{lab} 佔 200 萬 %（大台 2 口）", round(100 * pts * PT / CAP, 2))
    add(f"{lab} 佔 15 萬 %（微台 2 口）", round(100 * pts * PTM / CAPM, 2))
add("盤中 MDD ÷ 平倉後 MDD（倍）", round(d11["mc_intraday_dd"] / d11["closed_mdd"], 2))
for nm, w in d11["worst_60m"].items():
    add(f"2018 起最大 60 分 K 跌幅（{nm}）%", round(w["pct"], 2), w["when"])
    add(f"  換算目前 {M['data']['last_close']:.0f} 點：每口點數", round(w["pts_at_now"], 0))
    add(f"  大台 2 口 佔 200 萬 %", round(w["pct_of_cap"], 1))
    add(f"  微台 2 口 佔 15 萬 %", round(100 * 2 * w["pts_at_now"] * PTM / CAPM, 1))
    add(f"  99.9 百分位 %", round(w["p99_9"], 2))
d12 = M["D12"]
add("名目槓桿 大台 2 口／200 萬（倍）", round(d12["big_lev"], 2))
add("名目槓桿 微台 2 口／15 萬（倍）", round(d12["micro_lev"], 2))
r20 = B5[B5["期間"] == "2020–2026（MC 72 組）"].set_index("拿掉最好幾筆")
for kk in (1, 3, 5):
    add(f"2020–2026 拿掉最好 {kk} 筆 剩餘點數", r20.loc[kk, "剩餘點數"], f"變化 {100 * (r20.loc[kk, '剩餘點數'] / r20.loc[0, '剩餘點數'] - 1):.1f}%")
r26 = B5[B5["期間"] == "2026（MC＝Python）"].set_index("拿掉最好幾筆")
for kk in (1, 3, 5):
    add(f"2026 拿掉最好 {kk} 筆 剩餘點數", r26.loc[kk, "剩餘點數"], f"變化 {100 * (r26.loc[kk, '剩餘點數'] / r26.loc[0, '剩餘點數'] - 1):.1f}%")
add("2026 佔 2020–2026 獲利 %", round(100 * M["B5"]["share_2026_of_2020_26"], 1))
add("2020–2025 合計點（MC）", M["B5"]["pts_2020_2025"])
add("2026 前三個月份", ",".join(M["B5_months"]["top3"]), f"佔 2026 {100 * M['B5_months']['share']:.1f}%")
# 所需樣本數（單尾 α=5%、檢定力 80%）：n＝((z0.95＋z0.80)／每筆 SR)²
z = NormalDist().inv_cdf(0.95) + NormalDist().inv_cdf(0.80)
rate_all = E16.set_index("頻率口徑")["每月組數"]
for per in ("2026（MC＝Python）", "2020–2026（MC 72 組）", "2018–2025（Python，含暖機單）"):
    row = B4[(B4["期間"] == per) & (B4["單位"] == "% 名目（每口）")].iloc[0]
    sr = row["平均"] / row["標準差"]
    n = (z / sr) ** 2 if sr > 0 else float("inf")
    add(f"每筆 SR（名目）{per}", round(sr, 3))
    add(f"  要證明 >0 所需組數（α5%、檢定力 80%）", round(n, 0),
        f"長期頻率 {n / rate_all['2018–2026（78 組）']:.0f} 個月；2026 頻率 {n / rate_all['2026（28 組）']:.0f} 個月")
nt = T["B6_dsr_n_counted"]
for r in C9.itertuples():
    add(f"安慰劑 p 值 {r.期間}｜{r.對照組}（點）", round(r.p_pts, 4), f"乘上試驗數 {nt}＝{min(1, r.p_pts * nt):.2f}（Bonferroni）")
    add(f"  常態近似 z（名目）／p", f"{r.z_pct:.2f}／{r.p_normal_pct:.2e}", f"乘上試驗數 {nt}＝{min(1, r.p_normal_pct * nt):.3f}")
add("逐年波動與每組名目報酬的 Spearman", round(M["C10_vol_corr"], 2))
fin = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time"])
y26 = fin[fin.entry_time.dt.year == 2026]
sc = y26.net_pts / y26.entry * M["data"]["last_close"]
add("2026 最差一組換算到目前價位（點）", round(float(sc.min()), 0), f"原 {y26.net_pts.min():.0f} 點；換算後超過 1,092 點的組數 {int((sc < -1092).sum())}")
add("結算日跳空絕對值中位數 ÷ 平常日（倍）", round(M["A3"]["roll_gap_median_abs"] / M["A3"]["normal_gap_median_abs"], 2))
d13 = pd.read_csv(IR / "D13_costs.csv")
for r in d13.itertuples():
    add(f"成本敏感度 {r.期間}", f"扣費 {r.扣費後變化pct:.1f}%｜滑價加倍 {r.滑價加倍變化pct:.1f}%｜兩者 {r.兩者變化pct:.1f}%",
        f"兩者後 PF {r.滑價加倍扣費PF:.2f}、勝率 {r.滑價加倍扣費勝率:.1f}%")
pd.DataFrame(out).to_csv(IR / "REPORT_NUMBERS.csv", index=False, encoding="utf-8-sig")
shutil.copyfile(__file__, str(__file__) + ".txt")
print("INST_NUMBERS 完成：自我檢查通過，輸出 inst_review/REPORT_NUMBERS.csv")
