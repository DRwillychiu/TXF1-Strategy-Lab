"""L7（Hammer_Long）保本前後 MC 報表完整比對：BEOn＝false（保本前）對 BEOn＝true（保本後）。
只讀兩份 MC 報表，不重跑回測；數字全部由程式從報表讀出或計算。
執行（任何資料夾都可以，約 10 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_be60_mc_compare.py"
預期最後一行：BE60_MC_COMPARE 完成：自我檢查全部通過
輸出：docs/research/rebound_20261127/L7_BE60_MC_COMPARE_20261205.md、L7_BE60_MC_COMPARE_20261205.csv
口徑：大台 2 口、滑價每口每邊 1,000 元（＝5 點）、手續費 0、本金 200 萬（Willy 2026-12-03 裁決的正式口徑）；微台 2 口／15 萬只當對照。
一「組」＝一次進場（2 口）；MC 的「交易」是一口一筆。
年化報酬率（單利，和 MC「年報酬率」同算法）＝期間淨利 ÷ 本金 ÷ 年數；年數＝期間起日到報表結束日的天數 ÷ 365.25。
"""
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OFF = DOC / "mc_reports/20261205_1338_BE60_BEoff_1min_fixed.xls"
ON = DOC / "mc_reports/20261205_1343_BE60_BEon_1min_fixed.xls"
OUT_MD = DOC / "L7_BE60_MC_COMPARE_20261205.md"
OUT_CSV = DOC / "L7_BE60_MC_COMPARE_20261205.csv"
PT_BIG, PT_MICRO = 200, 10
CAP_BIG, CAP_MICRO = 2_000_000, 150_000
MINUS = "\u2212"


# ---------- 讀報表 ----------
def legs(f):
    """交易明細：每筆 MC 交易＝進場列＋下一列出場列。"""
    t = pd.read_excel(f, sheet_name="交易明細", header=None).iloc[3:].reset_index(drop=True)
    out = []
    for i in range(0, len(t) - 1):
        r, x = t.iloc[i], t.iloc[i + 1]
        if isinstance(r[2], str) and r[2].startswith("進入"):
            out.append({
                "entry_time": pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5]),
                "entry_px": float(r[6]), "qty": int(r[7]), "money": float(r[8]),
                "exit_sig": str(x[3]), "exit_time": pd.Timestamp(str(x[4])[:10] + " " + str(x[5])[:5]),
                "exit_px": float(x[6]),
            })
    return pd.DataFrame(out)


def groups(lg):
    g = lg.groupby("entry_time", as_index=False).agg(money=("money", "sum"), lots=("qty", "sum"))
    g["net_pts"] = g.money / PT_BIG
    return g


def block(f, sheet, first, last):
    """讀某頁從 first 到 last（含）之間、「所有交易」欄是數字的列。"""
    d = pd.read_excel(f, sheet_name=sheet, header=None)
    lab = d[0].astype(str).str.strip()
    i0 = lab[lab == first].index[0]
    i1 = lab[lab == last].index[0]
    rows = []
    for i in range(i0, i1 + 1):
        v = d.iloc[i, 1]
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if fv == fv and lab[i] != "nan":            # 跳過空白列與段落標題（NaN）
            rows.append((lab[i], fv))
    return rows


def text_field(f, sheet, label):
    d = pd.read_excel(f, sheet_name=sheet, header=None)
    return str(d[d[0].astype(str).str.strip() == label].iloc[0, 1])


def annual(f):
    p = pd.read_excel(f, sheet_name="週期性分析", header=None)
    lab = p[0].astype(str)
    i = lab[lab == "Annual Period Analysis"].index[0] + 3
    out = {}
    while i < len(p) and str(p.iloc[i, 0]) != "nan":
        out[int(p.iloc[i, 0])] = (float(p.iloc[i, 1]), int(p.iloc[i, 5]), float(p.iloc[i, 6]))
        i += 1
    return out


def setting_rows(f):
    d = pd.read_excel(f, sheet_name="設定", header=None)
    return [" ".join(str(c) for c in r if str(c) != "nan") for r in d.itertuples(index=False)]


# ---------- 變化率 ----------
PCT_UNIT = {"勝率", "年報酬率", "月報酬率", "初始資本報酬", "最大策略虧損 (%)", "最大平倉交易虧損 (%)",
            "策略在市場的時間百分比", "最大連續獲利 (%)", "最大連續虧損 (%)"}
LOWER_BETTER = {"帳戶所需金額", "滑價支付", "虧損交易次數", "最大連續虧損交易次數", "月報酬的標準差",
                "最大回撤點數（平倉後）", "最長連續虧損組數", "最大回撤 佔本金 % 大台 2 口／200 萬",
                "最大回撤 佔本金 % 微台 2 口／15 萬"}
NEUTRAL = {"交易總次數", "平倉交易的平均K棒數", "獲利平倉交易的平均K棒數", "虧損平倉交易的平均K棒數",
           "獲利平倉交易間的平均K棒數", "虧損平倉交易間的平均K棒數", "最大持有契約數量", "佣金支付",
           "買進持有績效", "有交易的月份數", "交易組數", "每年平均組數", "策略在市場的時間百分比"}


def change(k, o, n):
    d = n - o
    if abs(d) < 1e-9:
        return 0.0, "0.0%", "持平"
    if o == 0:
        rate = "基準為 0"
    elif o < 0 and n < 0:                       # 負值：看幅度，變小＝虧損變小
        rate = f"{100 * (abs(n) - abs(o)) / abs(o):+.1f}%"
    elif o < 0 < n:
        rate = "由負轉正"
    else:
        rate = f"{100 * d / abs(o):+.1f}%"
    if k in NEUTRAL:
        w = "—"
    else:
        w = "變好" if ((n < o) if k in LOWER_BETTER else (n > o)) else "變差"
    return d, rate.replace("-", MINUS), w


def fmt(v, k=""):
    if isinstance(v, str):
        return v
    if k in PCT_UNIT or "%" in k or "比率" in k or "因子" in k or "比" in k:
        s = f"{v:,.2f}"
    elif float(v).is_integer():
        s = f"{int(v):,}"
    else:
        s = f"{v:,.1f}"
    return s.replace("-", MINUS)


def fmt_diff(d, k):
    if abs(d) < 1e-9:
        return "±0"
    s = fmt(d, k)
    s = s if s.startswith(MINUS) else "+" + s
    return s + (" 個百分點" if k in PCT_UNIT else "")


# ---------- 組層級期間統計（同 hammer_v011_mc_report.py 的定義） ----------
def stat(t, start, end):
    t = t[t.entry_time >= start].reset_index(drop=True)
    s = t.net_pts
    years = (end - start).days / 365.25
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


PCT_UNIT |= {"勝率 %", "年化報酬率 % 大台 2 口／本金 200 萬", "最大回撤 佔本金 % 大台 2 口／200 萬",
             "年化報酬率 % 微台 2 口／本金 15 萬", "最大回撤 佔本金 % 微台 2 口／15 萬"}

# ---------- 主程式 ----------
lg_off, lg_on = legs(OFF), legs(ON)
g_off, g_on = groups(lg_off), groups(lg_on)
END = pd.Timestamp(text_field(ON, "設定", "結束日期")[:10])
rows_csv, text = [], []

text += ["# L7（Hammer_Long）保本前後 MC 報表完整比對（2026-12-05）", "",
         f"- 保本前：`{OFF.name}`（BEOn＝false，等於凍結版 v0.0.11）",
         f"- 保本後：`{ON.name}`（BEOn＝true，第二口保本：60 分 K 收盤 ≤ 進場價就出）",
         "- 兩份都是 Willy 的 MC（資料 1＝TXF1 1 分鐘、資料 2＝TXF1 60 分鐘，12/5 13:34 資料修好後）；同一個訊號只差 BEOn 一個輸入。",
         "- 口徑：大台 2 口、滑價每口每邊 1,000 元、手續費 0、本金 200 萬（正式口徑）。",
         f"- 報表期間：{text_field(ON, '設定', '開始日期')} ～ {text_field(ON, '設定', '結束日期')}；年化＝單利。", ""]

# A. 策略分析
text += ["## 一、MC 策略分析頁（全期，所有交易）", "", "| 指標 | 保本前 | 保本後 | 差異 | 變化率 | 方向 |", "|---|---|---|---|---|---|"]
a_off = block(OFF, "策略分析", "淨利", "調整後淨利/最大策略績效拉回百分比")
a_on = dict(block(ON, "策略分析", "淨利", "調整後淨利/最大策略績效拉回百分比"))
for k, o in a_off:
    n = a_on[k]
    d, rate, w = change(k, o, n)
    text.append(f"| {k} | {fmt(o, k)} | {fmt(n, k)} | {fmt_diff(d, k)} | {rate} | {w} |")
    rows_csv.append({"段落": "策略分析", "指標": k, "保本前": o, "保本後": n, "差異": d, "變化率": rate, "方向": w})
for k in ("最長的持平期間", "最大策略虧損日期", "最大平倉交易虧損日期"):
    text.append(f"| {k} | {text_field(OFF, '策略分析', k)} | {text_field(ON, '策略分析', k)} | "
                f"{'相同' if text_field(OFF, '策略分析', k) == text_field(ON, '策略分析', k) else '不同'} | — | — |")
text.append("")

# B. 交易分析
text += ["## 二、MC 交易分析頁（全期；MC 的「交易」是一口一筆）", "", "| 指標 | 保本前 | 保本後 | 差異 | 變化率 | 方向 |", "|---|---|---|---|---|---|"]
b_off = block(OFF, "交易分析", "交易總次數", "最大連續虧損 (%)")
b_on = dict(block(ON, "交易分析", "交易總次數", "最大連續虧損 (%)"))
skip = ("1 Std", "平均交易金額 +1", "平均交易金額 -1", "極端交易", "Z值", "信賴界限", "最大值", "平均值", "1標準差")
for k, o in b_off:
    if k.startswith(skip) or k not in b_on:
        continue
    n = b_on[k]
    d, rate, w = change(k, o, n)
    text.append(f"| {k} | {fmt(o, k)} | {fmt(n, k)} | {fmt_diff(d, k)} | {rate} | {w} |")
    rows_csv.append({"段落": "交易分析", "指標": k, "保本前": o, "保本後": n, "差異": d, "變化率": rate, "方向": w})
text.append("")

# C. 逐年（MC 週期性分析，依出場日）
y_off, y_on = annual(OFF), annual(ON)
text += ["## 三、逐年（MC 週期性分析頁，依出場日；當年報酬率＝當年淨利 ÷ 200 萬，2026 算到報表結束日）", "",
         "| 年度 | 保本前 淨利 | 保本後 淨利 | 差異 | 保本前 當年報酬率 | 保本後 當年報酬率 | 保本前 筆數／勝率 | 保本後 筆數／勝率 |",
         "|---|---|---|---|---|---|---|---|"]
for y in sorted(y_off):
    (po, no, wo), (pn, nn, wn) = y_off[y], y_on[y]
    text.append(f"| {y} | {fmt(po)} | {fmt(pn)} | {fmt_diff(pn - po, '')} | {fmt(100 * po / CAP_BIG, '%')}% | "
                f"{fmt(100 * pn / CAP_BIG, '%')}% | {no}／{wo:.1f}% | {nn}／{wn:.1f}% |")
    rows_csv.append({"段落": "逐年", "指標": str(y), "保本前": po, "保本後": pn, "差異": pn - po, "變化率": "", "方向": ""})
text.append("")

# D. 組層級期間統計
PERIODS = [("2025–2026", pd.Timestamp("2025-01-01")), ("2020 起（全部）", pd.Timestamp("2020-01-01"))]
res = {}
for pname, start in PERIODS:
    so, yrs = stat(g_off, start, END)
    sn, _ = stat(g_on, start, END)
    res[pname] = (so, sn)
    text += [f"## 四、{pname}（一組＝一次進場；{start:%Y-%m-%d} ～ {END:%Y-%m-%d}，{yrs:.2f} 年）", "",
             "| 指標 | 保本前 | 保本後 | 差異 | 變化率 | 方向 |", "|---|---|---|---|---|---|"]
    for k in so:
        d, rate, w = change(k, so[k], sn[k])
        text.append(f"| {k} | {fmt(so[k], k)} | {fmt(sn[k], k)} | {fmt_diff(d, k)} | {rate} | {w} |")
        rows_csv.append({"段落": pname, "指標": k, "保本前": so[k], "保本後": sn[k], "差異": d, "變化率": rate, "方向": w})
    text.append("")

# E. 不同的組
m = g_off.merge(g_on, on="entry_time", how="outer", suffixes=("_off", "_on"), indicator=True)
diff = m[(m._merge == "both") & ((m.money_off - m.money_on).abs() > 1e-9)]
text += ["## 五、結果不同的組（其餘組逐口相同）", ""]
for r in diff.itertuples():
    text.append(f"### 進場 {r.entry_time:%Y-%m-%d %H:%M}：保本前 {fmt(r.money_off)} 元 → 保本後 {fmt(r.money_on)} 元"
                f"（差 {fmt_diff(r.money_on - r.money_off, '')} 元＝{fmt_diff((r.money_on - r.money_off) / PT_BIG, '')} 點）")
    text += ["", "| 版本 | 口數 | 進場價 | 出場訊號 | 出場時間 | 出場價 | 損益（元） |", "|---|---|---|---|---|---|---|"]
    for nm, lg in (("保本前", lg_off), ("保本後", lg_on)):
        for x in lg[lg.entry_time == r.entry_time].itertuples():
            text.append(f"| {nm} | {x.qty} | {x.entry_px:,.0f} | {x.exit_sig} | {x.exit_time:%Y-%m-%d %H:%M} | {x.exit_px:,.0f} | {fmt(x.money)} |")
    text.append("")

# F. 設定頁差異
s_off, s_on = setting_rows(OFF), setting_rows(ON)
set_diff = [(a, b) for a, b in zip(s_off, s_on) if a != b]


def params(row):
    return [p.strip() for p in row[row.index("(") + 1:row.rindex(")")].split(",")]


text += ["## 六、兩份報表設定頁的差異（應只有 BEOn）", ""]
p_diff = []
for a, b in set_diff:
    pa, pb = params(a), params(b)
    p_diff = [(i + 1, x, y) for i, (x, y) in enumerate(zip(pa, pb)) if x != y]
    text += [f"- 策略參數共 {len(pa)} 個，只有第 {', '.join(str(i) for i, _, _ in p_diff)} 個不同："
             + "；".join(f"保本前 {x} → 保本後 {y}" for _, x, y in p_diff),
             f"- 參數尾段（保本前）：`...{', '.join(pa[-6:])}`", f"- 參數尾段（保本後）：`...{', '.join(pb[-6:])}`"]
text.append("")

print("\n".join(text))

# ---------- 自我檢查 ----------
net_off, net_on = dict(a_off)["淨利"], a_on["淨利"]
be_groups_on = set(lg_on[lg_on.exit_sig == "HM_BE60"].entry_time)
checks = {
    "保本前淨利＝凍結基準 1,970,000": net_off == 1_970_000,
    "保本後淨利＝2,034,400": net_on == 2_034_400,
    "保本前逐組加總＝報表淨利": abs(g_off.money.sum() - net_off) < 1e-6,
    "保本後逐組加總＝報表淨利": abs(g_on.money.sum() - net_on) < 1e-6,
    "兩邊都是 72 組、114 筆": len(g_off) == len(g_on) == 72 and len(lg_off) == len(lg_on) == 114,
    "兩邊進場時間完全相同": bool((m._merge == "both").all()),
    "結果不同的組＝2 組": len(diff) == 2,
    "不同組的差額合計＝+64,400": abs((diff.money_on - diff.money_off).sum() - 64_400) < 1e-6,
    "保本前沒有 HM_BE60": int((lg_off.exit_sig == "HM_BE60").sum()) == 0,
    "HM_BE60 只出現在結果不同的組": be_groups_on == set(diff.entry_time),
    "逐年加總＝報表淨利（兩邊）": abs(sum(v[0] for v in y_off.values()) - net_off) < 1e-6
                             and abs(sum(v[0] for v in y_on.values()) - net_on) < 1e-6,
    "設定頁只有 1 列不同": len(set_diff) == 1,
    "策略參數只差 1 個：false → true（BEOn）": len(p_diff) == 1 and p_diff[0][1:] == ("false", "true"),
}
for k, v in checks.items():
    print(("通過｜" if v else "不通過｜") + k)
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks.values()), "自我檢查失敗：沒有寫任何輸出檔"
OUT_MD.write_text("\n".join(text) + "\n", encoding="utf-8")
pd.DataFrame(rows_csv).to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
print("BE60_MC_COMPARE 完成：自我檢查全部通過")
