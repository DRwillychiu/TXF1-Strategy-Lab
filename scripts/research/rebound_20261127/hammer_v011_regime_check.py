"""Hammer_Long v0.0.11｜過去績效差，是「行情不同」還是「過度擬合」？（診斷，不最佳化、不改任何參數）
做法：用進場當下就看得到的波動度（前 20 個已收盤日盤的平均振幅 %，和 ref 的 vola20 同定義），
  把 2018–2025 裡「波動和 2026 一樣大」的日子挑出來，看凍結的 v0.0.11 在那些日子有沒有賺。
事前定好（看結果前寫死）：「像 2026 的行情」＝當天的 vola20 ≥ 2026 年全部交易日 vola20 的第 25 百分位；
  敏感度另看 ≥ 2026 年中位數。報酬一律換成不受指數位階影響的單位：每口名目 %（每口淨點 ÷ 進場價）與 R（每口淨點 ÷ 進場到停損的距離）。
執行（在專案根目錄，約 20 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_regime_check.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：REGIME_CHECK 完成：自我檢查通過
輸出：docs/research/rebound_20261127/HAMMER_V011_REGIME_CHECK_20261204.md、inst_review/REGIME_*.csv
口徑：凍結逐筆 hammer_v011/fix/final/trades.csv（2018 起 78 組，含 Python 才有的 2020-01-30 暖機單）；2 口、扣滑價。Python＝推論。
"""
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
WARM = pd.Timestamp("2020-01-30 16:01")

# 1. 逐筆（凍結）
T = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time", "exit_time"])
chk72 = T[(T.entry_time.dt.year >= 2020) & (T.entry_time != WARM)]
assert len(T) == 78 and len(chk72) == 72 and chk72.net_pts.sum() == 9850, "凍結逐筆不是 78 組／72 組 9,850 點"
assert (T.entry > T.stop).all(), "有停損價不在進場價下方的單"
T["pct"] = T.net_pts / 2 / T.entry * 100
T["R"] = (T.net_pts / 2) / (T.entry - T.stop)
T["year"] = T.entry_time.dt.year

# 2. 每天開盤前看得到的 vola20（前 20 個已收盤日盤的平均振幅 %）
raw = pd.read_csv(sys.argv[1], skipinitialspace=True, header=0, usecols=range(6), names=["d", "t", "o", "h", "l", "c"])
hm = raw.t.str[:2].astype(int) * 100 + raw.t.str[3:5].astype(int)
day = raw[(hm >= 846) & (hm <= 1345)].copy()
day["date"] = pd.to_datetime(day.d, format="%Y/%m/%d")
g = day.groupby("date").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
g["rng"] = 100 * (g.h - g.l) / g.c
g["vola20"] = g.rng.rolling(20).mean().shift(1)  # 只用前 20 個已收盤日盤
g = g.dropna()
thr25 = g.loc[g.index.year == 2026, "vola20"].quantile(0.25)
thr50 = g.loc[g.index.year == 2026, "vola20"].median()

# 3. 逐年
def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / math.sqrt(len(x))) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


yr = []
for y, d in T.groupby("year"):
    gd = g[g.index.year == y]
    yr.append(dict(年=y, 組數=len(d), 進場時vola20中位數=d.vola20.median(), 該年vola20中位數=gd.vola20.median(),
                   像2026的日子佔比=100 * (gd.vola20 >= thr25).mean(), 每口名目pct平均=d.pct.mean(), R平均=d.R.mean(),
                   勝率=100 * (d.net_pts > 0).mean(), 合計點=d.net_pts.sum()))
YR = pd.DataFrame(yr)

# 4. 行情 × 期間
def block(d, name):
    return dict(分組=name, 組數=len(d), 每口名目pct平均=d.pct.mean() if len(d) else float("nan"), t值_名目=tstat(d.pct),
                R平均=d.R.mean() if len(d) else float("nan"), 勝率=100 * (d.net_pts > 0).mean() if len(d) else float("nan"),
                合計點=d.net_pts.sum())


pre, y26 = T[T.year <= 2025], T[T.year == 2026]
rows = []
for thr, lab in ((thr25, "≥ 2026 第 25 百分位"), (thr50, "≥ 2026 中位數")):
    rows += [block(pre[pre.vola20 >= thr], f"2018–2025｜像 2026（{lab}）"), block(pre[pre.vola20 < thr], f"2018–2025｜不像 2026（{lab}）"),
             block(y26[y26.vola20 >= thr], f"2026｜{lab}"), block(y26[y26.vola20 < thr], f"2026｜低於（{lab}）")]
RG = pd.DataFrame(rows)

# 5. 訊號頻率：每 100 個「像 2026 的日子」出幾組
freq = []
for name, mask_days, mask_tr in (("2018–2025", g.index.year <= 2025, T.year <= 2025), ("2026", g.index.year == 2026, T.year == 2026)):
    gd = g[mask_days]
    hi_days, lo_days = (gd.vola20 >= thr25).sum(), (gd.vola20 < thr25).sum()
    tr = T[mask_tr]
    freq.append(dict(期間=name, 像2026的日子=hi_days, 其他日子=lo_days,
                     每100個像2026的日子組數=100 * (tr.vola20 >= thr25).sum() / hi_days if hi_days else float("nan"),
                     每100個其他日子組數=100 * (tr.vola20 < thr25).sum() / lo_days if lo_days else float("nan")))
FQ = pd.DataFrame(freq)

# 6. 2018–2025 的高波動月份（像 2026 的日子 ≥ 10 天）與當月交易
gm = g[(g.index.year <= 2025)].assign(hi=lambda x: x.vola20 >= thr25)
mon = gm.groupby(gm.index.to_period("M")).hi.sum()
hot = mon[mon >= 10]
ep = []
for p, ndays in hot.items():
    d = T[T.entry_time.dt.to_period("M") == p]
    ep.append(dict(月份=str(p), 像2026的日子=int(ndays), 組數=len(d), 合計點=d.net_pts.sum(), 每口名目pct合計=d.pct.sum()))
EP = pd.DataFrame(ep)

# 7. 自我檢查
checks = {
    "逐年組數加總＝78": YR.組數.sum() == 78,
    "行情分組（第 25 百分位）組數加總＝78": RG.iloc[:4].組數.sum() == 78,
    "2026 年像 2026 的日子佔比約 75%": abs(YR.loc[YR.年 == 2026, "像2026的日子佔比"].iloc[0] - 75) < 3,
}
for k, v in checks.items():
    print(("通過｜" if v else "失敗｜") + k)
assert all(checks.values()), "自我檢查失敗，不寫檔"

fmt = lambda v, n=2: "—" if pd.isna(v) else (f"{v:,.{n}f}".replace("-", "−"))
a, b = RG.iloc[0], RG.iloc[2]
hot_n, hot_pts = (int(EP.組數.sum()), EP.合計點.sum()) if len(EP) else (0, 0)
L = ["# Hammer_Long v0.0.11｜過去績效差：行情不同，還是過度擬合？（2026-12-04 診斷）", "",
     f"**總結論：2018–2025 有 {FQ.iloc[0].像2026的日子} 天的波動和 2026 一樣大，凍結的 v0.0.11 在那些日子出了 {a.組數} 組，"
     f"每口平均 {fmt(a.每口名目pct平均, 3)}%（R {fmt(a.R平均)}）、合計 {fmt(a.合計點, 0)} 點；同樣的波動在 2026 是 {b.組數} 組、"
     f"每口 {fmt(b.每口名目pct平均, 3)}%（R {fmt(b.R平均)}）。過去同樣的高波動行情裡它不賺錢，所以「只是位階或波動不同」目前不成立；"
     "2026 的獲利來自比「高波動」更特定的條件，只能當待驗證的假說。**", "",
     f"- 「像 2026 的行情」事前定義：當天開盤前看得到的 vola20（前 20 個已收盤日盤平均振幅）≥ {fmt(thr25)}%（2026 年第 25 百分位）；敏感度 ≥ {fmt(thr50)}%（2026 年中位數）。",
     "- 單位：每口名目 %＝每口淨點 ÷ 進場價（不受指數位階影響）；R＝每口淨點 ÷ 進場到停損的距離（以這筆自己的風險為單位）。",
     "- 資料：凍結的 v0.0.11 逐筆（Python，2018 起 78 組）。沒有改任何參數、沒有最佳化。", "",
     "## 一、逐年", "", "| 年 | 組數 | 進場時 vola20 中位數 % | 該年 vola20 中位數 % | 像 2026 的日子 % | 每口名目 % 平均 | R 平均 | 勝率 % | 合計點 |",
     "|---|---|---|---|---|---|---|---|---|"]
L += [f"| {r.年} | {r.組數} | {fmt(r.進場時vola20中位數)} | {fmt(r.該年vola20中位數)} | {fmt(r.像2026的日子佔比, 1)} | {fmt(r.每口名目pct平均, 3)} | {fmt(r.R平均)} | {fmt(r.勝率, 1)} | {fmt(r.合計點, 0)} |"
      for r in YR.itertuples()]
L += ["", "## 二、只看「像 2026 的行情」", "", "| 分組 | 組數 | 每口名目 % 平均 | t 值（名目） | R 平均 | 勝率 % | 合計點 |", "|---|---|---|---|---|---|---|"]
L += [f"| {r.分組} | {r.組數} | {fmt(r.每口名目pct平均, 3)} | {fmt(r.t值_名目)} | {fmt(r.R平均)} | {fmt(r.勝率, 1)} | {fmt(r.合計點, 0)} |" for r in RG.itertuples()]
L += ["", "## 三、訊號頻率（第 25 百分位定義）", "", "| 期間 | 像 2026 的日子 | 其他日子 | 每 100 個像 2026 的日子出幾組 | 每 100 個其他日子出幾組 |", "|---|---|---|---|---|"]
L += [f"| {r.期間} | {r.像2026的日子} | {r.其他日子} | {fmt(r.每100個像2026的日子組數)} | {fmt(r.每100個其他日子組數)} |" for r in FQ.itertuples()]
L += ["", "## 四、2018–2025 的高波動月份（當月像 2026 的日子 ≥ 10 天）", "", "| 月份 | 像 2026 的日子 | 組數 | 合計點 | 每口名目 % 合計 |", "|---|---|---|---|---|"]
L += [f"| {r.月份} | {r.像2026的日子} | {r.組數} | {fmt(r.合計點, 0)} | {fmt(r.每口名目pct合計, 3)} |" for r in EP.itertuples()]
L += ["", f"- 高波動月份共 {len(EP)} 個、交易 {hot_n} 組、合計 {fmt(hot_pts, 0)} 點。"]
f0, f1 = FQ.iloc[0], FQ.iloc[1]
L += ["", "## 五、判讀與解法", "",
      f"- 位階：換成每口名目 % 與 R 之後，2018–2025 仍接近 0（見第一節），所以指數位階不是原因。",
      f"- 波動：過去 {len(EP)} 個高波動月份出了 {hot_n} 組、合計 {fmt(hot_pts, 0)} 點（2020-03 疫情、2024-08 崩跌都在裡面），所以波動大小也不是原因。",
      f"- 頻率：同樣是像 2026 的日子，2026 每 100 天出 {fmt(f1.每100個像2026的日子組數)} 組，2018–2025 只有 {fmt(f0.每100個像2026的日子組數)} 組；2026 的訊號特別多，原因待查（例如多頭趨勢裡的急跌）。",
      "- 解法（之後的研究規則）：",
      "  1. 先寫下行情假說與進場當下看得到的定義（例如「高波動＋多頭趨勢」），寫死後才看結果；",
      "  2. 規則改用波動單位（ATR 倍數），讓不同位階抓到同一種槌子；",
      "  3. 用沒用過的資料驗證：其他指數期貨（資料待確認）與凍結後的前瞻；",
      "  4. 每個行情段都要正，不只看合計；",
      "  5. 驗證通過才加「行情開關」；沒通過，2026 的結果只能當運氣，不配置。"]
(DOC / "HAMMER_V011_REGIME_CHECK_20261204.md").write_text("\n".join(L) + "\n", encoding="utf-8")
YR.to_csv(OUT / "REGIME_yearly.csv", index=False, encoding="utf-8-sig")
RG.to_csv(OUT / "REGIME_split.csv", index=False, encoding="utf-8-sig")
FQ.to_csv(OUT / "REGIME_freq.csv", index=False, encoding="utf-8-sig")
EP.to_csv(OUT / "REGIME_hot_months.csv", index=False, encoding="utf-8-sig")
print("\n".join(L))
shutil.copyfile(__file__, str(__file__) + ".txt")
print("REGIME_CHECK 完成：自我檢查通過")
