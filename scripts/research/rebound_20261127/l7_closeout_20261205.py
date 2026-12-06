"""L7_ReboundLong 12/4–12/5 保本、停損週期、降低操作週期：結案總整理。
Willy 12/5 原話：「結案。同時把問題完整詳細記錄下來。重點要針對今天保本優化，再來降低操作周期的數據表格進行完整統整。」

不跑任何新回測：只讀 12/4–12/5 各研究已存的逐筆檔，用同一套算法重算，
再和當時報告的數字逐一對帳（對不上就停）。

執行（任何資料夾都可以，約 10 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_closeout_20261205.py"
預期最後一行：L7_CLOSEOUT 完成：檢查 N 項全過
輸出：
  docs/research/rebound_20261127/L7_CLOSEOUT_20261205.md（程式產生，勿手改）
  docs/research/rebound_20261127/l7_tf/closeout/CLOSEOUT_ALL.csv、CLOSEOUT_YEARS.csv
"""
import hashlib
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
OUT = DOC / "l7_tf/closeout"
MD = DOC / "L7_CLOSEOUT_20261205.md"
P19, P25, P26 = pd.Timestamp("2019-01-01"), pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-01")
FREEZE_REL = "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
FREEZE_SHA = "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21"
M = "\u2212"  # 負號

CHECKS = []


def chk(name, ok, detail=""):
    assert ok, f"檢查失敗：{name}｜{detail}"
    CHECKS.append(name)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def isnan(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def f0(x):
    if isnan(x):
        return "—"
    v = int(round(float(x)))
    return f"{v:,}".replace("-", M)


def f1(x):
    if isnan(x):
        return "—"
    v = round(float(x), 1)
    return (f"{0.0:.1f}" if v == 0 else f"{v:,.1f}").replace("-", M)


def f2(x):
    if isnan(x):
        return "—"
    if x == math.inf:
        return "∞"
    v = round(float(x), 2)
    return (f"{0.0:.2f}" if v == 0 else f"{v:,.2f}").replace("-", M)


def chg(new, base):
    r = (new - base) / abs(base) * 100
    r = round(r, 1)
    return f"（{'+' if r >= 0 else M}{abs(r):.1f}%）"


def chg_num(new, base):
    return (new - base) / abs(base) * 100


# ---------------------------------------------------------------- 版本清單
# key: (名稱, 逐筆檔, 題目, 基準)
SETS = {
    "v11": ("v0.0.11（沒有保本，60 分 K 收盤停損）", "l7_exit/regress/trades.csv", "base", None),
    "be1_s": ("第二口停在進場價｜盤中碰到就出", "l7_exit/be1_s/trades.csv", "BE", "v11"),
    "be1_c": ("第二口停在進場價｜1 分 K 收盤破就出", "l7_exit/be1_c/trades.csv", "BE", "v11"),
    "be1_60": ("第二口停在進場價｜60 分 K 收盤破就出（採用＝v0.0.12）", "l7_exit/be1_60/trades.csv", "BE", "v11"),
    "beW_s": ("整組不賠｜盤中碰到就出", "l7_exit/beW_s/trades.csv", "BE", "v11"),
    "beW_c": ("整組不賠｜1 分 K 收盤破就出", "l7_exit/beW_c/trades.csv", "BE", "v11"),
    "beW_60": ("整組不賠｜60 分 K 收盤破就出", "l7_exit/beW_60/trades.csv", "BE", "v11"),
    "st_tf1": ("停損線不變｜1 分 K 收盤破就出", "l7_exit/st_tf1/trades.csv", "STOP", "v11"),
    "st_stp": ("停損線不變｜盤中碰到就出", "l7_exit/st_stp/trades.csv", "STOP", "v11"),
    "st_low_tf1": ("停損移到槌子最低點｜1 分 K 收盤破就出", "l7_exit/st_low_tf1/trades.csv", "STOP", "v11"),
    "st_low_stp": ("停損移到槌子最低點｜盤中碰到就出", "l7_exit/st_low_stp/trades.csv", "STOP", "v11"),
    "tf15s": ("停損線不變｜15 分 K 收盤破就出", "l7_stop/tf15/trades.csv", "STOP", "v11"),
    "tf30s": ("停損線不變｜30 分 K 收盤破就出", "l7_stop/tf30/trades.csv", "STOP", "v11"),
    "time1": ("進場 1 小時（第 1 根 60 分 K 收盤）還在成本下就出", "l7_stop/time1/trades.csv", "STOP", "v11"),
    "net20": ("加盤中安全網：進場價 − 2 ATR（保險）", "l7_stop/net20_s5/trades.csv", "STOP", "v11"),
    "v12": ("v0.0.12（60 分 K，凍結）", FREEZE_REL, "base", None),
    "A": ("A 滾動 60 分（每分鐘看最近 60 分鐘）", "l7_tf/A_roll60/trades.csv", "TF_E", "v12"),
    "B": ("B 60 分 K 走到第 30 分鐘先判斷", "l7_tf/B_early30/trades.csv", "TF_E", "v12"),
    "C30": ("C 換 30 分 K（門檻不縮）", "l7_tf/C_30m/trades.csv", "TF_E", "v12"),
    "C15": ("C 換 15 分 K（門檻不縮）", "l7_tf/C_15m/trades.csv", "TF_E", "v12"),
    "D15": ("D 60 分 K 起點 +15 分", "l7_tf/D_off15/trades.csv", "TF_E", "v12"),
    "D30": ("D 60 分 K 起點 +30 分", "l7_tf/D_off30/trades.csv", "TF_E", "v12"),
    "D45": ("D 60 分 K 起點 +45 分", "l7_tf/D_off45/trades.csv", "TF_E", "v12"),
    "SS15": ("自我相似 15 分（門檻照波動縮、出場同週期）", "l7_tf/selfsim/s15/trades.csv", "TF_S", "v12"),
    "SS30": ("自我相似 30 分（門檻照波動縮、出場同週期）", "l7_tf/selfsim/s30/trades.csv", "TF_S", "v12"),
    "WF15": ("walk-forward 15 分｜MinHold 15｜事前選參數（主結果）", "l7_tf/wfo15/WFO15_oos_trades_main.csv", "TF_S", "v12"),
    "WF15r": ("walk-forward 15 分｜MinHold 15｜只挑訓練段最高", "l7_tf/wfo15/WFO15_oos_trades_raw.csv", "TF_S", "v12"),
    "WF60": ("walk-forward 15 分｜MinHold 60｜事前選參數（主結果）", "l7_tf/wfo15_h60/WFO15_oos_trades_main.csv", "TF_S", "v12"),
    "WF60r": ("walk-forward 15 分｜MinHold 60｜只挑訓練段最高", "l7_tf/wfo15_h60/WFO15_oos_trades_raw.csv", "TF_S", "v12"),
    "MCbest": ("你的 MC 最佳化淨利第一 0.3／0.45／1.25／25／25（事後挑）", "l7_tf/wfo15/diag/h60_c305/trades.csv", "TF_S", "v12"),
    "E1": ("15 分 K 雜訊帶突破｜夜盤（新策略，多空都做）", "l7_tf/n15_round1/trades_E1.csv", "TF_N", "v12"),
    "E2": ("15 分 K 雜訊帶突破｜日盤對照（多空都做）", "l7_tf/n15_round1/trades_E2.csv", "TF_N", "v12"),
}
ALIGN = {k: f"l7_tf/align/o{k:02d}/trades.csv" for k in range(0, 60, 5)}
SUMMARIES = ["l7_exit/table_be.csv", "l7_exit/table_stop.csv", "l7_stop/result_summary.csv", "l7_tf/TF7_summary.csv",
             "l7_tf/align/ALIGN_summary.csv", "l7_tf/selfsim/SELFSIM_summary.csv", "l7_tf/wfo15/WFO15_summary.csv",
             "l7_tf/wfo15_h60/WFO15_summary.csv", "l7_tf/n15_round1/summary.csv", "l7_tf/tf15_diag/BUDGET.csv",
             "L7_BE60_MC_COMPARE_20261205.csv", "l7_stop/regress/trades.csv"]
INPUTS = sorted({v[1] for v in SETS.values()} | set(ALIGN.values()) | set(SUMMARIES))

# ---------------------------------------------------------------- 跑前：雜湊
chk("凍結基準逐筆檔雜湊＝凍結紀錄", sha(DOC / FREEZE_REL) == FREEZE_SHA)
H0 = {p: sha(DOC / p) for p in INPUTS}
chk(f"所有輸入檔都在（{len(INPUTS)} 個）", len(H0) == len(INPUTS))


def load(rel):
    t = pd.read_csv(DOC / rel, encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
    return t.sort_values("entry_time", kind="stable").reset_index(drop=True)


def stats(t):
    s = t.net_pts.astype(float)
    n = len(s)
    if n == 0:
        return dict(n=0, win=math.nan, net=0.0, pf=math.nan, g_per=math.nan, c_per=math.nan, worst=math.nan, mdd=0.0, gross=0.0)
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    return dict(n=n, win=100 * (s > 0).mean(), net=float(s.sum()),
                pf=float(s[s > 0].sum() / -s[s < 0].sum()) if (s < 0).any() else math.inf,
                g_per=float(t.gross_pts.mean()), c_per=float((t.gross_pts - t.net_pts).mean()), worst=float(s.min()),
                mdd=float((np.maximum.accumulate(eq) - eq).max()), gross=float(t.gross_pts.sum()))


PERIODS = {"2526": lambda t: t[t.entry_time >= P25], "1824": lambda t: t[t.entry_time < P25],
           "1825": lambda t: t[t.entry_time < P26], "1924": lambda t: t[(t.entry_time >= P19) & (t.entry_time < P25)],
           "all": lambda t: t}
T = {k: load(v[1]) for k, v in SETS.items()}
TA = {k: load(p) for k, p in ALIGN.items()}
S = {k: {p: stats(f(t)) for p, f in PERIODS.items()} for k, t in T.items()}
SA = {k: {p: stats(f(t)) for p, f in PERIODS.items()} for k, t in TA.items()}


def same_trades(a, b, cols=("entry_time", "net_pts")):
    a, b = a[list(cols)].reset_index(drop=True), b[list(cols)].reset_index(drop=True)
    return len(a) == len(b) and a.equals(b)


def moved(key, base, per_from=P25):
    a = T[base].set_index("entry_time").net_pts.rename("a")
    b = T[key].set_index("entry_time").net_pts.rename("b")
    j = pd.concat([a, b], axis=1)
    j = j[j.index >= per_from]
    return int((j.a != j.b).sum())


def top5_keep(key, base):
    a = T[base].set_index("entry_time").net_pts
    a = a[a.index >= P25]
    idx = a.nlargest(5).index
    b = T[key].set_index("entry_time").net_pts
    return float(b.reindex(idx).fillna(0).sum())


# ---------------------------------------------------------------- 對帳：和當時報告的數字相同
chk("12/4 兩份研究的原版相同（l7_exit／l7_stop 的 v0.0.11 逐筆）", same_trades(T["v11"], load("l7_stop/regress/trades.csv")))
chk("保本採用版（be1_60）＝v0.0.12 凍結基準逐筆", same_trades(T["be1_60"], T["v12"], ("entry_time", "net_pts", "exits")))
chk("12 種切法 k＝0＝v0.0.12 逐筆", same_trades(TA[0], T["v12"]))
for k, key in ((15, "D15"), (30, "D30"), (45, "D45")):
    chk(f"12 種切法 k＝{k}＝7 組的 {key} 逐筆", same_trades(TA[k], T[key]))

TAGMAP = {"regress": "v11"}
for rel in ("l7_exit/table_be.csv", "l7_exit/table_stop.csv"):
    tb = pd.read_csv(DOC / rel, encoding="utf-8-sig")
    for r in tb.itertuples(index=False):
        key = TAGMAP.get(r.tag, r.tag)
        s = S[key]
        ok = (s["2526"]["n"] == r.組數 and s["2526"]["net"] == r.淨點 and S[key]["1825"]["net"] == r.參考_2018_2025
              and top5_keep(key, "v11") == r.最賺5組 and s["2526"]["worst"] == r.最大單筆虧損 and moved(key, "v11") == r.動到組數)
        chk(f"{rel} {r.tag}：組數、淨點、2018–25、最賺 5 組、最大虧損、動到組數", ok, str(r))

rs = pd.read_csv(DOC / "l7_stop/result_summary.csv", encoding="utf-8-sig")
for tag, key in (("regress", "v11"), ("net20_s5", "net20"), ("tf15", "tf15s"), ("tf30", "tf30s"), ("time1", "time1")):
    r = rs[rs.tag == tag].iloc[0]
    chk(f"l7_stop/result_summary {tag}：全期組數、淨點", S[key]["all"]["n"] == r.組數 and S[key]["all"]["net"] == r.淨點)

t7 = pd.read_csv(DOC / "l7_tf/TF7_summary.csv", encoding="utf-8-sig")
G7 = {"base": "v12", "A_roll60": "A", "B_early30": "B", "C_30m": "C30", "C_15m": "C15", "D_off15": "D15", "D_off30": "D30", "D_off45": "D45"}
for r in t7.itertuples(index=False):
    s = S[G7[r.group]]["2526" if r.period.startswith("2025") else "1824"]
    ok = s["n"] == r.n and s["net"] == r.net and s["mdd"] == r.mdd and s["worst"] == r.worst and abs(s["pf"] - r.pf) < 1e-9
    chk(f"TF7_summary {r.period} {r.group}：組數、淨點、獲利因子、MDD、最大虧損", ok, str(r))

al = pd.read_csv(DOC / "l7_tf/align/ALIGN_summary.csv", encoding="utf-8-sig")
for r in al[al.kind == "single"].itertuples(index=False):
    k = int(r.name.split("＝")[1])
    s = SA[k]["2526" if r.period.startswith("2025") else "1824"]
    chk(f"ALIGN_summary {r.period} k＝{k}：組數、淨點、MDD", s["n"] == r.n and s["net"] == r.net and s["mdd"] == r.mdd, str(r))
ENS = al[al.kind == "ensemble"].copy()

ss = pd.read_csv(DOC / "l7_tf/selfsim/SELFSIM_summary.csv", encoding="utf-8-sig")
for r in ss.itertuples(index=False):
    key = {60: "v12", 15: "SS15", 30: "SS30"}[int(r.tf)]
    s = S[key]["2526" if r.period.startswith("2025") else "1824"]
    chk(f"SELFSIM_summary {r.period} {r.tf} 分：組數、淨點、毛利、MDD", s["n"] == r.n and s["net"] == r.net and s["gross"] == r.gross and s["mdd"] == r.mdd, str(r))

for rel, rows in (("l7_tf/wfo15/WFO15_summary.csv", {"自我相似 15 分（固定）": "SS15", "walk-forward 15 分（平台分數，主結果）": "WF15",
                                                      "walk-forward 15 分（只挑最高，描述）": "WF15r", "v0.0.12（60 分，固定）": "v12"}),
                  ("l7_tf/wfo15_h60/WFO15_summary.csv", {"walk-forward 15 分（平台分數，主結果）": "WF60", "walk-forward 15 分（只挑最高，描述）": "WF60r",
                                                         "MC 淨利第一 0.3／0.45／1.25／25／25（固定；事後挑，不是樣本外）": "MCbest"})):
    ws = pd.read_csv(DOC / rel, encoding="utf-8-sig")
    for r in ws.itertuples(index=False):
        if r.version not in rows:
            continue
        s = S[rows[r.version]]["2526" if r.period.startswith("2025") else "1924"]
        ok = s["n"] == r.n and s["net"] == r.net and s["mdd"] == r.mdd and abs(s["g_per"] - r.g_per) < 1e-9
        chk(f"{rel} {r.period} {rows[r.version]}：組數、淨點、MDD、每組毛利", ok, str(r))

ns = pd.read_csv(DOC / "l7_tf/n15_round1/summary.csv", encoding="utf-8-sig")
for r in ns[ns.side == "全部"].itertuples(index=False):
    key = "E1" if r.exp.startswith("E1") else "E2"
    s = S[key]["2526" if r.period.startswith("2025") else "1824"]
    ok = s["n"] == r.n and s["net"] == r.net and s["mdd"] == r.mdd and abs(s["g_per"] - r.g_per) < 1e-9
    chk(f"n15 summary {r.period} {key}：組數、淨點、MDD、每組毛利", ok, str(r))

mc = pd.read_csv(DOC / "L7_BE60_MC_COMPARE_20261205.csv", encoding="utf-8-sig")
mcr = mc.set_index(["段落", "指標"])
chk("MC 報表 2025–26 合計點數：保本前＝Python v0.0.11、保本後＝Python v0.0.12",
    float(mcr.loc[("2025–2026", "合計點數"), "保本前"]) == S["v11"]["2526"]["net"]
    and float(mcr.loc[("2025–2026", "合計點數"), "保本後"]) == S["v12"]["2526"]["net"])
chk("MC 報表 2025–26 組數＝Python",
    float(mcr.loc[("2025–2026", "交易組數"), "保本前"]) == S["v11"]["2526"]["n"] == S["v12"]["2526"]["n"])

# ---------------------------------------------------------------- 試驗數帳本（各研究文件記載）
LEDGER = [("12/4", "停損 7 組（安全網 3 種 k、15／30 分 K 收盤停損、1 小時時間停損、組合）", 7, "L7_STOP_CRITERIA_20261204.md"),
          ("12/4", "保本 4 種＋1 分 K 停損 4 種", 8, "L7_EXIT_THREE_20261204.md"),
          ("12/4", "保本補「60 分 K 收盤破就出」2 種", 2, "L7_BE_OPTIONS_20261204.md"),
          ("12/5", "降週期 7 組（A、B、C30、C15、D+15／+30／+45）", 7, "L7_TF_7GROUPS_20261205.md"),
          ("12/5", "切法分散（新切法 8 種＋組合 3 種）", 11, "L7_ALIGN_ENSEMBLE_20261205.md"),
          ("12/5", "自我相似 15／30 分", 2, "L7_SELFSIM_DATA_20261205.md"),
          ("12/5", "walk-forward 324 組（MinHold 15）", 324, "L7_MULTISCALE_LENS_20261205.md 第 8 節"),
          ("12/5", "你的 MC 最佳化 324 組（＝MinHold 60 walk-forward 同一批）", 324, "L7_MULTISCALE_LENS_20261205.md 第 9–10 節"),
          ("12/5", "15 分 K 雜訊帶突破 E1、E2", 2, "L7_TF15_PROFIT_RESEARCH_20261205.md 第 11 節")]
TRIAL0 = 1062
chk("試驗數帳本相加：1,062 → 1,749", TRIAL0 + sum(x[2] for x in LEDGER) == 1749)

# ---------------------------------------------------------------- 匯總 CSV
OUT.mkdir(parents=True, exist_ok=True)
rows = []
for k, (name, rel, fam, base) in SETS.items():
    for p in ("2526", "1824", "all"):
        s = S[k][p]
        rows.append(dict(key=k, name=name, family=fam, base=base or "", period=p, file=rel, **s,
                         chg_pct=chg_num(s["net"], S[base][p]["net"]) if base and p == "2526" else math.nan))
pd.DataFrame(rows).to_csv(OUT / "CLOSEOUT_ALL.csv", index=False, encoding="utf-8-sig")
YEARS = list(range(2018, 2027))
yr = []
for k in SETS:
    g = T[k].groupby(T[k].entry_time.dt.year).net_pts.agg(["sum", "size"])
    for y in YEARS:
        yr.append(dict(key=k, year=y, net=float(g["sum"].get(y, 0.0)), n=int(g["size"].get(y, 0))))
YR = pd.DataFrame(yr)
YR.to_csv(OUT / "CLOSEOUT_YEARS.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 文件
EXZ = {"HM_Target": "目標價", "HM_MAHalf": "均線出一口", "HM_Flat": "收盤前清倉", "HM_CloseStop": "60 分收盤停損",
       "HM_LowBreak": "破槌子低點", "HM_BE60": "保本", "HM_TFStop": "15／30 分收盤停損", "HM_TimeStop": "時間停損",
       "HM_Net": "安全網", "HM_Invalid": "訊號失效"}


def exz(s):
    out = []
    for part in str(s).split("+"):
        nm, _, q = part.rpartition("x")
        out.append(f"{EXZ.get(nm, nm)}×{q}")
    return "＋".join(out)


def ts(x):
    return pd.Timestamp(x).strftime("%Y-%m-%d %H:%M")


s12, s11 = S["v12"]["2526"], S["v11"]["2526"]
TF_KEYS = ["A", "B", "C30", "C15", "D15", "D30", "D45", "SS15", "SS30", "WF15", "WF15r", "WF60", "WF60r", "MCbest", "E1", "E2"]
FAM = [("保本（第二口）", "v11", ["be1_s", "be1_c", "be1_60", "beW_s", "beW_c", "beW_60"],
        "採用 60 分 K 收盤保本 → v0.0.12（MC 實證）"),
       ("停損改快／加防線", "v11", ["st_tf1", "st_stp", "st_low_tf1", "st_low_stp", "tf15s", "tf30s", "time1", "net20"],
        "停損維持 60 分 K 收盤；安全網通過但只是保險，MC 程式暫停"),
       ("降週期：提早進場（換時鐘、換起點、換週期）", "v12", ["A", "B", "C30", "C15", "D15", "D30", "D45"],
        "唯一變好的 +15 分是切法運氣，結案"),
       ("降週期：同一套規則換切法（新的 8 種；+15／+30／+45 已在上一列）", "v12", [f"o{k:02d}" for k in range(5, 60, 5) if k not in (15, 30, 45)],
        "多半是運氣：12 種平均只有 v0.0.12 的一成，結案"),
       ("降週期：整套搬到 15／30 分並調參數", "v12", ["SS15", "SS30", "WF15", "WF15r", "WF60", "WF60r", "MCbest"],
        "事後挑得到賺錢參數、事前選不出來，結案"),
       ("15 分 K 新策略（雜訊帶突破）", "v12", ["E1", "E2"], "夜盤連成本前都賠，結案")]


def s_of(key, p="2526"):
    return SA[int(key[1:])][p] if key.startswith("o") else S[key][p]


def name_of(key):
    return f"起點 +{int(key[1:])} 分" if key.startswith("o") else SETS[key][0]


L = []
A_ = L.append
fam_rows = []
n_var = n_better = 0
better_names = []
for title, base, keys, verdict in FAM:
    b = S[base]["2526"]["net"]
    nets = {k: s_of(k)["net"] for k in keys}
    better = sum(v > b for v in nets.values())
    same = sum(v == b for v in nets.values())
    worse = len(keys) - better - same
    best = max(nets, key=nets.get)
    worst = min(nets, key=nets.get)
    fam_rows.append((title, base, len(keys), better, same, worse, best, nets[best], worst, nets[worst], verdict))
    if base == "v12":
        n_var += len(keys)
        n_better += better
        better_names += [name_of(k) for k in keys if nets[k] > b]
STOP_KEYS = FAM[1][2]
stop_worse = sum(S[k]["2526"]["net"] < s11["net"] for k in STOP_KEYS)
stop_same = ["2 ATR 盤中安全網" if k == "net20" else SETS[k][0] for k in STOP_KEYS if S[k]["2526"]["net"] == s11["net"]]
FWD = (DOC / "l7_v0012_forward/FORWARD_STATUS.md").read_text(encoding="utf-8").splitlines()
FWD_LINE = next(x for x in FWD if x.startswith("**")).strip("*")

A_("# L7_ReboundLong｜保本、停損週期、降低操作週期：結案總整理（2026-12-05）")
A_("")
A_("> 程式產生，勿手改：`scripts/research/rebound_20261127/l7_closeout_20261205.py`。沒有跑新回測，只讀 12/4–12/5 已存的逐筆檔，"
   f"用同一套算法重算，並和當時報告的數字逐一對帳（檢查 {{NCHK}} 項全過）。")
A_("")
A_(f"**總結論：兩天的優化只有「保本」留下來：v0.0.12 的 MC 實證淨利 {f0(float(mcr.loc[('策略分析', '淨利'), '保本前']))} → "
   f"{f0(float(mcr.loc[('策略分析', '淨利'), '保本後']))} 元 {chg(float(mcr.loc[('策略分析', '淨利'), '保本後']), float(mcr.loc[('策略分析', '淨利'), '保本前']))}。"
   f"降低操作週期試了 {n_var} 個版本，2025–26 只有 {n_better} 個贏 v0.0.12（{'、'.join(better_names)}），那是切法運氣；"
   f"停損改快、改位置或加時間停損 {stop_worse} 種全部變差（{'、'.join(stop_same)} 2025–26 不變）。降週期、15 分 K 獲利研究照你的裁決結案，"
   "L7 維持 v0.0.12 凍結、前瞻照跑。**")
A_("")
A_("- Willy 12/5 原話：「結案。同時把問題完整詳細記錄下來。重點要針對今天保本優化，再來降低操作周期的數據表格進行完整統整。」")
A_("- 口徑：一組＝一次進場；大台 2 口；點數；滑價每口每邊 5 點（限價單不扣）。判斷期間＝2025–2026（2025-01-01 起進場的組）；2018–2024 只列參考。")
A_("- 除了標「MC」的數字，全部是 Python 推論。Python 引擎已和 MC 報表逐筆對過：60 分 K（v0.0.11、v0.0.12 各 72 組）、15 分 K（你的 MC 最佳化 324 組）。")
A_("- 變化率＝（新 − 基準）÷ 基準。保本、停損的基準是 v0.0.11；降週期的基準是 v0.0.12。")
A_("")
A_("## 0. 一張表看完（2025–2026）")
A_("")
A_("| 題目 | 基準 | 版本數 | 贏／平／輸基準 | 最好的一個 | 最差的一個 | 結論 |")
A_("|---|---|---|---|---|---|---|")
for title, base, n, better, same, worse, best, bnet, worst, wnet, verdict in fam_rows:
    bb = S[base]["2526"]["net"]
    A_(f"| {title} | {'v0.0.11' if base == 'v11' else 'v0.0.12'} {f0(bb)} 點 | {n} | {better}／{same}／{worse} | "
       f"{name_of(best)}：{f0(bnet)} {chg(bnet, bb)} | {name_of(worst)}：{f0(wnet)} {chg(wnet, bb)} | {verdict} |")
A_("")

# ---- 1. 問題時間線
A_("## 1. 問題怎麼來、怎麼走到結案")
A_("")
A_("**一開始的問題（12/4）**：L7 的 60 分 K 槌子策略有三個疑慮。")
A_("1. 第一口賺錢出場後，第二口還可能賠回去 → 要保本。")
A_("2. 停損要等 60 分 K 收盤，出場價常比停損線差很多 → 想改用 1 分 K。")
A_("3. 要等 60 分 K 收盤才進場，每組中位數已經錯過 274 點（整段反彈的 46%） → 想降低週期、早一點進場。")
A_("")
A_("| 日期 | Willy 原話 | 做了什麼 | 結果（2025–26） | 文件 |")
A_("|---|---|---|---|---|")
A_(f"| 12/4 | 「停損研究照跑」「改成砍半 17%」 | 停損加防線 7 組：盤中安全網、15／30 分 K 收盤停損、1 小時時間停損 | 只有 2 ATR 盤中安全網通過（2025–26 不變）；15 分 K 收盤停損 {chg(S['tf15s']['2526']['net'], s11['net'])} | `L7_STOP_RESULT_20261204.md` |")
A_(f"| 12/4 | 「1. 部位在其中一口平倉賺錢後，要保本。2. 停損的設計要試著用1分K做規劃，而不是採用60K出場。3. 60分K的訊號，研究降低周期的規劃。」 | 保本 4 種、1 分 K 停損 4 種、量等收盤錯過多少 | 1 分 K 停損 4 種全部變差 {chg(S['st_low_stp']['2526']['net'], s11['net'])} 到 {chg(S['st_tf1']['2526']['net'], s11['net'])} | `L7_EXIT_THREE_20261204.md` |")
A_(f"| 12/4 | 「那就是直接針對保本的計畫開始做。有哪些選擇?那些選擇的內容分別是甚麼?」→「照建議」 | 保本 6 種；寫 MC 研究版（BEOn） | 只有「停在進場價＋60 分 K 收盤破就出」變好 {chg(S['be1_60']['2526']['net'], s11['net'])} | `L7_BE_OPTIONS_20261204.md` |")
A_(f"| 12/5 | （資料修好後）MC 實證 | 你的 MC 跑保本前後兩份報表，和 Python 逐筆相同 | MC 淨利 {mcr.loc[('策略分析', '淨利'), '變化率']}、"
   f"獲利因子 {f2(float(mcr.loc[('策略分析', '獲利因子'), '保本前']))} → {f2(float(mcr.loc[('策略分析', '獲利因子'), '保本後']))}、"
   f"最大策略虧損{'不變' if float(mcr.loc[('策略分析', '最大策略虧損'), '差異']) == 0 else ' ' + mcr.loc[('策略分析', '最大策略虧損'), '變化率']} | `L7_BE60_MC_COMPARE_20261205.md` |")
A_("| 12/5 | 「換成 v0.0.12」 | 凍結 v0.0.12（＝v0.0.11＋保本），前瞻從 12/7 起算 | MC 72 組＝凍結基準逐筆 | `HAMMER_V012_FREEZE_20261205.md` |")
A_("| 12/5 | 「繼續推進降低操作週期。但這部分有哪些方式做到真正高效率降低？幫我深度上網研究」 | 上網研究，列 5 種降週期做法 | 只做設計 | `L7_TF_REDUCTION_RESEARCH_20261205.md` |")
A_(f"| 12/5 | 「7 組全跑」 | 提早進場 7 組 | 6 組變差；唯一變好的 D+15 {chg(S['D15']['2526']['net'], s12['net'])} | `L7_TF_7GROUPS_20261205.md` |")
avg12 = np.mean([SA[k]["2526"]["net"] for k in ALIGN])
A_(f"| 12/5 | 「研究切法分散」 | 60 分 K 起點挪 0–55 分鐘，12 種切法＋3 種組合 | 12 種平均 {f0(avg12)} 點 {chg(avg12, s12['net'])} | `L7_ALIGN_ENSEMBLE_20261205.md` |")
A_(f"| 12/5 | 「跑一次。然後記住，對應的參數絕對要做調整。」 | 整套搬到 15／30 分，門檻照波動縮 | 15 分 {chg(S['SS15']['2526']['net'], s12['net'])}、30 分 {chg(S['SS30']['2526']['net'], s12['net'])} | `L7_MULTISCALE_LENS_20261205.md` 第 7 節 |")
A_(f"| 12/5 | 「做 walk-forward。同時你也可以給我需要做最佳化參數的範圍。然後我手動去MTC進行回測」 | 324 組 walk-forward（MinHold 15）；交 MC 最佳化範圍 | walk-forward {chg(S['WF15']['2526']['net'], s12['net'])} | 同上第 8–9 節 |")
A_(f"| 12/5 | 「再跑 MinHold60 walk-forward」 | 同上，MinHold 改 60（＝你的 MC 設定） | walk-forward {chg(S['WF60']['2526']['net'], s12['net'])}；你的 MC 第一名 {chg(S['MCbest']['2526']['net'], s12['net'])}（事後挑） | 同上第 10–11 節 |")
A_("| 12/5 | 「那我想請你深度動腦以及研究。要如何在15分週期下，才能實際賺錢。且賺到類似於60K周期的量體以及年化」 | 15 分 K 描述統計、文獻、4 條路線 | 只做設計 | `L7_TF15_PROFIT_RESEARCH_20261205.md` |")
A_(f"| 12/5 | 「跑第一輪」 | 雜訊帶突破：E1 夜盤、E2 日盤對照 | E1 {chg(S['E1']['2526']['net'], s12['net'])}、E2 {chg(S['E2']['2526']['net'], s12['net'])} | 同上第 12 節 |")
A_("| 12/5 | 「結案。同時把問題完整詳細記錄下來…」 | 本文件 | — | — |")
A_("")

# ---- 2. 保本
A_("## 2. 保本優化（12/4 研究 → 12/5 MC 實證 → v0.0.12）")
A_("")
A_("**規則（採用的那種）**：第一口在均線出場、出場價高於進場價之後，第二口只要 60 分 K 收盤 ≤ 進場價，下一分鐘開盤市價出（委託名 HM_BE60）。")
A_("")
A_("### 2.1 六種保本做法（Python，2025–2026，基準 v0.0.11）")
A_("")
A_("| 做法 | 組數 | 勝率 | 淨點 | 和 v0.0.11 比 | 獲利因子 | 動到幾組 | 最賺 5 組合計 | 最大單筆虧損 | 2018–2024 淨點 |")
A_("|---|---|---|---|---|---|---|---|---|---|")
for k in ["v11", "be1_s", "be1_c", "be1_60", "beW_s", "beW_c", "beW_60"]:
    s, sr = S[k]["2526"], S[k]["1824"]
    nm = f"**{SETS[k][0]}**" if k == "be1_60" else SETS[k][0]
    A_(f"| {nm} | {s['n']} | {f1(s['win'])}% | {f0(s['net'])} | {'—' if k == 'v11' else chg(s['net'], s11['net'])} | {f2(s['pf'])} | "
       f"{'—' if k == 'v11' else moved(k, 'v11')} | {f0(top5_keep(k, 'v11'))} | {f0(s['worst'])} | {f0(sr['net'])} |")
A_("")
A_("- 整組不賠＝第二口最多吐回第一口賺的點數，整組最多打平。")
A_("- 最賺 5 組合計：v0.0.11 在 2025–26 最賺的 5 組，換成這種做法後的淨點合計（6 種都沒動到）。")
A_("")
A_("### 2.2 MC 實證：保本前後（你的 MC 報表，2020-02 起；大台 2 口、滑價每口每邊 1,000 元）")
A_("")
SEL = [("策略分析", "淨利", "元"), ("策略分析", "毛損", "元"), ("策略分析", "獲利因子", ""), ("策略分析", "最大策略虧損", "元"),
       ("策略分析", "年報酬率", "%"), ("交易分析", "交易總次數", "筆（一口一筆）"), ("交易分析", "勝率", "%"),
       ("交易分析", "平均虧損交易", "元"), ("交易分析", "最大的交易虧損", "元"), ("2025–2026", "交易組數", "組"),
       ("2025–2026", "勝率 %", "%"), ("2025–2026", "合計點數", "點"), ("2025–2026", "獲利因子", ""),
       ("2025–2026", "最大回撤點數（平倉後）", "點"), ("2025–2026", "賺錢月份數", "個月"),
       ("2025–2026", "年化報酬率 % 大台 2 口／本金 200 萬", "%"), ("2025–2026", "年化報酬率 % 微台 2 口／本金 15 萬", "%")]
SEC = {"策略分析": "全期", "交易分析": "全期", "2025–2026": "2025–26"}


def fnum(v, sign=False):
    v = float(v)
    s = f0(v) if (v.is_integer() and abs(v) >= 1) or abs(v) >= 1000 else f2(v)
    if sign and v > 0:
        s = "+" + s
    if sign and v == 0:
        s = "±0"
    return s


A_("| 期間 | 指標 | 單位 | 保本前（v0.0.11） | 保本後（v0.0.12） | 差異 | 變化率 |")
A_("|---|---|---|---|---|---|---|")
for sec, ind, unit in SEL:
    r = mcr.loc[(sec, ind)]
    A_(f"| {SEC[sec]} | {ind} | {unit} | {fnum(r['保本前'])} | {fnum(r['保本後'])} | {fnum(r['差異'], True)} | {r['變化率']} |")
A_("")
A_("- 完整 70 多項指標：`L7_BE60_MC_COMPARE_20261205.md`。兩份報表的 46 個參數只有 BEOn 不同。")
A_("")
A_("### 2.3 保本實際動到的組（全期，Python＝MC 逐筆相同）")
A_("")
a = T["v11"].set_index("entry_time")
b = T["be1_60"].set_index("entry_time")
diff = a.index[(a.net_pts != b.net_pts)]
A_("| 進場 | 進場價 | 保本前出場 | 保本前淨點 | 保本後出場 | 保本後淨點 | 差 |")
A_("|---|---|---|---|---|---|---|")
for e in diff:
    A_(f"| {ts(e)} | {f0(a.loc[e, 'entry'])} | {exz(a.loc[e, 'exits'])} | {f0(a.loc[e, 'net_pts'])} | {exz(b.loc[e, 'exits'])} | "
       f"{f0(b.loc[e, 'net_pts'])} | {'+' if b.loc[e, 'net_pts'] > a.loc[e, 'net_pts'] else ''}{f0(b.loc[e, 'net_pts'] - a.loc[e, 'net_pts'])} |")
A_("")
A_(f"- 保本有效但幅度小：全期只動到 {len(diff)} 組，改善幾乎全部來自 2026-10-15 一組。保本不會增加大賺的單，它的價值是「第一口賺錢之後，整組不再變成大賠」。")
A_("- 好處要在前瞻裡累積更多樣本才看得出來。")
A_("")

# ---- 3. 停損週期
A_("## 3. 停損週期（12/4 已做完；這就是「停損降週期」）")
A_("")
A_("**做法**：進場、停損線、其他出場全部不動，只改「多久檢查一次停損」或「停損放哪裡」。基準是 v0.0.11（60 分 K 收盤 ≤ 停損線才出）。")
A_("")
A_("| 做法 | 組數 | 勝率 | 淨點 | 和 v0.0.11 比 | 獲利因子 | 動到幾組 | 最賺 5 組合計 | 最大單筆虧損 | 平倉 MDD | 2018–2024 淨點 |")
A_("|---|---|---|---|---|---|---|---|---|---|---|")
for k in ["v11"] + STOP_KEYS:
    s, sr = S[k]["2526"], S[k]["1824"]
    A_(f"| {SETS[k][0]} | {s['n']} | {f1(s['win'])}% | {f0(s['net'])} | {'—' if k == 'v11' else chg(s['net'], s11['net'])} | {f2(s['pf'])} | "
       f"{'—' if k == 'v11' else moved(k, 'v11')} | {f0(top5_keep(k, 'v11'))} | {f0(s['worst'])} | {f0(s['mdd'])} | {f0(sr['net'])} |")
A_("")
A_("**最賺 5 組在各種停損下的淨點（2025–26）**")
A_("")
top = a[a.index >= P25].net_pts.nlargest(5).index
hdr = ["v11", "st_tf1", "st_stp", "st_low_tf1", "st_low_stp", "tf15s", "tf30s", "time1", "net20"]
SHORT = {"v11": "v0.0.11（60 分收盤）", "st_tf1": "1 分收盤", "st_stp": "盤中碰到", "st_low_tf1": "槌子低點｜1 分收盤",
         "st_low_stp": "槌子低點｜盤中", "tf15s": "15 分收盤", "tf30s": "30 分收盤", "time1": "1 小時時間停損", "net20": "2 ATR 安全網"}
A_("| 進場 | " + " | ".join(SHORT[k] for k in hdr) + " |")
A_("|---|" + "---|" * len(hdr))
for e in top:
    vals = [T[k].set_index("entry_time").net_pts.get(e, math.nan) for k in hdr]
    A_(f"| {ts(e)} | " + " | ".join(f0(v) for v in vals) + " |")
A_("")
A_("- 為什麼改快會變差：這支策略的單常在一小時內跌破停損線又站回。12/4 量化表：盤中破線又站回的 21 組裡，14 組最後賺錢（`L7_MORNING_REVIEW_20261204.md` 第四節）。檢查得越頻繁，越容易在反彈前被洗掉。")
A_("- 1 分 K 分不出好壞：賺錢單在線下最長連續 1–29 分鐘、最深 0.07–0.56 ATR；賠錢單 5–36 分鐘、0.09–1.25 ATR，兩者重疊（`L7_EXIT_THREE_20261204.md` 第 2 節）。")
A_("- 2 ATR 盤中安全網：2025–26 一組都不動，只在極端暴跌時把單筆最大虧損從本金 34.2% 降到 13.7%（12/4 壓力測試）。它是保險，不是優化；MC 程式在 12/4 暫停，還沒寫。")
A_("- 15／30 分 K 搬到「整套策略都在 15／30 分」時，停損也跟著變快（第 4 節自我相似、walk-forward），一樣更差。")
A_("")

# ---- 4. 降週期
A_("## 4. 降低操作週期（12/5）")
A_("")
A_("### 4.1 全部版本（2025–2026，基準 v0.0.12）")
A_("")
A_("| 做法 | 參數怎麼來 | 組數 | 勝率 | 淨點 | 和 v0.0.12 比 | 獲利因子 | 每組毛利 | 每組成本 | 最大單筆虧損 | 平倉 MDD | 2018–2024 淨點 |")
A_("|---|---|---|---|---|---|---|---|---|---|---|---|")
SRC = {"A": "沿用 60 分", "B": "沿用 60 分", "C30": "回看根數照時間換算", "C15": "回看根數照時間換算", "D15": "沿用 60 分",
       "D30": "沿用 60 分", "D45": "沿用 60 分", "SS15": "門檻 × √(15÷60)", "SS30": "門檻 × √(30÷60)",
       "WF15": "每季用前 12 個月選", "WF15r": "每季用前 12 個月選", "WF60": "每季用前 12 個月選", "WF60r": "每季用前 12 個月選",
       "MCbest": "看完全期才挑（上限）", "E1": "文獻預設", "E2": "文獻預設"}
for k in ["v12"] + TF_KEYS:
    s, sr = S[k]["2526"], S[k]["1824"]
    A_(f"| {SETS[k][0]} | {SRC.get(k, '凍結')} | {f0(s['n'])} | {f1(s['win'])}% | {f0(s['net'])} | {'—' if k == 'v12' else chg(s['net'], s12['net'])} | "
       f"{f2(s['pf'])} | {f1(s['g_per'])} | {f1(s['c_per'])} | {f0(s['worst'])} | {f0(s['mdd'])} | {f0(sr['net'])} |")
A_("")
A_("- 每組成本：E1／E2 每組固定 20 點（2 口、每口每邊 5 點）；槌子各版 18–20 點（目標價限價單不扣滑價）。")
A_("- walk-forward 的實測從 2019Q1 開始，所以「2018–2024」那欄實際是 2019–2024。")
A_("- E1／E2 是多空都做的新策略，不是槌子；放在這裡比較，是因為它的目的是在 15 分 K 賺到 v0.0.12 的量體。")
A_("")
A_("### 4.2 同一套規則換 12 種切法（60 分 K 起點往後挪 0–55 分鐘）")
A_("")
A_("| 切法 | 2025–26 組數 | 勝率 | 淨點 | 和 v0.0.12 比 | 獲利因子 | 平倉 MDD | 2018–2024 淨點 |")
A_("|---|---|---|---|---|---|---|---|")
for k in ALIGN:
    s, sr = SA[k]["2526"], SA[k]["1824"]
    A_(f"| {'+' + str(k) + ' 分' if k else '0 分（＝v0.0.12）'} | {s['n']} | {f1(s['win'])}% | {f0(s['net'])} | {'—' if k == 0 else chg(s['net'], s12['net'])} | "
       f"{f2(s['pf'])} | {f0(s['mdd'])} | {f0(sr['net'])} |")
nets12 = pd.Series({k: SA[k]["2526"]["net"] for k in ALIGN})
nets12r = pd.Series({k: SA[k]["1824"]["net"] for k in ALIGN})
A_(f"| **12 種平均** | | | {f0(nets12.mean())} | {chg(nets12.mean(), s12['net'])} | | | {f0(nets12r.mean())} |")
A_("")
rank25 = int((nets12 > nets12[0]).sum()) + 1
rank18 = int((nets12r > nets12r[0]).sum()) + 1
A_(f"- 2025–26：{int((nets12 > 0).sum())}／12 種賺錢，中位數 {f0(nets12.median())} 點；v0.0.12 排第 {rank25}。2018–24：{int((nets12r > 0).sum())}／12 種賺錢；v0.0.12 排第 {rank18}。")
A_("")
A_("**分散組合（每種切法跑 2 口，損益除以切法數，總風險＝2 口；數字來自 `l7_tf/align/ALIGN_summary.csv`）**")
A_("")
A_("| 組合 | 2025–26 淨點 | 和 v0.0.12 比 | 平倉 MDD | 每月損益標準差 | 虧損月數 | 2018–2024 淨點 |")
A_("|---|---|---|---|---|---|---|")
e25 = ENS[ENS.period.str.startswith("2025")].set_index("name")
e18 = ENS[ENS.period.str.startswith("2018")].set_index("name")
A_(f"| v0.0.12（0 分） | {f0(s12['net'])} | — | {f0(s12['mdd'])} | {f0(al[(al.kind == 'single') & al.period.str.startswith('2025') & (al.name == 'k＝0')].mstd.iloc[0])} | "
   f"{int(al[(al.kind == 'single') & al.period.str.startswith('2025') & (al.name == 'k＝0')].mneg.iloc[0])}／24 | {f0(S['v12']['1824']['net'])} |")
for nm in e25.index:
    r = e25.loc[nm]
    A_(f"| {nm} | {f0(r.net)} | {chg(r.net, s12['net'])} | {f0(r.mdd)} | {f0(r.mstd)} | {int(r.mneg)}／{int(r.months)} | {f0(e18.loc[nm].net) if nm in e18.index else '—'} |")
A_("")
A_("### 4.3 逐年淨點（依進場年份；括號內是組數）")
A_("")
yk = ["v12", "A", "B", "C30", "C15", "D15", "D30", "D45", "SS15", "SS30", "WF15", "WF60", "MCbest", "E1", "E2"]
A_("| 做法 | " + " | ".join(str(y) for y in YEARS) + " |")
A_("|---|" + "---|" * len(YEARS))
for k in yk:
    cells = []
    for y in YEARS:
        r = YR[(YR.key == k) & (YR.year == y)].iloc[0]
        cells.append("—" if r.n == 0 else f"{f0(r.net)}（{r.n}）")
    A_(f"| {SETS[k][0]} | " + " | ".join(cells) + " |")
A_("")
A_("### 4.4 2026-11-06 那一波（降週期研究的起點：v0.0.12 等收盤錯過 873 點）")
A_("")
A_("| 做法 | 進場 | 進場價 | 出場方式 | 淨點 |")
A_("|---|---|---|---|---|")
w0, w1 = pd.Timestamp("2026-11-05 08:45"), pd.Timestamp("2026-11-06 13:45")
for k in ["v12", "A", "B", "C30", "C15", "D15", "D30", "D45", "SS15", "SS30", "WF15", "WF60", "MCbest"]:
    w = T[k][(T[k].entry_time >= w0) & (T[k].entry_time <= w1)]
    if w.empty:
        A_(f"| {SETS[k][0]} | 沒有進場 | — | — | — |")
    for r in w.itertuples(index=False):
        A_(f"| {SETS[k][0]} | {ts(r.entry_time)} | {f0(r.entry)} | {exz(r.exits)} | {f0(r.net_pts)} |")
A_("")
A_("### 4.5 要追上 v0.0.12 的量體，每組要賺多少（`l7_tf/tf15_diag/BUDGET.csv`）")
A_("")
bu = pd.read_csv(DOC / "l7_tf/tf15_diag/BUDGET.csv", encoding="utf-8-sig")
A_("| 一年做幾組 | 每組要淨賺 | 每組要毛賺（含 20 點成本） | 等於幾根 15 分 K 振幅（2025–26） | 成本佔毛利 |")
A_("|---|---|---|---|---|")
for r in bu.itertuples(index=False):
    A_(f"| {r.trades_per_year} | {f1(r.need_net_per_group)} | {f1(r.need_gross_per_group)} | {f2(r.x_15m_range_2025)} | {f1(r.cost_share_of_gross_pct)}% |")
A_("")
A_(f"- 實際做到的：15 分 K 各版每組毛利最多 {f1(max(S[k]['2526']['g_per'] for k in ['SS15', 'WF15', 'WF60', 'E1', 'E2']))} 點"
   f"（自我相似、walk-forward、雜訊帶），低於表上任何一種做法需要的數字；只有看完全期才挑的 MC 第一名有 {f1(S['MCbest']['2526']['g_per'])} 點。")
A_("")

# ---- 5. 根本原因
A_("## 5. 為什麼降週期全部失敗（根本原因）")
A_("")
top5_12 = T["v12"][T["v12"].entry_time >= P25].net_pts.nlargest(5).sum()
A_(f"1. **L7 的錢來自少數大反彈。** v0.0.12 在 2025–26 最賺 5 組合計 {f0(top5_12)} 點，佔淨點 {f1(100 * top5_12 / s12['net'])}%；每組毛利 {f1(s12['g_per'])} 點，成本只佔 {f1(100 * s12['c_per'] / s12['g_per'])}%。週期一縮短，每組能賺的幅度掉得比成本快。")
A_(f"2. **早進場＝在真正的底部之前進場。** 11/06 那一波，7 組提早進場的做法全部在底部前進場、被停損，而一波只進一次，真正的反彈就錯過了（4.4 節）。等 60 分 K 收盤錯過的 274 點，是「確認止跌」的成本，而且值得付。")
A_(f"3. **v0.0.12 的回測成績有一部分是切法運氣。** 同一套參數只把 60 分 K 起點挪 5–55 分鐘，12 種平均 {f0(nets12.mean())} 點 {chg(nets12.mean(), s12['net'])}。參數是在原本切法上調出來的，換切法就等於沒調過（推論）。")
A_(f"4. **調參也救不了。** 門檻照波動縮小後，自我相似 15 分每組毛利 {f1(S['SS15']['2526']['g_per'])} 點 < 成本 {f1(S['SS15']['2526']['c_per'])} 點；walk-forward 只用過去選參數，兩個版本都賠（{f0(S['WF15']['2526']['net'])}、{f0(S['WF60']['2526']['net'])} 點）。15 分 K 事後挑得到賺錢的參數，事前選不出來。")
A_(f"5. **15 分 K 順勢也不行。** 夜盤雜訊帶突破每組毛利 {f1(S['E1']['2526']['g_per'])} 點（扣成本前就賠），一年 {f0(S['E1']['2526']['n'] / ((pd.Timestamp('2026-12-05 05:00') - P25).total_seconds() / (365.25 * 86400)))} 組被來回洗。")
A_("6. **停損改快同理。** 這支策略的單常跌破又站回，檢查越頻繁，越常在反彈前被洗掉（第 3 節）。")
A_("")

# ---- 6. 結案後狀態
A_("## 6. 結案後的狀態")
A_("")
A_("| 項目 | 狀態 |")
A_("|---|---|")
A_(f"| v0.0.12 | 凍結。`FORWARD_STATUS.md`：{FWD_LINE}第一個交易時段 12/7（週一）08:45。前瞻滿 10 組期中檢查時，期待值往下修：12 種切法平均 {f0(nets12.mean())} 點 {chg(nets12.mean(), s12['net'])} |")
A_("| 保本（12/4 第 1 項） | 完成，已進 v0.0.12（MC 實證） |")
A_("| 停損改快（12/4 第 2 項） | 12/4 已結論：維持 60 分 K 收盤停損，不再做 |")
A_("| 降低操作週期（12/4 第 3 項） | 12/5 結案：研究完成、不採用 |")
A_("| 15 分 K 獲利研究 | 12/5 結案：研究完成、不採用 |")
A_("| 2 ATR 盤中安全網 | 研究通過（2025–26 不動任何一組，極端暴跌時單筆最大虧損 34.2% → 13.7%）；MC 程式 12/4 暫停，還沒寫 |")
A_("| 賺錢端：移動停損、回吐停利、時間出場 | 還沒量（12/4 早上檢討的選項 A） |")
A_("| 前瞻影子（12 種切法、15 分高原組）、60 分 K 第二條收入 | 提過、沒選；結案後不主動做 |")
A_("")

# ---- 7. 學到的事
A_("## 7. 學到的事（寫回專案 CLAUDE.md 的提案；這個對話不改 CLAUDE.md）")
A_("")
A_("- [2026-12-05] 有效做法：Python 引擎先和 MC 報表逐筆對上（60 分 72 組、15 分 324 組），之後大量變體先在 Python 篩，只有要上線的才寫 MC → 任何策略研究先做引擎對帳。")
A_("- [2026-12-05] 失敗模式：60 分 K 起點挪 15–45 分鐘，同一套參數 2025–26 從 −5,774 到 +10,391 點 → 任何 K 棒策略定案前先跑 12 種起點，平均才是期待值。")
A_("- [2026-12-05] 失敗模式：換週期就算照波動調門檻、用 walk-forward 選參數，15 分 K 每組毛利仍付不起成本 → 開降週期題目前，先算「每組毛利 ÷ 每組成本」，不到 2 倍就不開。")
A_("- [2026-12-05] 規則修正：MC 最佳化時，沒有一起改的輸入（MinHoldToFlat）會讓 MC 和 Python 跑成不同版本 → 給 MC 最佳化步驟時，列出所有要改的輸入。")
A_("")

# ---- 8. 試驗數
A_("## 8. 多重檢定試驗數（12/4–12/5）")
A_("")
A_("| 日期 | 研究 | 新增 | 累計 | 文件 |")
A_("|---|---|---|---|---|")
cum = TRIAL0
for d, what, n, doc in LEDGER:
    A_(f"| {d} | {what} | {n} | {f0(cum)} → {f0(cum + n)} | `{doc}` |")
    cum += n
A_("")
A_("- 試驗越多，最好那一組越可能是運氣；這也是不再從這兩天的結果裡挑一組上線的原因之一。")
A_("")

# ---- 9. 檢查
A_("## 9. 這份文件怎麼驗證")
A_("")
A_("- 每個數字都由本程式從逐筆檔重算；和當時各研究報告的數字逐一比對（組數、淨點、獲利因子、MDD、最大虧損、動到組數、最賺 5 組），對不上就停。")
A_("- 保本採用版＝v0.0.12 凍結基準逐筆；12 種切法 0 分＝v0.0.12、15／30／45 分＝7 組的 D；MC 報表 2025–26 的組數和合計點數＝Python。")
A_("- 所有輸入檔跑前跑後雜湊不變；凍結基準雜湊＝凍結紀錄。")
A_("- 輸出：`l7_tf/closeout/CLOSEOUT_ALL.csv`（每個版本 × 期間的指標）、`CLOSEOUT_YEARS.csv`（逐年）。")
A_("")
A_("執行（任何資料夾都可以，約 10 秒）：")
A_("")
A_("```powershell")
A_('python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_closeout_20261205.py"')
A_("```")
A_("")
A_("預期最後一行：`L7_CLOSEOUT 完成：檢查 {NCHK} 項全過`")

# ---------------------------------------------------------------- 跑後：雜湊
H1 = {p: sha(DOC / p) for p in INPUTS}
chk("所有輸入檔跑前跑後雜湊不變", H0 == H1)
chk("凍結基準雜湊跑後不變", sha(DOC / FREEZE_REL) == FREEZE_SHA)
text = "\n".join(L).replace("{NCHK}", str(len(CHECKS) + 2)) + "\n"
chk("文件沒有 hyphen 負號的數字（−）", not any(f"| -{d}" in text for d in "0123456789") and "（-" not in text)
MD.write_text(text, encoding="utf-8")
chk("文件寫出且可讀回", MD.read_text(encoding="utf-8") == text)
assert text.count(f"檢查 {len(CHECKS)} 項全過") == 2, "檢查數寫入不一致"
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"版本 {len(SETS) + len(ALIGN)} 個；2025–26 v0.0.12 {f0(s12['net'])} 點；降週期 {n_var} 個版本贏 {n_better} 個")
print(f"L7_CLOSEOUT 完成：檢查 {len(CHECKS)} 項全過")
