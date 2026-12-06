"""台指期 15 分 K 描述統計（Willy 12/5「要如何在15分週期下，才能實際賺錢。且賺到類似於60K周期的量體以及年化」）。
不是策略試驗：沒有進出場規則、不算損益，只回答三個設計問題：
  1. 15 分 K 是趨勢還是反轉？（變異數比 VR；>1＝延續、<1＝反轉）
  2. 哪些時段一根 K 的振幅大、成本佔比小？
  3. 要賺到 v0.0.12 的量體，每組要賺多少？（量體預算）
執行（約 1 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_tf15_diag_stats.py"
預期最後一行：L7_TF15_DIAG 完成
輸出：docs/research/rebound_20261127/l7_tf/tf15_diag/（VR.csv、SLOT.csv、BUDGET.csv、TRENDDAY.csv）
"""
import hashlib
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
OUT = DOC / "l7_tf/tf15_diag"
OUT.mkdir(parents=True, exist_ok=True)
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
RAW_SHA = "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a"
V12 = DOC / "l7_tf/selfsim/reg60/trades.csv"
COST_GROUP = 20.0          # 2 口來回，每口每邊 5 點（MC 口徑）
P25 = pd.Timestamp("2025-01-01")
END = pd.Timestamp("2026-12-05 05:00")
assert hashlib.sha256(RAW.read_bytes()).hexdigest() == RAW_SHA, "原始資料雜湊不符"

raw = pd.read_csv(RAW, skipinitialspace=True, usecols=[0, 1, 2, 3, 4, 5])
raw.columns = [c.strip("<>") for c in raw.columns]
ts = pd.to_datetime(raw.Date + " " + raw.Time.str[:5], format="%Y/%m/%d %H:%M")
mod = ts.dt.hour * 60 + ts.dt.minute
day = (mod > 525) & (mod <= 825)
el = np.where(day, mod - 525, (mod - 900) % 1440)
sess = (ts.diff().dt.total_seconds().fillna(1e9) > 3600).cumsum()
df = pd.DataFrame(dict(ts=ts, o=raw.Open, h=raw.High, l=raw.Low, c=raw.Close, sess=sess, day=day, blk=(el - 1) // 15))
g = df.groupby(["sess", "blk"], sort=True)
b = g.agg(ts=("ts", "last"), o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), day=("day", "first")).reset_index()
b["per"] = np.where(b.ts >= P25, "2025–2026", "2018–2024")
b["kind"] = np.where(b.day, "日盤", "夜盤")
b["rng"] = b.h - b.l
b["ret"] = b.groupby("sess").c.diff()                     # 同一盤內收盤對收盤（點）
b["lr"] = np.log(b.c).groupby(b.sess).diff()

# ---- 1. 變異數比（同一盤內、重疊加總）----
rows = []
for (per, kind), x in b.groupby(["per", "kind"]):
    r1 = x.dropna(subset=["lr"])
    v1 = r1.lr.var()
    row = dict(period=per, session=kind, bars=len(r1), ac1=float(r1.groupby("sess").lr.apply(lambda s: s.autocorr(1)).mean()))
    for q in (2, 4, 8, 16):
        sq = r1.groupby("sess").lr.apply(lambda s: s.rolling(q).sum()).dropna()
        row[f"VR{q}"] = float(sq.var() / (q * v1))
    rows.append(row)
VR = pd.DataFrame(rows)
VR.to_csv(OUT / "VR.csv", index=False, encoding="utf-8-sig")

# ---- 2. 各時段振幅與成本佔比 ----
b["slot"] = b.ts.dt.strftime("%H:%M")
SL = b.groupby(["per", "kind", "slot"]).rng.agg(rng_med="median", bars="size").reset_index()
SL = SL[SL.bars >= 0.5 * SL.groupby(["per", "kind"]).bars.transform("max")]     # 去掉資料缺漏造成的零碎時段
SL["cost_share_pct"] = 100 * (COST_GROUP / 2) / SL.rng_med       # 每口來回 10 點 ÷ 一根振幅
SL.to_csv(OUT / "SLOT.csv", index=False, encoding="utf-8-sig")

# ---- 3. 趨勢日：日盤收盤-開盤 佔 全日高低 的比例 ----
d = df[df.day].copy()
d["date"] = d.ts.dt.date
dd = d.groupby("date").agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), ts=("ts", "last"))
dd["per"] = np.where(dd.ts >= P25, "2025–2026", "2018–2024")
dd["eff"] = (dd.c - dd.o).abs() / (dd.h - dd.l)
dd["rng"] = dd.h - dd.l
TD = dd.groupby("per").agg(days=("eff", "size"), eff_med=("eff", "median"), trend_day_pct=("eff", lambda s: 100 * (s >= 0.6).mean()),
                           day_rng_med=("rng", "median")).reset_index()
TD.to_csv(OUT / "TRENDDAY.csv", index=False, encoding="utf-8-sig")

# ---- 4. 量體預算：要賺到 v0.0.12 2025–26 每年淨點，每組要多少 ----
v = pd.read_csv(V12, encoding="utf-8-sig", parse_dates=["entry_time"])
v = v[v.entry_time >= P25]
yrs = (END - P25).total_seconds() / (365.25 * 86400)
per_year = v.net_pts.sum() / yrs
rng25 = float(b[(b.per == "2025–2026")].rng.median())
rng18 = float(b[(b.per == "2018–2024")].rng.median())
BU = []
for n in (17, 50, 100, 250, 500):
    need_net = per_year / n
    need_gross = need_net + COST_GROUP
    BU.append(dict(trades_per_year=n, need_net_per_group=need_net, need_gross_per_group=need_gross,
                   need_gross_per_lot=need_gross / 2, x_15m_range_2025=need_gross / 2 / rng25, x_15m_range_2018=need_gross / 2 / rng18,
                   cost_share_of_gross_pct=100 * COST_GROUP / need_gross))
BU = pd.DataFrame(BU)
BU.to_csv(OUT / "BUDGET.csv", index=False, encoding="utf-8-sig")

last_px = float(df.c.iloc[-1])
tax_pts = last_px * 0.00002                      # 期交稅 十萬分之二（每邊；以點數表示＝指數×稅率）
pd.set_option("display.width", 200)
print(f"v0.0.12 2025–26：{len(v)} 組、{v.net_pts.sum():,.0f} 點、{yrs:.2f} 年 → 每年 {per_year:,.0f} 點；每年 {len(v) / yrs:.1f} 組")
print(f"15 分 K 振幅中位數：2025–26 {rng25:.0f} 點、2018–24 {rng18:.0f} 點")
print(f"期交稅每邊約 {tax_pts:.2f} 點（最後收盤 {last_px:,.0f}）；MC 口徑每口每邊 5 點")
print("\n[1] 變異數比（>1 延續、<1 反轉）\n", VR.round(3).to_string(index=False))
print("\n[3] 日盤趨勢日（|收−開|÷全日高低 ≥ 0.6）\n", TD.round(3).to_string(index=False))
print("\n[4] 量體預算\n", BU.round(2).to_string(index=False))
for per in ("2025–2026", "2018–2024"):
    for kind in ("日盤", "夜盤"):
        s = SL[(SL.per == per) & (SL.kind == kind)].sort_values("rng_med", ascending=False)
        print(f"\n[2] {per} {kind} 振幅前 5 時段：", "；".join(f"{r.slot} {r.rng_med:.0f}點（成本 {r.cost_share_pct:.0f}%）" for r in s.head(5).itertuples()),
              "｜後 3：", "；".join(f"{r.slot} {r.rng_med:.0f}點" for r in s.tail(3).itertuples()))
# ---- 5. 槌子 15 分版上限：成本算 0、兩批 648 組裡 2025–26 毛利最高的一組 ----
for d in ("wfo15", "wfo15_h60"):
    A = pd.read_csv(DOC / f"l7_tf/{d}/WFO15_all_trades.csv.gz", parse_dates=["entry_time"])
    gg = A[A.entry_time >= P25].groupby("combo").gross_pts.sum().sort_values(ascending=False)
    print(f"[5] {d}：2025–26 毛利（成本算 0）最高 {gg.index[0]} {gg.iloc[0]:,.0f} 點＝v0.0.12 淨點的 {100 * gg.iloc[0] / v.net_pts.sum():.1f}%；"
          f"超過 v0.0.12 淨點的組 {int((gg > v.net_pts.sum()).sum())}")
shutil.copyfile(__file__, str(__file__) + ".txt")
print("L7_TF15_DIAG 完成")
