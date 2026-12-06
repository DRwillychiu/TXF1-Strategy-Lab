"""Hammer_Long v0.0.11 MC 報表比對表：今早 v0.0.9（支撐關，MC）→ v0.0.10 候選（Python）→ v0.0.11（MC），含變化率與年化報酬率。
只讀 MC 報表與既有逐筆檔，不重跑回測。
執行（在專案根目錄，約 5 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_mc_report.py "C:/Users/WILLY CHIU/Downloads/TXF1  Hammer_Long_v0.0.1 策略回測績效報告.xls" "C:/Users/WILLY CHIU/Downloads/TXF1  Hammer_Long_v0.0.1 策略回測績效報告_v0.0.9_KEYMODE0.xls"
預期最後一行：MC_REPORT 完成：自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V011_MC_REPORT_TABLES_20261203.md、HAMMER_V011_MC_REPORT_20261203.csv
口徑：2 口、滑價每口每邊 1,000 元（＝大台 5 點）、手續費 0。一「組」＝一次進場（2 口）。
年化報酬率（單利，和 MC 報表「年報酬率」同一種算法）＝期間淨利 ÷ 本金 ÷ 年數；年數＝期間起日到 MC 報表結束日的天數 ÷ 365.25。
  本金 A：大台 2 口、200 萬（MC 報表的原始資本）。本金 B：微台 2 口、15 萬（專案的帳戶規模；只當對照）。
  正式口徑＝本金 A（Willy 2026-12-03 裁決：「大台 2 口／200 萬」）。
"""
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
MC11, MC09 = Path(sys.argv[1]), Path(sys.argv[2])
PT_BIG, PT_MICRO = 200, 10
CAP_BIG, CAP_MICRO = 2_000_000, 150_000


def mc_groups(f):
    t = pd.read_excel(f, sheet_name="交易明細", header=None).iloc[3:]
    rows = []
    for r in t.itertuples(index=False):
        if isinstance(r[2], str) and r[2].startswith("進入"):
            rows.append((pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5]), float(r[8])))
    g = pd.DataFrame(rows, columns=["entry_time", "money"]).groupby("entry_time", as_index=False).money.sum()
    g["net_pts"] = g.money / PT_BIG
    return g, len(rows)


def mc_field(f, sheet, label):
    d = pd.read_excel(f, sheet_name=sheet, header=None)
    hit = d[d[0].astype(str).str.strip() == label]
    return hit.iloc[0, 1]


def mc_setting(f, label):
    d = pd.read_excel(f, sheet_name="設定", header=None)
    return d[d[0].astype(str).str.strip() == label].iloc[0, 1]


g11, legs11 = mc_groups(MC11)
g09, legs09 = mc_groups(MC09)
py10 = pd.read_csv(DOC / "hammer_v011/fix/base/trades.csv", parse_dates=["entry_time"])[["entry_time", "net_pts"]]
py10 = py10[py10.entry_time >= "2020-01-01"].reset_index(drop=True)
py11 = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time"])[["entry_time", "net_pts"]]
END = pd.Timestamp(str(mc_setting(MC11, "結束日期"))[:10])
VERS = [("v0.0.9 支撐關（MC，今早）", g09), ("v0.0.10 候選（Python）", py10), ("v0.0.11（MC）", g11)]
PERIODS = [("2025–2026", pd.Timestamp("2025-01-01")), ("2020 起（全部）", pd.Timestamp("2020-01-01"))]


def stat(t, start):
    t = t[t.entry_time >= start].reset_index(drop=True)
    s = t.net_pts
    years = (END - start).days / 365.25
    win, loss = s[s > 0], s[s <= 0]
    gp, gl = win.sum(), -s[s < 0].sum()
    eq = s.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    run = mx = 0
    for v in (s <= 0):
        run = run + 1 if v else 0
        mx = max(mx, run)
    m = t.groupby(t.entry_time.dt.strftime("%Y-%m")).net_pts.sum()
    tot = float(s.sum())
    return {
        "交易組數": len(s),
        "每年平均組數": round(len(s) / years, 1),
        "勝率 %": round(100 * len(win) / len(s), 1),
        "合計點數": round(tot, 0),
        "每組平均點數": round(s.mean(), 1),
        "獲利因子": round(gp / gl, 2),
        "扣掉最大一筆後點數": round(tot - s.max(), 0),
        "賺錢組平均點數": round(win.mean(), 1),
        "賠錢組平均點數": round(loss.mean(), 1),
        "賺賠比": round(win.mean() / -loss.mean(), 2),
        "最大一筆獲利點數": round(s.max(), 0),
        "最大一筆虧損點數": round(s.min(), 0),
        "最大回撤點數（平倉後）": round(dd, 0),
        "合計 ÷ 最大回撤": round(tot / dd, 2),
        "最長連續虧損組數": mx,
        "有交易的月份數": len(m),
        "賺錢月份數": int((m > 0).sum()),
        "合計金額 大台 2 口（元）": round(tot * PT_BIG, 0),
        "年化報酬率 % 大台 2 口／本金 200 萬": round(100 * tot * PT_BIG / CAP_BIG / years, 2),
        "最大回撤 佔本金 % 大台 2 口／200 萬": round(100 * dd * PT_BIG / CAP_BIG, 2),
        "合計金額 微台 2 口（元）": round(tot * PT_MICRO, 0),
        "年化報酬率 % 微台 2 口／本金 15 萬": round(100 * tot * PT_MICRO / CAP_MICRO / years, 2),
        "最大回撤 佔本金 % 微台 2 口／15 萬": round(100 * dd * PT_MICRO / CAP_MICRO, 2),
    }, years


LOWER = {"最大回撤點數（平倉後）", "最長連續虧損組數", "最大回撤 佔本金 % 大台 2 口／200 萬", "最大回撤 佔本金 % 微台 2 口／15 萬"}
NEUTRAL = {"有交易的月份數"}


def change(k, o, n_):
    diff = round(n_ - o, 2)
    if "%" in k:
        chg = f"{diff:+.2f} 個百分點" if "年化" in k or "佔本金" in k else f"{diff:+.1f} 個百分點"
        if "年化" in k and o > 0:
            chg += f"（{100 * (n_ - o) / o:+.1f}%）"
    elif o < 0 < n_:
        chg = "由負轉正"
    elif o > 0:
        chg = f"{100 * (n_ - o) / abs(o):+.1f}%"
    elif o < 0:
        chg = f"虧損幅度 {100 * (abs(n_) - abs(o)) / abs(o):+.1f}%"
    else:
        chg = "基準為 0"
    if k in NEUTRAL:
        d = "—"
    elif n_ == o:
        d = "持平"
    else:
        d = "變好" if ((n_ < o) if k in LOWER else (n_ > o)) else "變差"
    return diff, chg.replace("-", "−"), d


def fmt(v):
    if isinstance(v, str):
        return v
    if float(v).is_integer():
        return f"{int(v):,}".replace("-", "−")
    return f"{v:,.2f}".rstrip("0").rstrip(".").replace("-", "−")


res, rows, text = {}, [], []
text += ["# Hammer_Long v0.0.11｜MC 報表比對表與變化率（2026-12-03）", "",
         "口徑：2 口、滑價每口每邊 1,000 元（大台 5 點）、手續費 0；一「組」＝一次進場。",
         "v0.0.9 與 v0.0.11 是 Willy 的 MC 報表；v0.0.10 候選只有 Python（沒跑過 MC）。",
         f"年化報酬率（單利，和 MC 報表同算法）＝期間淨利 ÷ 本金 ÷ 年數；結束日 {END:%Y-%m-%d}。", "",
         "**正式口徑：大台 2 口／本金 200 萬**（Willy 2026-12-03 裁決）。微台 2 口／15 萬各列只當對照。", ""]
for pname, start in PERIODS:
    st = {v: stat(t, start) for v, t in VERS}
    years = st[VERS[0][0]][1]
    res[pname] = {v: st[v][0] for v in st}
    a, b, c = (res[pname][v] for v, _ in VERS)
    text += [f"## {pname}（{start:%Y-%m-%d} ～ {END:%Y-%m-%d}，{years:.2f} 年）", "",
             "| 指標 | " + " | ".join(v for v, _ in VERS) + " | 今天總變化（v0.0.11 對 v0.0.9） | 方向 | 最後一步（v0.0.11 對 v0.0.10） | 方向 |",
             "|---|---|---|---|---|---|---|---|"]
    for k in a:
        d1, c1, w1 = change(k, a[k], c[k])
        d2, c2, w2 = change(k, b[k], c[k])
        rows.append({"期間": pname, "指標": k, VERS[0][0]: a[k], VERS[1][0]: b[k], VERS[2][0]: c[k],
                     "差值(對v0.0.9)": d1, "變化率(對v0.0.9)": c1, "方向(對v0.0.9)": w1,
                     "差值(對v0.0.10)": d2, "變化率(對v0.0.10)": c2, "方向(對v0.0.10)": w2})
        text.append(f"| {k} | {fmt(a[k])} | {fmt(b[k])} | {fmt(c[k])} | {c1} | {w1} | {c2} | {w2} |")
    text.append("")

# ---------- 逐年 ----------
text += ["## 逐年（點數；右邊兩欄是 v0.0.11 當年報酬率＝當年淨利 ÷ 本金，2026 年算到報表結束日，不是年化）", "",
         "| 年度 | v0.0.9 組數 | v0.0.9 點數 | v0.0.10 組數 | v0.0.10 點數 | v0.0.11 組數 | v0.0.11 點數 | v0.0.11 大台 2 口／200 萬 | v0.0.11 微台 2 口／15 萬 |",
         "|---|---|---|---|---|---|---|---|---|"]
yr_rows = []
for y in range(2020, 2027):
    cells = []
    for _, t in VERS:
        s = t.net_pts[t.entry_time.dt.year == y]
        cells += [len(s), round(float(s.sum()), 0)]
    p11 = cells[-1]
    r_big, r_micro = round(100 * p11 * PT_BIG / CAP_BIG, 2), round(100 * p11 * PT_MICRO / CAP_MICRO, 2)
    yr_rows.append((y, *cells, r_big, r_micro))
    text.append(f"| {y} | " + " | ".join(fmt(v) for v in cells) + f" | {fmt(r_big)}% | {fmt(r_micro)}% |")
text.append("")

# ---------- MC 報表自己的數字 ----------
FIELDS = [("策略分析", "淨利"), ("策略分析", "毛利"), ("策略分析", "毛損"), ("策略分析", "獲利因子"), ("策略分析", "初始資本報酬"),
          ("策略分析", "年報酬率"), ("策略分析", "最大策略虧損"), ("策略分析", "最大策略虧損 (%)"), ("策略分析", "最大平倉交易虧損"),
          ("策略分析", "帳戶所需金額"), ("策略分析", "滑價支付"), ("交易分析", "交易總次數"), ("交易分析", "勝率"),
          ("交易分析", "最大的交易獲利"), ("交易分析", "最大的交易虧損")]
text += ["## MC 報表自己列的數字（全期，大台 2 口、原始資本 200 萬；MC 的「交易」是一口一筆，和上面的「組」不同）", "",
         "| MC 欄位 | v0.0.9 支撐關 | v0.0.11 | 差值 | 變化率 |", "|---|---|---|---|---|"]
mcv = {}
for sh, lab in FIELDS:
    o, n_ = float(mc_field(MC09, sh, lab)), float(mc_field(MC11, sh, lab))
    mcv[lab] = (o, n_)
    if "%" in lab or lab in ("初始資本報酬", "年報酬率", "勝率"):
        chg = f"{n_ - o:+.2f} 個百分點"
    elif o > 0:
        chg = f"{100 * (n_ - o) / o:+.1f}%"
    else:
        chg = f"負值的幅度 {100 * (abs(n_) - abs(o)) / abs(o):+.1f}%"
    text.append(f"| {lab} | {fmt(round(o, 2))} | {fmt(round(n_, 2))} | {fmt(round(n_ - o, 2))} | {chg.replace('-', '−')} |")
dd_o, dd_n = -mcv["最大策略虧損"][0] / PT_BIG, -mcv["最大策略虧損"][1] / PT_BIG
text += ["", "MC 的「最大策略虧損」是含持倉中浮動損益、從資金高點到低點的最大跌幅（比上面「平倉後」的回撤嚴格）：",
         f"- v0.0.9 支撐關：{dd_o:,.0f} 點；大台 2 口 {dd_o * PT_BIG:,.0f} 元，佔 200 萬的 {100 * dd_o * PT_BIG / CAP_BIG:.2f}%"
         f"（對照：微台 2 口 {dd_o * PT_MICRO:,.0f} 元，佔 15 萬的 {100 * dd_o * PT_MICRO / CAP_MICRO:.2f}%）",
         f"- v0.0.11：{dd_n:,.0f} 點；大台 2 口 {dd_n * PT_BIG:,.0f} 元，佔 200 萬的 {100 * dd_n * PT_BIG / CAP_BIG:.2f}%"
         f"（對照：微台 2 口 {dd_n * PT_MICRO:,.0f} 元，佔 15 萬的 {100 * dd_n * PT_MICRO / CAP_MICRO:.2f}%）"]
text += ["", f"MC 資料期間：v0.0.9 報表 {mc_setting(MC09, '開始日期')} ～ {mc_setting(MC09, '結束日期')}；"
         f"v0.0.11 報表 {mc_setting(MC11, '開始日期')} ～ {mc_setting(MC11, '結束日期')}（開始日期是第一筆交易的時間）", ""]

# ---------- MC 對 Python ----------
m = g11.merge(py11, on="entry_time", how="outer", suffixes=("_mc", "_py"), indicator=True)
only_py = m[m._merge == "right_only"]
both = m[m._merge == "both"]
same_pts = bool((both.net_pts_mc - both.net_pts_py).abs().max() < 1e-9)
text += ["## MC 對 Python（v0.0.11）", "",
         f"- MC {len(g11)} 組（{legs11} 筆出場）；Python 2020 起 {int((py11.entry_time >= '2020-01-01').sum())} 組。",
         f"- 兩邊都有的 {len(both)} 組，每組損益{'全部相同' if same_pts else '有不同'}。",
         "- 只有 Python 有的：" + "、".join(f"{r.entry_time}（{r.net_pts_py:+.0f} 點）" for r in only_py[only_py.entry_time >= '2020-01-01'].itertuples()),
         f"- 只有 MC 有的：{int((m._merge == 'left_only').sum())} 組。", ""]

print("\n".join(text))

# ---------- 自我檢查 ----------
r11, r09 = res["2025–2026"][VERS[2][0]], res["2025–2026"][VERS[0][0]]
years_mc = (END - pd.Timestamp("2020-01-08")).days / 365.25          # MC 從 2020/1/8 前後才開始計算（暖機）
checks = {
    "MC v0.0.11 逐組加總＝報表淨利": abs(g11.money.sum() - mcv["淨利"][1]) < 1e-6,
    "MC v0.0.9 逐組加總＝報表淨利": abs(g09.money.sum() - mcv["淨利"][0]) < 1e-6,
    "MC v0.0.11 2025–2026＝33 組、9,593 點（Python 預期）": r11["交易組數"] == 33 and r11["合計點數"] == 9593,
    "MC v0.0.9 2025–2026＝12 組、1,422 點": r09["交易組數"] == 12 and r09["合計點數"] == 1422,
    "MC v0.0.11 全期 72 組、114 筆出場": len(g11) == 72 and legs11 == 114,
    "兩邊都有的組損益相同": same_pts and len(both) == 72,
    "只有 MC 有的＝0 組": int((m._merge == "left_only").sum()) == 0,
    "用同算法重算 MC 年報酬率（差 < 0.1）": abs(100 * mcv["淨利"][1] / CAP_BIG / years_mc - mcv["年報酬率"][1]) < 0.1,
}
for k, v in checks.items():
    print(("通過｜" if v else "不通過｜") + k)
shutil.copyfile(__file__, str(__file__) + ".txt")
# 檢查沒過就不寫檔（12/3 21:38 的報表是 MC 參數回到預設值的版本，先寫檔會蓋掉正確的表）
assert all(checks.values()), "自我檢查失敗：這份 MC 報表不是 v0.0.11 的設定，沒有寫任何輸出檔"
(DOC / "HAMMER_V011_MC_REPORT_TABLES_20261203.md").write_text("\n".join(text), encoding="utf-8")
pd.DataFrame(rows).to_csv(DOC / "HAMMER_V011_MC_REPORT_20261203.csv", index=False, encoding="utf-8-sig")
print("MC_REPORT 完成：自我檢查全部通過")
