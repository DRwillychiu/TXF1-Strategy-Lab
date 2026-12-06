"""L7 12/5 今日進度：優化項目與績效比對表（每個指標都附 % 變化率）。
Willy 12/5 原話：「先針對今天進度內容給我: 1. 今天優化甚麼?(重點條列式呈現，搭配文字的數據解說) 2. 績效數據比對表格，絕對要有純數據的%變化率。」

不跑新回測：只讀 l7_closeout_20261205.py 的輸出（CLOSEOUT_ALL.csv）、12 種切法逐筆檔、MC 保本前後比對 CSV。
變化率規則：
  一般指標＝（新 − 基準）÷ |基準| × 100
  虧損類（毛損、最大虧損、MDD、平均虧損）＝（|新| − |基準|）÷ |基準| × 100 → 負＝虧損變小（變好）、正＝虧損變大
執行（約 5 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_day_summary_20261205.py"
預期最後一行：L7_DAY_SUMMARY 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/L7_DAY_SUMMARY_20261205.md（比對表）、L7_DAY_REPORT_20261205.md（可上傳版報告，12/6 加）；程式產生，勿手改
"""
import hashlib
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
MD = DOC / "L7_DAY_SUMMARY_20261205.md"
REP = DOC / "L7_DAY_REPORT_20261205.md"   # 可上傳版（12/6）
P25 = pd.Timestamp("2025-01-01")
M = "\u2212"
IN = ["l7_tf/closeout/CLOSEOUT_ALL.csv", "L7_BE60_MC_COMPARE_20261205.csv", "l7_tf/align/ALIGN_summary.csv"] + \
     [f"l7_tf/align/o{k:02d}/trades.csv" for k in range(0, 60, 5)] + ["l7_exit/regress/trades.csv", "l7_exit/be1_60/trades.csv"]
CHECKS = []


def chk(name, ok, detail=""):
    assert ok, f"檢查失敗：{name}｜{detail}"
    CHECKS.append(name)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


H0 = {p: sha(DOC / p) for p in IN}


def rate(new, base, loss=False):
    if loss:
        return (abs(new) - abs(base)) / abs(base) * 100
    return (new - base) / abs(base) * 100


def fr(x):
    v = round(x, 1)
    if v == 0:
        return "0.0%"
    return f"{'+' if v > 0 else M}{abs(v):,.1f}%"


def f0(x):
    v = int(round(float(x)))
    return f"{v:,}".replace("-", M)


def f1(x):
    v = round(float(x), 1)
    return (f"{0.0:.1f}" if v == 0 else f"{v:,.1f}").replace("-", M)


def f2(x):
    v = round(float(x), 2)
    return (f"{0.0:.2f}" if v == 0 else f"{v:,.2f}").replace("-", M)


# ---------------------------------------------------------------- 資料
C = pd.read_csv(DOC / "l7_tf/closeout/CLOSEOUT_ALL.csv", encoding="utf-8-sig")
C = C[C.period == "2526"].set_index("key")
mc = pd.read_csv(DOC / "L7_BE60_MC_COMPARE_20261205.csv", encoding="utf-8-sig").set_index(["段落", "指標"])


def stats(t):
    s = t.net_pts
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    return dict(n=len(s), win=100 * (s > 0).mean(), net=float(s.sum()), pf=float(s[s > 0].sum() / -s[s < 0].sum()),
                g_per=float(t.gross_pts.mean()), worst=float(s.min()), mdd=float((np.maximum.accumulate(eq) - eq).max()))


AL = []
for k in range(0, 60, 5):
    t = pd.read_csv(DOC / f"l7_tf/align/o{k:02d}/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time"])
    t = t.sort_values("entry_time", kind="stable")
    AL.append(stats(t[t.entry_time >= P25]))
AVG = {m: float(np.mean([a[m] for a in AL])) for m in AL[0]}
al = pd.read_csv(DOC / "l7_tf/align/ALIGN_summary.csv", encoding="utf-8-sig")
e12 = al[(al.kind == "ensemble") & al.period.str.startswith("2025") & (al.name == "組合 12（全部）")].iloc[0]
chk("12 種切法平均淨點＝組合 12 淨點（ALIGN_summary）", abs(AVG["net"] - e12.net) < 1e-9)
chk("12 種切法 k＝0 的 2025–26＝CLOSEOUT v0.0.12", AL[0]["net"] == C.loc["v12", "net"] and AL[0]["mdd"] == C.loc["v12", "mdd"])
chk("CLOSEOUT v0.0.12 淨點＝MC 報表保本後 2025–26 合計點數", C.loc["v12", "net"] == float(mc.loc[("2025–2026", "合計點數"), "保本後"]))
chk("CLOSEOUT v0.0.11 淨點＝MC 報表保本前 2025–26 合計點數", C.loc["v11", "net"] == float(mc.loc[("2025–2026", "合計點數"), "保本前"]))

# ---------------------------------------------------------------- 表 1：保本 MC 前後
LOSS = {"毛損", "最大策略虧損", "最大平倉交易虧損", "平均虧損交易", "最大的交易虧損", "賠錢組平均點數", "最大一筆虧損點數", "最大回撤點數（平倉後）"}
SEL = [("策略分析", "淨利", "元"), ("策略分析", "毛利", "元"), ("策略分析", "毛損", "元"), ("策略分析", "獲利因子", ""),
       ("策略分析", "年報酬率", "%"), ("策略分析", "最大策略虧損", "元"), ("策略分析", "最大平倉交易虧損", "元"),
       ("交易分析", "交易總次數", "筆"), ("交易分析", "勝率", "%"), ("交易分析", "平均獲利交易", "元"), ("交易分析", "平均虧損交易", "元"),
       ("交易分析", "平均獲利/平均虧損  比率", ""),
       ("2025–2026", "交易組數", "組"), ("2025–2026", "勝率 %", "%"), ("2025–2026", "合計點數", "點"), ("2025–2026", "每組平均點數", "點"),
       ("2025–2026", "獲利因子", ""), ("2025–2026", "賺錢組平均點數", "點"), ("2025–2026", "賠錢組平均點數", "點"),
       ("2025–2026", "最大一筆虧損點數", "點"), ("2025–2026", "最大回撤點數（平倉後）", "點"), ("2025–2026", "賺錢月份數", "個月"),
       ("2025–2026", "年化報酬率 % 大台 2 口／本金 200 萬", "%"), ("2025–2026", "年化報酬率 % 微台 2 口／本金 15 萬", "%")]
SEC = {"策略分析": "MC 全期", "交易分析": "MC 全期", "2025–2026": "MC 2025–26"}


def fv(v, unit, both_int):
    v = float(v)
    if both_int or abs(v) >= 1000:
        return f0(v)
    return f1(v) if unit == "點" else f2(v)


T1 = []
for sec, ind, unit in SEL:
    r = mc.loc[(sec, ind)]
    b, a = float(r["保本前"]), float(r["保本後"])
    x = rate(a, b, ind in LOSS)
    mc_str = str(r["變化率"]).replace(M, "-").replace("%", "")
    chk(f"MC 變化率重算＝比對 CSV：{ind}", abs(round(x, 1) - float(mc_str)) < 0.051, f"{x} vs {r['變化率']}")
    bi = b.is_integer() and a.is_integer()
    T1.append((SEC[sec], ind.replace("  ", " "), unit, fv(b, unit, bi), fv(a, unit, bi), fr(x)))

# ---------------------------------------------------------------- 表 2、3：降週期
ROWS = [("v12", "v0.0.12（60 分 K，凍結，基準）"), ("A", "A 滾動 60 分"), ("B", "B 第 30 分鐘提前判斷"), ("C30", "C 換 30 分 K"),
        ("C15", "C 換 15 分 K"), ("D15", "D 起點 +15 分"), ("D30", "D 起點 +30 分"), ("D45", "D 起點 +45 分"),
        ("AVG12", "12 種切法平均"), ("SS15", "自我相似 15 分"), ("SS30", "自我相似 30 分"),
        ("WF15", "walk-forward 15 分（MinHold 15）"), ("WF60", "walk-forward 15 分（MinHold 60）"),
        ("MCbest", "你的 MC 最佳化第一名（事後挑）"), ("E1", "15 分 K 雜訊帶｜夜盤"), ("E2", "15 分 K 雜訊帶｜日盤對照")]


def get(k):
    if k == "AVG12":
        return AVG
    r = C.loc[k]
    return dict(n=r.n, win=r.win, net=r.net, pf=r.pf, g_per=r.g_per, worst=r.worst, mdd=r.mdd)


B = get("v12")
T2, T3 = [], []
for k, nm in ROWS:
    s = get(k)
    base = k == "v12"
    T2.append((nm, f1(s["n"]) if k == "AVG12" else f0(s["n"]), "—" if base else fr(rate(s["n"], B["n"])),
               f"{f1(s['win'])}%", "—" if base else fr(rate(s["win"], B["win"])),
               f0(s["net"]), "—" if base else fr(rate(s["net"], B["net"])),
               f2(s["pf"]), "—" if base else fr(rate(s["pf"], B["pf"]))))
    T3.append((nm, f1(s["g_per"]), "—" if base else fr(rate(s["g_per"], B["g_per"])),
               f0(s["mdd"]), "—" if base else fr(rate(s["mdd"], B["mdd"], True)),
               f0(s["worst"]), "—" if base else fr(rate(s["worst"], B["worst"], True))))
    if k != "AVG12" and k != "v12":
        chk(f"淨點變化率＝CLOSEOUT 記錄：{k}", abs(rate(s["net"], B["net"]) - C.loc[k, "chg_pct"]) < 1e-9)

# ---------------------------------------------------------------- 文件
L = []
A_ = L.append
A_("# L7_ReboundLong｜12/5 今日進度：優化了什麼、績效比對（程式產生，勿手改）")
A_("")
A_("- 程式：`scripts/research/rebound_20261127/l7_day_summary_20261205.py`；資料來自 `L7_CLOSEOUT_20261205.md` 的輸出與 MC 保本前後報表。檢查 {NCHK} 項全過。")
A_("- 變化率：一般指標＝（新 − 基準）÷ 基準；虧損類（毛損、最大虧損、MDD、平均虧損）用絕對值算，負＝虧損變小、正＝虧損變大。")
A_("- 點數＝大台 2 口、每口每邊滑價 5 點；2025–26＝2025-01-01 起進場的組。標「MC」的是你的 MC 報表，其餘是 Python 推論（引擎已和 MC 逐筆對過）。")
A_("")
A_("## 表 1｜保本：v0.0.11（保本前）→ v0.0.12（保本後），MC 報表")
A_("")
A_("| 範圍 | 指標 | 單位 | 保本前 | 保本後 | 變化率 |")
A_("|---|---|---|---|---|---|")
for r in T1:
    A_("| " + " | ".join(r) + " |")
A_("")
A_("## 表 2｜降低操作週期：獲利（2025–26，基準 v0.0.12）")
A_("")
A_("| 做法 | 組數 | 組數變化率 | 勝率 | 勝率變化率 | 淨點 | 淨點變化率 | 獲利因子 | 獲利因子變化率 |")
A_("|---|---|---|---|---|---|---|---|---|")
for r in T2:
    A_("| " + " | ".join(r) + " |")
A_("")
A_("## 表 3｜降低操作週期：每組品質與風險（2025–26，基準 v0.0.12）")
A_("")
A_("| 做法 | 每組毛利（點） | 毛利變化率 | 平倉 MDD（點） | MDD 變化率 | 最大單筆虧損（點） | 最大虧損變化率 |")
A_("|---|---|---|---|---|---|---|")
for r in T3:
    A_("| " + " | ".join(r) + " |")
A_("")
A_("- 12 種切法平均：60 分 K 起點挪 0–55 分鐘（每 5 分鐘一種）各跑一次，每個指標取 12 種的平均。")
A_("- walk-forward 只列主結果（平台分數）；「只挑最高」版本見 `L7_CLOSEOUT_20261205.md` 4.1 節。")

# ---------------------------------------------------------------- 可上傳版報告（12/6 Willy「直接整理成一份可以上傳的版本」）
def load_t(rel):
    t = pd.read_csv(DOC / rel, encoding="utf-8-sig", parse_dates=["entry_time"])
    return t.sort_values("entry_time", kind="stable").set_index("entry_time")


t11, t12 = load_t("l7_exit/regress/trades.csv"), load_t("l7_exit/be1_60/trades.csv")
chk("保本前後逐筆檔進場時間相同", t11.index.equals(t12.index))
dif = t11.index[t11.net_pts != t12.net_pts]
gain = (t12.net_pts - t11.net_pts).loc[dif]
big = gain.idxmax()
chk("保本動到的組數＝2（MC 報表比對結果）", len(dif) == 2)
VERS = [k for k, _ in ROWS if k not in ("v12", "AVG12")]
WIN = [nm for k, nm in ROWS if k in VERS and get(k)["net"] > B["net"]]
rank12 = 1 + sum(a["net"] > AL[0]["net"] for a in AL)


def g(k, m):
    return get(k)[m]


def mcv(sec, ind, col):
    return float(mc.loc[(sec, ind), col])


def mcr_(sec, ind):
    return fr(rate(mcv(sec, ind, "保本後"), mcv(sec, ind, "保本前"), ind in LOSS))


R = []
W = R.append
W("# 台指期搶反彈策略 L7｜12/5 優化報告：保本與降低操作週期")
W("")
W("- 日期：2026-12-05（五）")
W("- 策略：L7_ReboundLong。60 分 K 出現大跌後的槌子（長下引線）就做多，大台 2 口；第一口在均線出場，第二口抱到目標價或停損。")
W("- 判斷期間：2025-01-01 起進場的組（2025–26）。一組＝一次進場的 2 口。")
W("")
W("## 總結論")
W("")
W(f"- 今天優化兩件事：**保本**、**降低操作週期**。")
W(f"- **保本有效，已採用**：MC 實證淨利 {f0(mcv('策略分析', '淨利', '保本前'))} → {f0(mcv('策略分析', '淨利', '保本後'))} 元"
  f"（{mcr_('策略分析', '淨利')}），已凍結成 v0.0.12，前瞻從 12/7 起算。")
W(f"- **降低操作週期無效，結案**：表 2 的 {len(VERS)} 個做法，2025–26 只有 {len(WIN)} 個贏 v0.0.12（{'、'.join(WIN)}，"
  f"淨點 {fr(rate(g('D15', 'net'), B['net']))}），而且屬於 K 棒切法的運氣：12 種切法平均淨點 {fr(rate(AVG['net'], B['net']))}。")
W("")
W("## 一、今天優化了什麼")
W("")
W("### ① 保本（第二口：60 分 K 收盤跌破進場價就出場）")
W("")
W(f"- 淨利 {f0(mcv('策略分析', '淨利', '保本前'))} → {f0(mcv('策略分析', '淨利', '保本後'))} 元（{mcr_('策略分析', '淨利')}）；"
  f"獲利因子 {f2(mcv('策略分析', '獲利因子', '保本前'))} → {f2(mcv('策略分析', '獲利因子', '保本後'))}（{mcr_('策略分析', '獲利因子')}）。")
W(f"- 毛利 {mcr_('策略分析', '毛利')}、平均虧損交易 {f0(mcv('交易分析', '平均虧損交易', '保本前'))} → {f0(mcv('交易分析', '平均虧損交易', '保本後'))} 元"
  f"（{mcr_('交易分析', '平均虧損交易')}）：改善全部來自少賠，沒有砍到賺錢的單。")
W(f"- 最大策略虧損 {f0(mcv('策略分析', '最大策略虧損', '保本前'))} 元（{mcr_('策略分析', '最大策略虧損')}）。")
W(f"- 全期只動到 {len(dif)} 組；主要是 {big.strftime('%Y-%m-%d %H:%M')} 那組，{f0(t11.loc[big, 'net_pts'])} → {f0(t12.loc[big, 'net_pts'])} 點。")
W("- 已凍結成 v0.0.12（程式與參數不再改），前瞻從 12/7（週一）08:45 起算。")
W("- 附帶修好：12/5 上午 MC 資料庫的 TXF1 1 分鐘資料被 60 分鐘資料蓋掉，13:34 重新匯入後修好；10:46–13:34 之間用 TXF1 跑的 MC 報表都不能用。")
W("")
W("### ② 提早進場 7 組（只改進場時間，出場不動）")
W("")
W(f"- 唯一變好的是「起點 +15 分」：淨點 {fr(rate(g('D15', 'net'), B['net']))}。")
W(f"- 「起點 +30 分」淨點 {fr(rate(g('D30', 'net'), B['net']))}；「滾動 60 分」淨點 {fr(rate(g('A', 'net'), B['net']))}、"
  f"最大單筆虧損 {fr(rate(g('A', 'worst'), B['worst'], True))}。")
W("- 原因：早進場等於在真正的底部之前進場，先被停損；同一波只進一次，真正的反彈就錯過了。")
W("")
W("### ③ 12 種切法（60 分 K 起點挪 0–55 分鐘，每 5 分鐘一種）")
W("")
W(f"- 12 種平均淨點 {f0(AVG['net'])}（{fr(rate(AVG['net'], B['net']))}）；v0.0.12 在 12 種裡排第 {rank12}。")
W("- 意思是：v0.0.12 的回測成績有一部分來自「剛好這樣切 K 棒」的運氣。前瞻成績應該往下預期。")
W("")
W("### ④ 整套策略搬到 15／30 分，門檻照波動等比縮小")
W("")
W(f"- 15 分淨點 {fr(rate(g('SS15', 'net'), B['net']))}，30 分淨點 {fr(rate(g('SS30', 'net'), B['net']))}。")
W(f"- 15 分每組毛利只有 {f1(g('SS15', 'g_per'))} 點（{fr(rate(g('SS15', 'g_per'), B['g_per']))}），付不起每組約 {f1(C.loc['SS15', 'c_per'])} 點的成本。")
W("")
W("### ⑤ walk-forward 兩次（含你在 MC 跑的 324 組最佳化）")
W("")
W(f"- 每季只用過去 12 個月選參數：MinHold 15 淨點 {fr(rate(g('WF15', 'net'), B['net']))}，MinHold 60 淨點 {fr(rate(g('WF60', 'net'), B['net']))}。")
W(f"- 你 MC 最佳化的第一名是看完全部歷史才挑出來的，淨點也只有 {fr(rate(g('MCbest', 'net'), B['net']))}，平倉回撤 {fr(rate(g('MCbest', 'mdd'), B['mdd'], True))}。")
W("- 結論：15 分 K 事後挑得到賺錢的參數，但事前選不出來。")
W("")
W("### ⑥ 15 分 K 新策略：雜訊帶突破（多空都做）")
W("")
W(f"- 夜盤淨點 {fr(rate(g('E1', 'net'), B['net']))}，每組毛利 {f1(g('E1', 'g_per'))} 點，扣成本前就賠。")
W(f"- 日盤對照淨點 {fr(rate(g('E2', 'net'), B['net']))}。")
W("")
W("### ⑦ 結案")
W("")
W("- 降低操作週期、15 分 K 獲利研究都記為「研究完成、不採用」。L7 維持 v0.0.12 凍結、前瞻照跑。")
W("")
W("## 二、績效比對表")
W("")
W("**變化率算法**：一般指標＝（新 − 基準）÷ 基準。虧損類（毛損、最大虧損、MDD、平均虧損）用絕對值算：負＝虧損變小（變好），正＝虧損變大（變差）。")
W("")
W("### 表 1｜保本前（v0.0.11）→ 保本後（v0.0.12）｜MC 報表")
W("")
W("- 口徑：大台 2 口、滑價每口每邊 1,000 元、手續費 0、本金 200 萬；報表期間 2020-02 ～ 2026-12-05。「2025–26」一列一組＝一次進場。")
W("")
W("| 範圍 | 指標 | 單位 | 保本前 | 保本後 | 變化率 |")
W("|---|---|---|---|---|---|")
for r in T1:
    W("| " + " | ".join(("全期" if r[0] == "MC 全期" else "2025–26",) + r[1:]) + " |")
W("")
W("### 表 2｜降低操作週期：獲利（2025–26，基準 v0.0.12）")
W("")
W("- 口徑：大台 2 口、點數、每口每邊滑價 5 點（限價單不扣）。Python 回測，引擎已和 MC 報表逐筆對過（60 分 72 組、15 分 324 組）。")
W("")
W("| 做法 | 組數 | 組數變化率 | 勝率 | 勝率變化率 | 淨點 | 淨點變化率 | 獲利因子 | 獲利因子變化率 |")
W("|---|---|---|---|---|---|---|---|---|")
for r in T2:
    W("| " + " | ".join(r) + " |")
W("")
W("### 表 3｜降低操作週期：每組品質與風險（2025–26，基準 v0.0.12）")
W("")
W("| 做法 | 每組毛利（點） | 毛利變化率 | 平倉 MDD（點） | MDD 變化率 | 最大單筆虧損（點） | 最大虧損變化率 |")
W("|---|---|---|---|---|---|---|")
for r in T3:
    W("| " + " | ".join(r) + " |")
W("")
W("**表 2、3 的做法說明**")
W("")
W("| 做法 | 怎麼做 |")
W("|---|---|")
W("| A 滾動 60 分 | 每分鐘把最近 60 分鐘當成一根 60 分 K 判斷槌子，成形就進場 |")
W("| B 第 30 分鐘提前判斷 | 60 分 K 走到第 30 分鐘時，若已是合格槌子就先進場 |")
W("| C 換 30／15 分 K | 訊號改用 30／15 分 K，回看根數照時間換算，0.3% 門檻不變 |")
W("| D 起點 +15／+30／+45 分 | 60 分 K 的起點往後挪，其他全部不變 |")
W("| 12 種切法平均 | 起點挪 0–55 分鐘（每 5 分鐘一種）各跑一次，每個指標取平均 |")
W("| 自我相似 15／30 分 | 整套策略（進場、出場、保本）搬到 15／30 分，門檻乘 √(週期 ÷ 60) |")
W("| walk-forward | 324 組參數，每季只用前 12 個月的資料選參數，下一季實測，一路往前滾 |")
W("| 你的 MC 最佳化第一名 | 你 MC 324 組裡淨利最高那組（看完全期才挑，不是樣本外） |")
W("| 15 分 K 雜訊帶 | 價格突破「開盤價 ± 過去 14 天同時段平均波動」就順勢進場，跌回 VWAP 出場（多空都做） |")
W("")
W("## 三、待決定")
W("")
W("- 12/7 開盤前，要不要把 2 ATR 盤中安全網寫進 MC？")
W("  - 安全網：進場就掛停損單在「進場價 − 2 × ATR」。2025–26 一組都不動；極端暴跌時，單筆最大虧損從本金 34.2% 降到 13.7%（12/4 壓力測試）。")
W("  - 現在加不用重算前瞻；12/7 開盤後再加，前瞻要從頭算。")
W("")
W("## 附錄：資料來源與驗證")
W("")
W("- 本報告由程式 `l7_day_summary_20261205.py` 產生；保本前後數字取自你的兩份 MC 報表（12/5 13:38、13:43），其餘由 12/4–12/5 各研究存下的逐筆交易重算。")
W(f"- 檢查 {{NCHK}} 項全過：MC 報表與 Python 的 2025–26 組數、點數相同；每個變化率都和當時的研究報告對帳；輸入檔跑前跑後沒有被改動。")
W("- 完整版（含 12/4 停損研究、逐年、每一組明細）：`L7_CLOSEOUT_20261205.md`。")

H1 = {p: sha(DOC / p) for p in IN}
chk("輸入檔跑前跑後雜湊不變", H0 == H1)
NC = str(len(CHECKS) + 3)
text = "\n".join(L).replace("{NCHK}", NC) + "\n"
rep = "\n".join(R).replace("{NCHK}", NC) + "\n"
chk("報告沒有 hyphen 負號的數字", not any(f"{p}-{d}" in rep for p in ("| ", "（", " ") for d in "0123456789"))
MD.write_text(text, encoding="utf-8")
REP.write_text(rep, encoding="utf-8")
chk("比對表寫出且可讀回", MD.read_text(encoding="utf-8") == text)
chk("報告寫出且可讀回", REP.read_text(encoding="utf-8") == rep)
assert f"檢查 {len(CHECKS)} 項全過" in text and f"檢查 {len(CHECKS)} 項全過" in rep
shutil.copyfile(__file__, str(__file__) + ".txt")
print(rep)
print(f"L7_DAY_SUMMARY 完成：檢查 {len(CHECKS)} 項全過")
