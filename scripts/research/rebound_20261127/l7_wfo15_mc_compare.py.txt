"""L7 自我相似 15 分：Willy 12/5 MC 最佳化報表（324 組）對 Python，並做 MC 地形的高原分析。
MC 報表：docs/research/rebound_20261127/mc_reports/20261205_1649_wfo15_grid324_optimization.csv（Downloads 原檔逐位元組複製）。
發現：MC 最佳化時 MinHoldToFlat＝60（預設值），不是 walk-forward 用的 15；Python 用 60 重跑 4 組對帳。
執行（約 1 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_wfo15_mc_compare.py"
預期最後一行：L7_WFO15_MC_COMPARE 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/L7_WFO15_MC_COMPARE_DATA_20261205.md、l7_tf/wfo15/MC_landscape_plateau.csv
"""
import hashlib
import itertools
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
OUT = DOC / "l7_tf/wfo15"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
ENGINE = HERE / "l7_tf_ref.py"
MC = DOC / "mc_reports/20261205_1649_wfo15_grid324_optimization.csv"
SHA = {RAW: "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a",
       ENGINE: "6bb4e2d104d4f910f7d61d45916bd786b425af69271297534ef7a6597c065de7",
       MC: "117ab6d0dccc38c129a7e810c7b253838c659f668974eec5f52f9f84aae7a2e7"}
BASE = dict(KeyMode=0, VolMode=3, VolLen=10, WickMult=1.0, UpperMaxRatio=1.0, WaveLen=5, TrendLen=40, TrendShift=7,
            TrendMode=4, MoveBar=9999, BEMode=1, BECheck=3, BEProfit=1, BlockMinutes=15, SigMode=0, MinHoldToFlat=60)
KEYS = ["MinWickPct", "FadeDropPct", "VolMult", "MALen", "TargetLen"]
VALS = [[0.15, 0.2, 0.25, 0.3], [0.15, 0.3, 0.45], [1.25, 1.75, 2.25], [5, 15, 25], [5, 15, 25]]
DIAG = {"c000": (0.15, 0.15, 1.25, 5, 5), "c305": (0.3, 0.45, 1.25, 25, 25),
        "c302": (0.3, 0.45, 1.25, 15, 25), "c251": (0.3, 0.15, 1.25, 25, 25)}
V12_MC_NET, V12_MC_DD = 2_034_400, 464_400          # HAMMER_V012_FREEZE_20261205.md（MC 報表 20261205_1453）
V12_MC_GROUPS = 72
P20 = pd.Timestamp("2020-01-01")
WARM = pd.Timestamp("2020-01-30 16:01")
OK = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


def pct(new, old):
    return "—" if old == 0 else f"（{(new - old) / abs(old) * 100:+.1f}%）".replace("-", "−")


def f0(x):
    return "—" if isinstance(x, float) and math.isnan(x) else f"{x:,.0f}".replace("-", "−")


for p, h in SHA.items():
    check(f"開始：{p.name} 雜湊", sha(p) == h, h[:8])

mc = pd.read_csv(MC)
mc.columns = [c.replace(" (Hammer_Long_v0.0.12)", "") for c in mc.columns]
for k in KEYS:
    mc[k] = mc[k].round(4)
grid = set(itertools.product(*VALS))
check("MC 報表 324 列＝格子 324 組，一組不缺、不重複",
      len(mc) == 324 and set(map(tuple, mc[KEYS].to_numpy().tolist())) == grid)

# ---- Python 用 MinHoldToFlat 60 重跑 4 組 ----
procs = {}
for c, v in DIAG.items():
    kv = {**BASE, **dict(zip(KEYS, v))}
    procs[c] = subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW), *[f"{k}={x}" for k, x in kv.items()],
                                 f"tag=wfo15/diag/h60_{c}"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
for c, pr in procs.items():
    so, se = pr.communicate()
    so = so.decode("utf-8", "replace")
    check(f"{c} MinHoldToFlat 60 正常結束", pr.returncode == 0 and so.count("持倉不為零：0 次") == 3 and "全部停損出場都出清：通過" in so,
          se.decode("utf-8", "replace")[-300:])

T = {}
rows = []
for c, v in DIAG.items():
    t = pd.read_csv(OUT / f"diag/h60_{c}/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
    T[c] = t
    r = mc[(mc[KEYS] == pd.Series(dict(zip(KEYS, v)))).all(axis=1)].iloc[0]
    u = t[t.entry_time >= P20]
    legs = int((u.exits.str.count(r"\+") + 1).sum())
    jan = t[(t.entry_time >= P20) & (t.entry_time < pd.Timestamp("2020-02-01"))]
    rows.append(dict(combo=c, params="／".join(str(x) for x in v), mc_net=float(r["Net Profit"]), py_net=float(u.net_pts.sum() * 200),
                     mc_trades=int(r["Total Trades"]), py_legs=legs, py_groups=len(u),
                     jan_legs=int((jan.exits.str.count(r"\+") + 1).sum()), jan_net=float(jan.net_pts.sum() * 200)))
D = pd.DataFrame(rows)
for r in D.itertuples():
    if r.combo != "c000":
        check(f"{r.combo}（{r.params}）：MC 淨利＝Python×200、MC 交易筆數＝Python 出場筆數（MinHoldToFlat 60）",
              r.mc_net == r.py_net and r.mc_trades == r.py_legs, f"MC {r.mc_net:,.0f}／{r.mc_trades}；Python {r.py_net:,.0f}／{r.py_legs}")
c0 = D[D.combo == "c000"].iloc[0]
print(f"c000 差異：MC {c0.mc_net:,.0f}／{c0.mc_trades} 筆；Python {c0.py_net:,.0f}／{c0.py_legs} 筆；Python 2020/1 月 {c0.jan_legs} 筆 {c0.jan_net:,.0f}")

# ---- MC 地形：高原分數（自己＋各參數前後一格鄰居平均）----
SHAPE = tuple(len(v) for v in VALS)
idx = {tuple(row): i for i, row in enumerate(mc[KEYS].to_numpy().tolist())}
net = mc["Net Profit"].to_numpy(float)
plat = []
for row in mc[KEYS].to_numpy().tolist():
    pos = [VALS[a].index(row[a]) for a in range(5)]
    nb = [net[idx[tuple(row)]]]
    for a in range(5):
        for d in (-1, 1):
            j = pos[a] + d
            if 0 <= j < SHAPE[a]:
                q = list(row)
                q[a] = VALS[a][j]
                nb.append(net[idx[tuple(q)]])
    plat.append(dict(plateau=float(np.mean(nb)), nb_min=float(np.min(nb[1:])), nb_pos=int(sum(x > 0 for x in nb[1:])), nb_n=len(nb) - 1))
mc = pd.concat([mc, pd.DataFrame(plat)], axis=1)
mc["dd_ratio"] = mc["Net Profit"] / -mc["Max Intraday Drawdown"]
mc["net"], mc["dd"], mc["pf"], mc["ntr"] = mc["Net Profit"], -mc["Max Intraday Drawdown"], mc["Profit Factor"], mc["Total Trades"]
mc.to_csv(OUT / "MC_landscape_plateau.csv", index=False, encoding="utf-8-sig")

md = ["# L7 自我相似 15 分｜Willy MC 最佳化報表對帳與高原分析（程式產生，勿手改；2026-12-05）", "",
      "- 程式：`scripts/research/rebound_20261127/l7_wfo15_mc_compare.py`。",
      "- MC 報表：`mc_reports/20261205_1649_wfo15_grid324_optimization.csv`（Willy 12/5 16:49 匯出，324 組＝第 8 節格子）。",
      "- 重要：MC 最佳化時 MinHoldToFlat＝60（預設），walk-forward 用的是 15。Python 改用 60 重跑後，下面 3 組和 MC 一元不差。", "",
      "## 1. 對帳（MinHoldToFlat 60）", "",
      "| 組 | 參數（MinWickPct／FadeDropPct／VolMult／MALen／TargetLen） | MC 淨利 | Python 淨利 | MC 筆數 | Python 出場筆數 | 結果 |",
      "|---|---|---|---|---|---|---|"]
for r in D.itertuples():
    same = r.mc_net == r.py_net and r.mc_trades == r.py_legs
    md.append(f"| {r.combo} | {r.params} | {f0(r.mc_net)} | {f0(r.py_net)} | {r.mc_trades} | {r.py_legs} | "
              f"{'相同' if same else f'差 {f0(r.mc_net - r.py_net)} 元、{f0(float(r.mc_trades - r.py_legs))} 筆（Python 2020/1 月有 {r.jan_legs} 筆、{f0(r.jan_net)} 元，推論是 MC 暖機；要 MC 交易明細才能逐筆確認）'} |")

pos = int((mc["Net Profit"] > 0).sum())
best = mc.sort_values("Net Profit", ascending=False, kind="stable").iloc[0]
md += ["", "## 2. MC 地形（2020 起全期；MinHoldToFlat 60）", "",
       f"- 淨利 > 0 的組：{pos}／324；中位數 {f0(float(mc['Net Profit'].median()))} 元；最好 {f0(float(best['Net Profit']))} 元；最差 {f0(float(mc['Net Profit'].min()))} 元。",
       f"- 最好一組和 v0.0.12（MC 2,034,400 元、盤中最大策略虧損 464,400 元）比：淨利 {pct(float(best['Net Profit']), V12_MC_NET)}；"
       f"盤中最大回撤 {f0(float(-best['Max Intraday Drawdown']))} 元 {pct(float(-best['Max Intraday Drawdown']), V12_MC_DD)}。", "",
       "### 各參數值的中位數淨利（其他 4 個參數全部平均掉）", "", "| 參數 | 值：中位數淨利（元） |", "|---|---|"]
for a, k in enumerate(KEYS):
    md.append(f"| {k} | " + "；".join(f"{v}：{f0(float(mc[mc[k] == v]['Net Profit'].median()))}" for v in VALS[a]) + " |")
md += ["", "### 淨利前 10 名，和高原分數（自己＋各參數前後一格鄰居的平均）", "",
       "| 淨利排名 | MinWickPct | FadeDropPct | VolMult | MALen | TargetLen | MC 淨利 | 盤中最大回撤 | 淨利÷回撤 | 獲利因子 | 筆數 | 高原分數 | 鄰居賺錢 | 最差鄰居 |",
       "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
mc["rank"] = mc["Net Profit"].rank(ascending=False, method="first").astype(int)
mc["prank"] = mc["plateau"].rank(ascending=False, method="first").astype(int)
for r in mc.sort_values("Net Profit", ascending=False, kind="stable").head(10).itertuples():
    md.append(f"| {r.rank} | {r.MinWickPct} | {r.FadeDropPct} | {r.VolMult} | {int(r.MALen)} | {int(r.TargetLen)} | {f0(r.net)} | "
              f"{f0(r.dd)} | {r.dd_ratio:.2f} | {r.pf:.2f} | {int(r.ntr)} | {f0(r.plateau)}（第 {r.prank}） | {r.nb_pos}／{r.nb_n} | {f0(r.nb_min)} |")
md += ["", "### 高原分數前 5 名", "", "| 高原排名 | 參數 | 高原分數 | 自己淨利（第幾名） | 鄰居賺錢 | 最差鄰居 |", "|---|---|---|---|---|---|"]
for r in mc.sort_values("plateau", ascending=False, kind="stable").head(5).itertuples():
    md.append(f"| {r.prank} | {r.MinWickPct}／{r.FadeDropPct}／{r.VolMult}／{int(r.MALen)}／{int(r.TargetLen)} | {f0(r.plateau)} | "
              f"{f0(r.net)}（第 {r.rank}） | {r.nb_pos}／{r.nb_n} | {f0(r.nb_min)} |")

# ---- 逐年（Python＝MC 的 3 組＋v0.0.12）----
V12 = pd.read_csv(DOC / "l7_tf/selfsim/reg60/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time"])
V12 = V12[(V12.entry_time >= P20) & (V12.entry_time != WARM)]
check("v0.0.12 2020 起扣暖機單＝MC 72 組、淨利 2,034,400 元", len(V12) == V12_MC_GROUPS and V12.net_pts.sum() * 200 == V12_MC_NET,
      f"{len(V12)} 組、{V12.net_pts.sum() * 200:,.0f} 元")
md += ["", "## 3. 逐年淨利（元；15 分 3 組 Python＝MC 一元不差，所以逐年可信度等同 MC 全期）", "",
       "| 年 | v0.0.12（60 分） | c305 0.3／0.45／1.25／25／25 | c302 0.3／0.45／1.25／15／25 | c251 0.3／0.15／1.25／25／25 |", "|---|---|---|---|---|"]
yrs = {}
for y in range(2020, 2027):
    cells = [V12[V12.entry_time.dt.year == y].net_pts.sum() * 200] + \
            [T[c][(T[c].entry_time >= P20) & (T[c].entry_time.dt.year == y)].net_pts.sum() * 200 for c in ("c305", "c302", "c251")]
    yrs[y] = cells
    md.append(f"| {y} | " + " | ".join(f0(float(x)) for x in cells) + " |")
tot = [sum(yrs[y][i] for y in yrs) for i in range(4)]
md.append("| 合計 | " + " | ".join(f0(float(x)) for x in tot) + " |")
s2024 = [sum(yrs[y][i] for y in range(2020, 2025)) for i in range(4)]
md.append("| 2020–2024 | " + " | ".join(f0(float(x)) for x in s2024) + " |")
md.append("| 2025–2026 | " + " | ".join(f0(float(tot[i] - s2024[i])) for i in range(4)) + " |")

for p, h in SHA.items():
    check(f"結束：{p.name} 雜湊", sha(p) == h, h[:8])
md.insert(4, f"- 檢查 {len(OK)} 項全過。對帳重跑不算新試驗（試驗數維持 1,423）；MC 最佳化本身是 Willy 跑的 324 組，和 Python 第 8 節格子相同，但 MinHoldToFlat 不同，試驗數記 1,423 → 1,747。")
(DOC / "L7_WFO15_MC_COMPARE_DATA_20261205.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"L7_WFO15_MC_COMPARE 完成：檢查 {len(OK)} 項全過")
