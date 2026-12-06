"""L7_ReboundLong（Hammer_Long）v0.0.12 定案版總整理（五段格式：標題／重點說明／圖形示意圖說明／操作邏輯／程式碼邏輯）。

只讀既有檔案，不重跑回測、不改任何輸入：
  - MC 凍結報表 mc_reports/20261205_1453_v0.0.12_freeze_72trades.xls（數字的唯一來源）
  - 凍結紀錄 HAMMER_V012_FREEZE_20261205.md（SHA-256 對帳）
  - Python 凍結基準 l7_v0012_forward/FREEZE_BASELINE_trades.csv（逐組對 MC）
  - 保本前後比對 L7_BE60_MC_COMPARE_20261205.csv、結案統整 l7_tf/closeout/CLOSEOUT_ALL.csv（對帳＋不採用方向）
  - MC 程式 Hammer_Long_v0.0.12.txt（讀 Inputs 預設值）
執行（任何資料夾都可以，約 15 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_final_v0012_20261206.py"
預期最後一行：L7_FINAL_V0012 完成：自我檢查 N 項全部通過
輸出：docs/research/rebound_20261127/L7_V0012_FINAL_20261206.md
口徑：大台 2 口、滑價每口每邊 1,000 元（＝5 點）、手續費 0、本金 200 萬；一「組」＝一次進場（2 口）。
年化＝單利：期間淨利 ÷ 本金 ÷ 年數；年數＝期間起日到報表結束日的天數 ÷ 365.25（和 MC「年報酬率」同算法）。
變化率：一般指標＝(新 − 舊) ÷ |舊|；虧損類（最大回撤、最大一筆虧損、賠錢組平均）＝(|新| − |舊|) ÷ |舊|，負＝虧損變小。
"""
import hashlib
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
SCR = ROOT / "scripts/research/rebound_20261127"
FREEZE_MD = DOC / "HAMMER_V012_FREEZE_20261205.md"
XLS = DOC / "mc_reports/20261205_1453_v0.0.12_freeze_72trades.xls"
CODE = SCR / "Hammer_Long_v0.0.12.txt"
PYREF = SCR / "l7_v0012_ref.py"
BASE_T = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
BASE_L = DOC / "l7_v0012_forward/FREEZE_BASELINE_legs.csv"
CMP = DOC / "L7_BE60_MC_COMPARE_20261205.csv"
CLOSE = DOC / "l7_tf/closeout/CLOSEOUT_ALL.csv"
STATUS = DOC / "l7_v0012_forward/FORWARD_STATUS.md"
V11_T = DOC / "l7_exit/regress/trades.csv"
STOP_MD = DOC / "L7_STOP_RESULT_20261204.md"
CLOSE_MD = DOC / "L7_CLOSEOUT_20261205.md"
OUT = DOC / "L7_V0012_FINAL_20261206.md"

PT_BIG, CAP_BIG = 200, 2_000_000
MINUS = "\u2212"
FROZEN = {  # 凍結紀錄裡寫的路徑字串 → 實際檔案
    "scripts/research/rebound_20261127/Hammer_Long_v0.0.12.txt": CODE,
    "scripts/research/rebound_20261127/l7_v0012_ref.py": PYREF,
    "l7_v0012_forward/FREEZE_BASELINE_trades.csv": BASE_T,
    "FREEZE_BASELINE_legs.csv": BASE_L,           # 凍結紀錄同一列只寫檔名（前面接 trades 那一個）
    "mc_reports/20261205_1453_v0.0.12_freeze_72trades.xls": XLS,
}
INPUTS = [FREEZE_MD, XLS, CODE, PYREF, BASE_T, BASE_L, CMP, CLOSE, STATUS, V11_T, STOP_MD, CLOSE_MD]

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("  OK  " if ok else "  NG  ") + name + (f"｜{detail}" if detail else ""))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------- 格式 ----------
def n0(x):
    s = f"{abs(x):,.0f}"
    return (MINUS + s) if round(x) < 0 else s


def n1(x):
    s = f"{abs(x):,.1f}"
    return (MINUS + s) if round(x, 1) < 0 else s


def n2(x):
    s = f"{abs(x):,.2f}"
    return (MINUS + s) if round(x, 2) < 0 else s


def sgn0(x):
    return ("+" + f"{x:,.0f}") if round(x) > 0 else n0(x)


def rate(new, old, loss=False):
    if loss:
        return (abs(new) - abs(old)) / abs(old) * 100
    return (new - old) / abs(old) * 100


def fr(r):
    r = round(r, 1)
    if r == 0:
        return "0.0%"
    return ("+" if r > 0 else MINUS) + f"{abs(r):.1f}%"


# ---------- 讀 MC 報表（同 l7_be60_mc_compare.py 的讀法） ----------
def legs(f):
    t = pd.read_excel(f, sheet_name="交易明細", header=None).iloc[3:].reset_index(drop=True)
    out = []
    for i in range(0, len(t) - 1):
        r, x = t.iloc[i], t.iloc[i + 1]
        if isinstance(r[2], str) and r[2].startswith("進入"):
            out.append({
                "entry_time": pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5]),
                "entry_px": float(r[6]), "qty": int(r[7]), "money": float(r[8]),
                "exit_sig": str(x[3]).strip(), "exit_time": pd.Timestamp(str(x[4])[:10] + " " + str(x[5])[:5]),
                "exit_px": float(x[6]),
            })
    return pd.DataFrame(out)


def text_field(f, sheet, label):
    d = pd.read_excel(f, sheet_name=sheet, header=None)
    return str(d[d[0].astype(str).str.strip() == label].iloc[0, 1])


def num_field(f, sheet, label):
    d = pd.read_excel(f, sheet_name=sheet, header=None)
    return float(d[d[0].astype(str).str.strip() == label].iloc[0, 1])


def stat(g, start, end):
    t = g[g.entry_time >= start].reset_index(drop=True)
    s = t.net_pts
    years = (end - start).days / 365.25
    win, loss = s[s > 0], s[s <= 0]
    gp, gl = win.sum(), -s[s < 0].sum()
    eq = s.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    tot = float(s.sum())
    return {
        "交易組數": len(s),
        "勝率 %": round(100 * len(win) / len(s), 1),
        "合計點數": round(tot, 0),
        "每組平均點數": round(s.mean(), 1),
        "獲利因子": round(gp / gl, 2),
        "扣掉最大一筆後點數": round(tot - s.max(), 0),
        "賺錢組平均點數": round(win.mean(), 1),
        "賠錢組平均點數": round(loss.mean(), 1),
        "最大一筆獲利點數": round(s.max(), 0),
        "最大一筆虧損點數": round(s.min(), 0),
        "最大回撤點數（平倉後）": round(dd, 0),
        "年化報酬率 % 大台 2 口／本金 200 萬": round(100 * tot * PT_BIG / CAP_BIG / years, 2),
        "最大回撤 佔本金 % 大台 2 口／200 萬": round(100 * dd * PT_BIG / CAP_BIG, 2),
    }, years


print("L7_FINAL_V0012：開始")
before = {p: sha(p) for p in INPUTS}

# ---------- 1. 凍結檔案雜湊＝凍結紀錄 ----------
ftxt = FREEZE_MD.read_text(encoding="utf-8")
flines = ftxt.splitlines()
hash_rows = []
for key, path in FROZEN.items():
    want = None
    for ln in flines:
        i = ln.find(key)
        if i >= 0:
            m = re.search(r"[0-9a-f]{64}", ln[i:])
            if m:
                want = m.group(0)
                break
    got = sha(path)
    check(f"凍結檔雜湊＝凍結紀錄：{path.name}", want == got, got[:16])
    hash_rows.append((key, path, got))

# ---------- 2. MC 報表 ----------
lg = legs(XLS)
g = lg.groupby("entry_time", as_index=False).agg(money=("money", "sum"), lots=("qty", "sum"))
g["net_pts"] = g.money / PT_BIG
last_exit = lg.groupby("entry_time").exit_time.max()
g["exit_time"] = g.entry_time.map(last_exit)
sig = {}
for et, d in lg.groupby("entry_time"):
    q = {}
    for s_, n_ in zip(d.exit_sig, d.qty):
        q[s_] = q.get(s_, 0) + int(n_)
    sig[et] = "+".join(f"{k}x{v}" for k, v in q.items())
g["exits"] = g.entry_time.map(sig)
MC_NET = num_field(XLS, "策略分析", "淨利")
MC_MAXDD = num_field(XLS, "策略分析", "最大策略虧損")
END = pd.Timestamp(text_field(XLS, "設定", "結束日期")[:10])
check("MC 報表 72 組、每組 2 口", len(g) == 72 and (g.lots == 2).all(), f"{len(g)} 組")
check("MC 淨利 2,034,400 元＝72 組加總", MC_NET == 2_034_400 and round(g.money.sum()) == 2_034_400, f"{MC_NET:,.0f}")
check("MC 最大策略虧損 464,400 元（2,322 點）", MC_MAXDD == -464_400, f"{MC_MAXDD:,.0f}")

# ---------- 3. MC ＝ Python 凍結基準（逐組） ----------
bt = pd.read_csv(BASE_T, encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
m = g.merge(bt[["entry_time", "net_pts", "exits"]], on="entry_time", how="left", suffixes=("", "_py"))
check("72 組都在 Python 凍結基準裡、點數逐組相同",
      m.net_pts_py.notna().all() and (m.net_pts - m.net_pts_py).abs().max() < 0.5,
      f"最大差 {(m.net_pts - m.net_pts_py).abs().max():.2f} 點")
check("72 組出場方式和 Python 逐組相同", (m.exits == m.exits_py).all(),
      f"不同 {(m.exits != m.exits_py).sum()} 組")
extra = bt[(bt.entry_time >= "2020-01-01") & (~bt.entry_time.isin(g.entry_time))]
check("Python 2020 起比 MC 多的只有 1 組暖機（在 MC 第一組之前）",
      len(extra) == 1 and extra.entry_time.iloc[0] < g.entry_time.min(),
      f"{len(extra)} 組，{extra.entry_time.iloc[0]:%Y-%m-%d}，{extra.net_pts.iloc[0]:+.0f} 點" if len(extra) else "0 組")

# ---------- 4. 統計＝保本前後比對 CSV 的「保本後」 ----------
cmp_ = pd.read_csv(CMP, encoding="utf-8-sig")
S = {}
for lab, start in (("2025–2026", pd.Timestamp("2025-01-01")), ("2020 起（全部）", pd.Timestamp("2020-01-01"))):
    st, yrs = stat(g, start, END)
    S[lab] = (st, yrs)
    sub = cmp_[cmp_["段落"] == lab].set_index("指標")
    bad = [k for k, v in st.items() if k in sub.index and abs(float(sub.loc[k, "保本後"]) - v) > 1e-6]
    miss = [k for k in st if k not in sub.index]
    check(f"{lab} 統計 {len(st)} 項＝保本前後比對 CSV 的保本後", not bad and not miss, f"不同 {bad}、缺 {miss}")
yr = g.groupby(g.entry_time.dt.year).net_pts.sum()
ysub = cmp_[cmp_["段落"] == "逐年"].set_index("指標")
check("逐年點數 × 200＝比對 CSV 逐年保本後",
      all(abs(float(ysub.loc[str(y), "保本後"]) - v * PT_BIG) < 0.5 for y, v in yr.items()) and len(yr) == len(ysub),
      " ".join(f"{y}:{v:+.0f}" for y, v in yr.items()))
check("年化 51.61%／14.69% 和凍結紀錄相同",
      f"{S['2025–2026'][0]['年化報酬率 % 大台 2 口／本金 200 萬']:.2f}" == "51.61"
      and f"{S['2020 起（全部）'][0]['年化報酬率 % 大台 2 口／本金 200 萬']:.2f}" == "14.69"
      and "51.61%" in ftxt and "14.69%" in ftxt)

# v0.0.11 → v0.0.12 對照（取比對 CSV 的保本前／保本後，變化率重算並對帳）
CMP_KEYS = [("交易組數", False), ("勝率 %", False), ("合計點數", False), ("獲利因子", False),
            ("扣掉最大一筆後點數", False), ("最大回撤點數（平倉後）", True), ("最大一筆虧損點數", True),
            ("年化報酬率 % 大台 2 口／本金 200 萬", False)]
cmp_rows = []
rate_bad = []
for lab in ("2025–2026", "2020 起（全部）"):
    sub = cmp_[cmp_["段落"] == lab].set_index("指標")
    for k, loss in CMP_KEYS:
        o, n = float(sub.loc[k, "保本前"]), float(sub.loc[k, "保本後"])
        r = fr(rate(n, o, loss))
        if r != str(sub.loc[k, "變化率"]).strip():
            rate_bad.append((lab, k, r, sub.loc[k, "變化率"]))
        cmp_rows.append((lab, k, o, n, r))
check("v0.0.11 → v0.0.12 變化率 16 項重算＝比對 CSV", not rate_bad, f"不同 {rate_bad}")

# ---------- 5. 分段：日夜盤、出場方式、持倉時間（MC 72 組） ----------
mins = g.entry_time.dt.hour * 60 + g.entry_time.dt.minute
g["sess"] = ["日盤" if 8 * 60 + 46 <= x <= 13 * 60 + 45 else "夜盤" for x in mins]
sess = g.groupby("sess").net_pts.agg(["count", "sum"])
check("日盤＋夜盤＝72 組、點數加總相同",
      int(sess["count"].sum()) == 72 and abs(sess["sum"].sum() - g.net_pts.sum()) < 0.5)
EXIT_ZH = {
    "HM_CloseStopx2": "收盤破停損，2 口全出",
    "HM_MAHalfx1+HM_Targetx1": "出 1 口＋第 2 口到目標價",
    "HM_MAHalfx1+HM_Flatx1": "出 1 口＋第 2 口收盤前清倉",
    "HM_MAHalfx1+HM_LowBreakx1": "出 1 口＋第 2 口破前一根低點",
    "HM_Flatx2": "收盤前清倉，2 口全出",
    "HM_MAHalfx1+HM_BE60x1": "出 1 口＋第 2 口保本出場（v0.0.12 新增）",
    "HM_MAHalfx1+HM_CloseStopx1": "出 1 口＋第 2 口破停損",
}
ex = g.groupby("exits").net_pts.agg(["count", "sum"]).sort_values("count", ascending=False)
check("出場方式全部有中文名稱、加總＝72 組", set(ex.index) <= set(EXIT_ZH) and int(ex["count"].sum()) == 72,
      f"沒名稱 {sorted(set(ex.index) - set(EXIT_ZH))}")
g["hold_min"] = (g.exit_time - g.entry_time).dt.total_seconds() / 60
hold_w = float(g[g.net_pts > 0].hold_min.median())
hold_l = float(g[g.net_pts <= 0].hold_min.median())
y2026 = float(yr.get(2026, 0.0))
tot20 = float(g.net_pts.sum())
share26 = 100 * y2026 / tot20
pre26 = tot20 - y2026

# ---------- 6. 程式預設值＝凍結參數 ----------
code = CODE.read_text(encoding="ascii")
inp = code[code.index("Inputs:"):code.index("Variables:")]
inp = re.sub(r"\{[^}]*\}", "", inp)
vals = dict(re.findall(r"(\w+)\(([^)]*)\)", inp))
FROZEN_PAR = {"KeyMode": "0", "VolMode": "3", "VolLen": "10", "VolMult": "1.25", "FadeDropPct": "0.3",
              "WickMult": "1", "TrendLen": "40", "TrendShift": "7", "MinWickPct": "0.3", "MoveBar": "9999",
              "BEOn": "true"}
check("MC 程式預設值＝凍結參數 11 個", all(vals.get(k) == v for k, v in FROZEN_PAR.items()),
      " ".join(f"{k}={vals.get(k)}" for k in FROZEN_PAR))
par_line = next(ln for ln in flines if "`KeyMode` 0" in ln)
check("凍結紀錄的參數列和程式一致（10 個＋BEOn）",
      all(f"`{k}` {v}" in par_line for k, v in FROZEN_PAR.items() if k != "BEOn") and "`BEOn` true" in ftxt)
check("MC 程式是純 ASCII", all(ord(c) < 128 for c in code))

# ---------- 7. 研究過、不採用（結案統整） ----------
cl = pd.read_csv(CLOSE, encoding="utf-8-sig")
cl26 = cl[cl.period.astype(str) == "2526"].set_index("key")
REJ = [("BE", ["be1_s", "be1_c", "beW_s", "beW_c", "beW_60"]),
       ("STOP", ["st_tf1", "st_stp", "st_low_tf1", "st_low_stp", "tf15s", "tf30s", "time1", "net20"]),
       ("TF", ["A", "B", "C30", "C15", "D15", "D30", "D45", "SS15", "SS30", "WF15", "WF60", "MCbest", "E1", "E2"])]
rej_bad = []
for fam, keys in REJ:
    for k in keys:
        b = cl26.loc[cl26.loc[k, "base"], "net"]
        if abs(rate(cl26.loc[k, "net"], b) - cl26.loc[k, "chg_pct"]) > 1e-6:
            rej_bad.append(k)
check("不採用方向 27 個變化率＝結案統整 CSV", not rej_bad and sum(len(k) for _, k in REJ) == 27, f"不同 {rej_bad}")
check("結案統整的 v0.0.12 基準＝MC 2025–26 合計 9,934 點",
      cl26.loc["v12", "net"] == S["2025–2026"][0]["合計點數"] == 9934)
tf_keys = REJ[2][1]
check("降週期 14 種裡 13 種比 v0.0.12 差；起點 +15 分 +4.6%、+30 分 −158.1%",
      sum(cl26.loc[k, "chg_pct"] < 0 for k in tf_keys) == 13 and len(tf_keys) == 14
      and fr(cl26.loc["D15", "chg_pct"]) == "+4.6%" and fr(cl26.loc["D30", "chg_pct"]) == f"{MINUS}158.1%")
check("採用的保本 Python +3.6%（be1_60 對 v0.0.11）", fr(cl26.loc["be1_60", "chg_pct"]) == "+3.6%")
sub20 = cmp_[cmp_["段落"] == "2020 起（全部）"].set_index("指標")
check("MC 全期淨利 1,970,000 → 2,034,400 元（+3.3%）",
      float(sub20.loc["合計金額 大台 2 口（元）", "保本前"]) == 1_970_000
      and float(sub20.loc["合計金額 大台 2 口（元）", "保本後"]) == 2_034_400
      and str(sub20.loc["合計金額 大台 2 口（元）", "變化率"]).strip() == "+3.3%")
v11 = pd.read_csv(V11_T, encoding="utf-8-sig", parse_dates=["entry_time"])
o1015 = float(v11[v11.entry_time.dt.strftime("%Y-%m-%d") == "2026-10-15"].net_pts.iloc[0])
n1015 = float(g[g.entry_time.dt.strftime("%Y-%m-%d") == "2026-10-15"].net_pts.iloc[0])
check("2026-10-15 那組 v0.0.11 −292 → v0.0.12 +49 點", o1015 == -292 and n1015 == 49, f"{o1015:+.0f} → {n1015:+.0f}")
worst = g.loc[g.net_pts.idxmin()]
check("最大一筆虧損 1,092 點在 2026-11-19", worst.net_pts == -1092 and f"{worst.entry_time:%Y-%m-%d}" == "2026-11-19",
      f"{worst.entry_time:%Y-%m-%d %H:%M} {worst.net_pts:+.0f}")
stop_txt = STOP_MD.read_text(encoding="utf-8")
close_txt = CLOSE_MD.read_text(encoding="utf-8")
check("安全網壓力測試 2024-08-05 4.07%：34.2% → 13.7% 出自停損結果文件",
      all(x in stop_txt for x in ("| 2024-08-05 09:45 | 4.07% | 34.2% |", "| **最大** | | 34.2% | **10.6%** | **13.7%** |",
                                  "大台 2 口／200 萬")))
check("累計試驗 1,749 組出自結案統整", "1,749" in close_txt)
check("前瞻門檻 1,638／1,092／2,322 點與編譯時間 14:46:21 出自凍結紀錄",
      all(x in ftxt for x in ("1,638", "1,092", "2,322", "14:46:21", "12/4 機構審查")))
status_line = next(ln for ln in STATUS.read_text(encoding="utf-8").splitlines() if ln.startswith("**"))
check("前瞻狀態檔第一行可讀", "追蹤中" in status_line or "通過" in status_line or "停止" in status_line,
      status_line[:40])

# ---------- 8. 產生文件 ----------
s26, y26 = S["2025–2026"]
s20, y20 = S["2020 起（全部）"]
first_mc = g.entry_time.min()
last_mc = g.entry_time.max()
d_cnt, d_sum = int(sess.loc["日盤", "count"]), float(sess.loc["日盤", "sum"])
n_cnt, n_sum = int(sess.loc["夜盤", "count"]), float(sess.loc["夜盤", "sum"])
be_row = ex.loc["HM_MAHalfx1+HM_BE60x1"]
maxdd_pts = -MC_MAXDD / PT_BIG
maxdd_pct = 100 * -MC_MAXDD / CAP_BIG


def perf_row(lab, st, yrs):
    return (f"| {lab}（{yrs:.2f} 年） | {st['交易組數']} | {st['勝率 %']:.1f}% | {n0(st['合計點數'])} | "
            f"{st['年化報酬率 % 大台 2 口／本金 200 萬']:.2f}% | {st['獲利因子']:.2f} | "
            f"{n0(st['最大回撤點數（平倉後）'])} 點（{st['最大回撤 佔本金 % 大台 2 口／200 萬']:.2f}%） | "
            f"{n0(st['扣掉最大一筆後點數'])} |")


L = []
A = L.append
A("# 標題")
A("")
A("**L7_ReboundLong（Hammer_Long）v0.0.12｜定案版總整理：60 分 K 跌一段後的帶量槌子線做多，加第二口保本（2026-12-06）**")
A("")
A("**總結論：v0.0.12 是 L7 目前唯一的定案版本，12/5 起程式與參數凍結。MC 2020 起 72 組、淨利 "
  f"{n0(MC_NET)} 元；2025–2026 {s26['交易組數']} 組、勝率 {s26['勝率 %']:.1f}%、{n0(s26['合計點數'])} 點、"
  f"年化 {s26['年化報酬率 % 大台 2 口／本金 200 萬']:.2f}%。之後研究的降低操作週期、改快停損都比較差，已結案；"
  "唯一待決定的是盤中 2 ATR 安全網（保險用，預設不開）。前瞻追蹤從 2026-12-07 08:45 開始。**")
A("")
A("| 欄位 | 內容 |")
A("|---|---|")
A("| 代號 | L7_ReboundLong（研究名 Hammer_Long）v0.0.12；MC 圖上訊號 `Hammer_Long_v0.0.12` |")
A("| 方向 | 只做多 |")
A("| 根數 | 訊號看 1 根 60 分 K（槌子），條件回看前 47 根 60 分 K；下單在 1 分 K |")
A(f"| 出現次數 | MC 報表 {first_mc:%Y-%m-%d}～{last_mc:%Y-%m-%d} 共 {len(g)} 組；2025–2026 共 {s26['交易組數']} 組 |")
A("| 自由參數 | 11 個和 v0.0.4 原始預設不同（10 個是 v0.0.11 的值，加上 `BEOn` 保本開關）；已全部寫成程式預設值 |")
A("| 流程位置 | ✅ 規則寫成程式（v0.0.3–v0.0.12）｜✅ Python 與 MC 逐組對上（72 組）｜✅ 第二口保本 MC 證實（v0.0.12）｜"
  "✅ 參數凍結（12/5）｜✅ 降低操作週期、改快停損研究結案（12/5，不採用）｜⏳ 前瞻追蹤（12/7 08:45 起）｜"
  "⏳ 盤中 2 ATR 安全網（待你決定）｜⏳ 上線前清單（口數、帳戶停用線、TG 警報）｜⏳ 實盤 |")
A("| 規格全文 | `HAMMER_V011_logic_spec_20261203.md`（A–H 逐條）＋`HAMMER_V012_logic_spec_20261205.md`（新增的保本 E3）；"
  "本檔把兩份合成一份 |")
A(f"| 程式 | `scripts/research/rebound_20261127/Hammer_Long_v0.0.12.txt`（SHA-256 前 16 碼 `{sha(CODE)[:16]}`，純 ASCII）；"
  "研究用，不在 `strategies/live/` |")
A("")
A("# 重點說明")
A("")
A("**一句話：60 分 K 跌了一段、趨勢不是往上時，出現一根放量、下引線夠長的槌子，就在下一分鐘開盤買 2 口；"
  "收盤跌破槌子下引線 1/3 就全部出；站上 5 根均線先出 1 口，剩下 1 口放到跌之前的高點；"
  "如果第一口出場有賺，第二口在 60 分 K 收盤跌回進場價以下就出（保本）。**")
A("")
A("和相近做法的分界：")
A("")
A("| 相近做法 | 和 L7 的差別 |")
A("|---|---|")
A("| 一般「跌深就買」 | L7 一定要等到止跌的那根 K（槌子＋放量）才進場，不是看跌幅就買 |")
A("| 盤中搶反彈（11/27–28 研究，已結案） | 那 14 種做法用 1 分 K 與緊停損，都沒有優勢；L7 用 60 分 K 判斷、停損只看 60 分收盤 |")
A("| 同一套規則搬到 15／30 分 K（12/5 研究，已結案） | 14 種做法裡 13 種比 60 分 K 差；15 分 K 每組毛利付不起每組約 20 點成本 |")
A("")
A("實測數字（MC 凍結報表，大台 2 口、本金 200 萬、扣滑價每口每邊 1,000 元）：")
A("")
A("| 期間 | 組數 | 勝率 | 合計點數 | 年化報酬率 | 獲利因子 | 最大回撤（平倉後） | 扣掉最大一筆 |")
A("|---|---|---|---|---|---|---|---|")
A(perf_row("2025–2026", s26, y26))
A(perf_row("2020 起", s20, y20))
A("")
A(f"- MC 盤中最大策略虧損（含持倉中的浮動損益）：{n0(-MC_MAXDD)} 元＝{n0(maxdd_pts)} 點＝200 萬的 {maxdd_pct:.2f}%。")
A("- 逐年（點）：" + "、".join(f"{y} {sgn0(v)}" for y, v in yr.items()) + "。")
A(f"- **2020 年以來的獲利 {share26:.1f}% 來自 2026 年**（{n0(y2026)} ÷ {n0(tot20)}）；2020–2025 六年合計 {sgn0(pre26)} 點。")
A(f"- 夜盤 {n_cnt} 組 {sgn0(n_sum)} 點、日盤 {d_cnt} 組 {sgn0(d_sum)} 點；"
  f"賺錢組持倉中位數 {hold_w:.0f} 分、賠錢組 {hold_l:.0f} 分。")
A("- 出場方式（2020 起 72 組）：" + "；".join(
    f"{EXIT_ZH[k]} {int(r['count'])} 組 {sgn0(r['sum'])}" for k, r in ex.iterrows()) + "。")
A("")
A("**v0.0.11 → v0.0.12（只加第二口保本）MC 前後對照**（變化率由程式計算，虧損類負數＝虧損變小）：")
A("")
A("| 期間 | 指標 | v0.0.11 | v0.0.12 | 變化率 |")
A("|---|---|---|---|---|")
for lab, k, o, n, r in cmp_rows:
    if k in ("勝率 %", "年化報酬率 % 大台 2 口／本金 200 萬"):
        fo, fn = f"{o:.1f}%" if k == "勝率 %" else f"{o:.2f}%", f"{n:.1f}%" if k == "勝率 %" else f"{n:.2f}%"
    elif k == "獲利因子":
        fo, fn = f"{o:.2f}", f"{n:.2f}"
    else:
        fo, fn = n0(o), n0(n)
    kk = {"勝率 %": "勝率", "年化報酬率 % 大台 2 口／本金 200 萬": "年化報酬率", "最大回撤點數（平倉後）": "最大回撤（平倉後，點）",
          "合計點數": "合計點數", "扣掉最大一筆後點數": "扣掉最大一筆（點）", "最大一筆虧損點數": "最大一筆虧損（點）"}.get(k, k)
    A(f"| {lab} | {kk} | {fo} | {fn} | {r} |")
A("")
A(f"- 72 組裡只有 2 組結果不同；保本實際出場 {int(be_row['count'])} 組、合計 {sgn0(be_row['sum'])} 點"
  "（2026-10-15 那組 −292 → +49 點是主要差異）。MC 全期淨利 1,970,000 → 2,034,400 元（+3.3%）。")
A("")
A("為什麼這樣定義：")
A("")
A("- 進場條件（下跌、趨勢、槌子、放量、最小尺寸）的對照量測沿用 `HAMMER_V011_SUMMARY_20261203.md` 第二節（v0.0.12 沒改這些條件，數字不重複）。")
A("- 保本與停損的選法，下面是研究過、比較後**不採用**的方向（2025–2026 合計點數對各自基準的變化率，Python 推論；基準：保本與停損對 v0.0.11、週期對 v0.0.12）：")
A("")
A("| 類別 | 做法 | 合計點數變化率 |")
A("|---|---|---|")
FAM_ZH = {"BE": "保本其他 5 種", "STOP": "停損改快／加防線", "TF": "降低操作週期"}
for fam, keys in REJ:
    for k in keys:
        A(f"| {FAM_ZH[fam]} | {cl26.loc[k, 'name']} | {fr(cl26.loc[k, 'chg_pct'])} |")
A("")
A("- 採用的保本（第二口停在進場價、60 分 K 收盤破就出）：Python +3.6%，MC +3.6%（2025–2026 合計 9,593 → 9,934 點）。")
A("- 降低操作週期只有「60 分 K 起點 +15 分」贏（+4.6%），但同一套規則挪 +30 分就 −158.1%，代表結果靠 K 棒切點運氣，不採用。")
A("- 2 ATR 安全網 0.0%：2025–2026 沒有一組碰到，等於純保險。壓力測試：持倉中碰到 2024-08-05 那種一小時跌 4.07% 的 K 棒，"
  "沒有安全網單筆最多虧本金 34.2%，有安全網最多 13.7%（大台 2 口／200 萬，`L7_STOP_RESULT_20261204.md` 第四節）。")
A("")
A("# 圖形示意圖說明")
A("")
A("```")
A(" 價格")
A("   │  H5 ← 進場前 5 根 60 分 K 的最高點（第 2 口目標價＝H5＋1 點）")
A("   │   ┃")
A("   │   ┃┃         一波下跌：訊號前 1 根收盤 < 前 5 根收盤，跌幅 > 0.3%")
A("   │    ┃┃┃")
A("   │      ┃┃      ┌── 槌子（訊號 K，60 分）")
A("   │       ┃┃     │   上引線 ≤ 實體")
A("   │             ┌┴┐  實體 ≥ 1 點（紅黑都可以）")
A("   │             └┬┘ ← BL＝實體下緣＝min(開, 收)")
A("   │   E ─ ─ ─ ─ ─│─ ─ ← 進場價（第一口均線出場有賺之後，第 2 口的保本線：60 分收盤 ≤ E 就出）")
A("   │              │")
A("   │   SL ────────┼── ← 停損價＝BL − 下引線 × 1/3（捨去到整數）")
A("   │              │      下引線 ≥ 實體 × 1，而且 ≥ 收盤 × 0.3%")
A("   │              ┴  ← L＝最低點")
A("   └──────────────────────────────────────── 時間")
A("```")
A("")
A("- 進場價 E＝槌子收盤後下一分鐘的開盤價，通常在槌子收盤附近（示意圖把它畫在實體下緣上方）。")
A("")
A("讀圖四個重點：")
A("")
A("1. **先看跌勢**：槌子前面要是一段跌（前 1 根收盤比前 5 根低 0.3% 以上），而且 40 根均線沒有往上、5／10／20 均線不是多頭排列。")
A("2. **再看槌子本身**：下引線要長（至少和實體一樣長，而且至少是價格的 0.3%，4 萬點時是 120 點），上引線不能比實體長。")
A("3. **再看量**：這根 60 分 K 的量，要是前 10 天同一個時段（例如都是 16:00 收盤那根）中位數的 1.25 倍以上。")
A("4. **進場後看保本線**：第一口站上 5 根均線出場、而且出場價高於進場價之後，第二口只要 60 分 K 收盤跌回進場價（含相等）就出。")
A("")
A("紅黑兩種外觀都算：")
A("")
A("| 外觀 | 實體下緣 BL | 下引線 |")
A("|---|---|---|")
A("| 收紅（收 > 開） | 開盤價 | 開盤價 − 最低 |")
A("| 收黑（收 < 開） | 收盤價 | 收盤價 − 最低 |")
A("")
A("線上圖鑑：Hammer candlestick（https://www.investopedia.com/terms/h/hammer.asp）。")
A("")
A("# 操作邏輯")
A("")
A("**盤面意義**：一段下跌後，60 分 K 盤中被殺低又被買回（長下引線），而且這個時段的量明顯比平常大，代表低檔有人接。"
  "策略賭的是這根 K 之後會反彈回到跌之前的高點附近；第一口先落袋，第二口若已經有賺就不讓它變成賠錢單。")
A("")
A("觸發與出場的每個細節（全部照 v0.0.12 程式，括號是參數名或出場名）：")
A("")
A("| 項目 | 釘死的做法 |")
A("|---|---|")
A("| 判斷時間點 | 60 分 K 收盤那一分鐘判斷；下一分鐘開盤市價買 2 口（`EntryQty` 2）。例：10:45 收的槌子 → 10:46 買 |")
A("| 一波下跌 | 訊號前 1 根收盤 < 前 5 根收盤（`WaveLen` 5），跌幅 > 0.3%（`FadeDropPct`）；剛好等於 0.3% 不算 |")
A("| 同一波只進一次 | 進場後，要等「前 1 根收盤 < 前 5 根收盤」不成立過一次，才算新的一波；停損或獲利出場都一樣 |")
A("| 趨勢 | 訊號前 40 根收盤均線 ≤ 7 根前的 40 根均線（相等算通過），而且 5／10／20 均線不是「5 > 10 > 20」（`TrendMode` 4） |")
A("| 槌子 | 實體 ≥ 1 點；紅黑都做；下引線 ≥ 實體 × 1（`WickMult`）；上引線 ≤ 實體 × 1（`UpperMaxRatio`）；"
  "下引線 × 100 ≥ 0.3 × 收盤（`MinWickPct`）；相等都算通過 |")
A("| 放量 | 本根量 ÷ 前 10 天同一收盤時間那根量的中位數 ≥ 1.25（`VolMode` 3、`VolLen` 10、`VolMult` 1.25）；某個時段還沒累積滿 10 天前不出訊號 |")
A("| 支撐 | 關（`KeyMode` 0） |")
A("| 不進場的時間 | 每盤最後一根（13:45、05:00 收盤）的訊號不做；離下一次清倉不足 60 分不做（`MinHoldToFlat` 60，等於 12:45、04:00 收的訊號不做）；清倉時段內不做 |")
A("| 進場即無效 | 成交那一分鐘的開盤 ≤ 停損價，或目標價 ≤ 開盤 + 5 點 → 下一分鐘全出（`HM_Invalid`） |")
A("| 停損 | 停損價＝實體下緣 − 下引線 × 1/3，捨去到整數。**只看 60 分 K 收盤**：收盤 ≤ 停損價 → 下一分鐘市價全出（`HM_CloseStop`）；盤中跌破但收回不出（`StopMode` 0） |")
A("| 跌破前一根低點 | 持倉第 2 根 60 分 K 起，收盤 ≤ 前一根最低 → 下一分鐘市價全出（`HM_LowBreak`） |")
A("| 移動停損 | 不用（`MoveBar` 9999） |")
A("| 第一次停利 | 60 分收盤 > 5 根收盤均線（含當根）→ 下一分鐘市價出 1 口（`HM_MAHalf`），只做一次 |")
A("| 第二次停利 | 出 1 口之後，剩下 1 口掛限價在「訊號前 5 根 60 分 K 最高點 + 1 點」（`HM_Target`） |")
A("| **保本（v0.0.12 新增）** | 啟動：第一口 `HM_MAHalf` 成交那一分鐘的開盤價 **高於** 進場價（等於或低於不啟動）。"
  "保本價＝進場價本身（不加滑價、不加點數）。只在每根 60 分 K 收盤看，第一次檢查是均線出場之後的下一根 60 分 K 收盤；"
  "收盤 ≤ 進場價 → 下一分鐘開盤市價，剩下的口數全出（`HM_BE60`）。盤中跌破但收盤收回不出（`BEOn` true） |")
A("| 出場優先順序 | 收盤前／結算清倉 > 進場失效 > 收盤停損 > 跌破前一根低點 > 保本 > 目標價限價單；保本出場那一根不掛目標單 |")
A("| 收盤前清倉 | 13:40–13:44、04:55–04:59 每分鐘市價賣到空手；結算日 12:50–13:00（`HM_Flat`）。不留倉過盤 |")
A("| 斷線保護 | 1 分 K 中間空了超過 60 分鐘 → 下一分鐘全出；任何市價全出後一分鐘檢查，還有部位就再送一次 |")
A("")
A("**保本不會啟動的情況**：第一口均線出場價 ≤ 進場價；第一口還沒均線出場，兩口就先被停損、跌破前低或清倉一起出；`BEOn` 設成 false（＝完全等於 v0.0.11，MC 兩份報表逐筆證實）。")
A("")
A("## ⚠️ 目前不能做的事")
A("")
A(f"- **不能說這支策略在 2026 年以外有優勢**：2020–2025 六年合計 {sgn0(pre26)} 點，2020 年以來 {share26:.1f}% 的獲利來自 2026 年。")
A(f"- **不能把 {s26['年化報酬率 % 大台 2 口／本金 200 萬']:.2f}% 當成未來的預期報酬**：參數是在 2025–2026 上選出來的（L7 累計試驗 1,749 組設定），只有凍結後的前瞻資料能證明。")
A("- **不能上實盤**：口數與帳戶停用線還沒定；盤中沒有任何保命停損（停損只看 60 分收盤），2026/11/19 那筆一次虧 1,092 點；斷線只有 MC 端的保護。")
A("- **不能改參數救前瞻**：前瞻不通過就照實寫、回到研究；要改任何一項，先寫你的裁決，凍結重新開始。")
A("- **不能把 Python 數字當 MC 證據**：保本以外的研究數字（上表「不採用」）都是 Python 推論；只有 MC 報表算證據。")
A("")
A("# 程式碼邏輯")
A("")
A("這是規格整理，程式本體是 `Hammer_Long_v0.0.12.txt`（研究用，MC 12/5 14:46:21 編譯成功，MC 內 `.el` 和交付檔相同；**不是上架策略，沒有放進 `strategies/live/`**）。下面段號對應程式內的段落。")
A("")
A("```")
A("{ 1. 每分鐘：時鐘、清倉時段、結算日（第 3 個星期三或之後的第一個交易日） }")
A("NoEntryZone = 在清倉時段或檢查分鐘")
A("TooLate     = 進場到下一次清倉開始 < MinHoldToFlat(60) 分鐘")
A("")
A("{ 2. 60 分 K 剛收盤（NewD2Bar） }")
A("DownWave  = Close[1] of Data2 < Close[5] of Data2")
A("DropPct   = (Close[5] - Close[1]) / Close[5] * 100           { > FadeDropPct 0.3 }")
A("SlopeFlat = Sum(Close[1..40]) <= Sum(Close[8..47])            { TrendLen 40, TrendShift 7 }")
A("MaBull    = MA5 > MA10 > MA20（都不含訊號 K）")
A("TrendOK   = SlopeFlat and not MaBull                         { TrendMode 4 }")
A("VolRatio  = Ticks(訊號 K) / 中位數(前 10 天同一收盤時間的 Ticks)  { >= 1.25 }")
A("Body = |C - O|;  Lower = min(O,C) - L;  Upper = H - max(O,C)")
A("HammerOK  = Body >= 1 and Lower >= 1 * Body and Upper <= 1 * Body")
A("            and Lower * 100 >= 0.3 * C")
A("Stop      = IntPortion(min(O,C) - Lower * 0.3333333)")
A("Target    = Highest(High[1..5] of Data2)")
A("Signal    = DownWave and DropPct > 0.3 and TrendOK and HammerOK and VolRatio >= 1.25")
A("if 空手 and Signal and 這一波還沒進過 and 不是 13:45/05:00 那根 and not NoEntryZone and not TooLate")
A("    then Buy 2 contracts next bar at market;  BEEntry = 成交那分鐘 Open")
A("")
A("{ 3. 持倉中，每根 60 分 K 收盤 }")
A("if C <= Stop                          then 全出（HM_CloseStop）")
A("else if 持倉第 2 根起 and C <= L[1]      then 全出（HM_LowBreak）")
A("else if BEArmed and C <= BEEntry        then 剩下全出（HM_BE60）            { v0.0.12 新增 }")
A("else if 第一次 C > MA5（含當根）       then 出 1 口（HM_MAHalf），剩下 1 口掛 Target + 1 點限價（HM_Target）")
A("BEArmed = BEOn and HM_MAHalf 成交那分鐘 Open > BEEntry          { 均線出場後才可能變 true }")
A("")
A("{ 4. 每分鐘 }")
A("成交那分鐘 Open <= Stop 或 Target <= Open + 5 → 全出（HM_Invalid）")
A("清倉時段、斷線 > 60 分 → 全出（HM_Flat）；全出後一分鐘檢查，沒出清再送一次")
A("```")
A("")
A("## 自由參數盤點（和 v0.0.4 原始預設不同的 11 個；v0.0.12 程式已把它們寫成預設值）")
A("")
A("| 段 | 參數 | v0.0.4 原始預設 | v0.0.12 定案值 | 誰定的 |")
A("|---|---|---|---|---|")
PAR_TAB = [("2 支撐", "KeyMode", "2", "12/3 最佳化起點就關掉"), ("2 放量", "VolMode", "1", "12/3 反查漏掉的大反彈後新增"),
           ("2 放量", "VolLen", "14", "最佳化 A（選法寫死）"), ("2 放量", "VolMult", "1.5", "最佳化 A"),
           ("2 下跌", "FadeDropPct", "0.3763", "最佳化 A"), ("2 槌子", "WickMult", "2", "最佳化 B"),
           ("2 趨勢", "TrendLen", "20", "最佳化 C"), ("2 趨勢", "TrendShift", "5", "最佳化 C"),
           ("2 槌子", "MinWickPct", "0", "v0.0.11 第 1 步（標準開跑前寫死）"),
           ("3 停損", "MoveBar", "2", "v0.0.11 第 6 步（用 2020–2024 判定）"),
           ("3 保本", "BEOn", "（沒有）", "你 12/4「照建議」、12/5「換成 v0.0.12」")]
for seg, k, old, who in PAR_TAB:
    A(f"| {seg} | `{k}` | {old} | {vals[k]} | {who} |")
A("| 合計 | 11 個 | | | 其餘照原始預設：停損 1/3、5 均線出 1 口、前 5 根高點目標、紅黑都做、上引線 ≤ 1 倍、`MinHoldToFlat` 60 |")
A("")
A("## 尚未完成")
A("")
A("- 前瞻追蹤：12/7 08:45 起，期中 10 組、正式 20 組或 2027-06-30（先到者）；通過＝合計 > 0、勝率 ≥ 50%、獲利因子 ≥ 1.5、平倉後 MDD ≤ 1,638 點；"
  "立即停止＝任何一筆虧損 > 1,092 點或前瞻 MDD > 2,322 點（`HAMMER_V012_FREEZE_20261205.md`）。")
A(f"- 目前前瞻狀態：{status_line.strip('*')}")
A("- 盤中 2 ATR 安全網：待你決定要不要在 12/7 開盤前寫進 MC（研究版、預設關；寫了要 pl_lint、PLEditor 編譯、你的 MC 報表對帳，才決定是否凍結成 v0.0.13）。")
A("- 口數、帳戶停用線、TG 警報、券商端停損都還沒做。")
A("- 原文 F7（移動停損改成 1/3、2/3）、F8（槌子後盤整）沒有定義、沒有寫程式。")
A("- 原文 G1「MDD 等於 1 口保證金」：1 口保證金金額待確認，沒有寫成檢查。")
A("- 12/4 機構審查對前瞻標準的意見仍未裁決（`HAMMER_V011_FREEZE_20261203.md` 的 12/4 段）。")
A("")
A("# 附錄 A｜定案檔案清單（SHA-256 由程式當場計算，和凍結紀錄逐一相同）")
A("")
A("| 用途 | 檔案 | SHA-256 前 16 碼 |")
A("|---|---|---|")
USE = {CODE: "MC 程式（定案）", PYREF: "Python 對照引擎（凍結）", BASE_T: "凍結基準逐組（Python）",
       BASE_L: "凍結基準逐筆出場（Python）", XLS: "MC 凍結報表（證據）"}
for key, path, h in hash_rows:
    A(f"| {USE[path]} | `{path.relative_to(ROOT).as_posix()}` | `{h[:16]}` |")
A("")
A("| 文件 | 位置 |")
A("|---|---|")
A("| 凍結紀錄（凍結內容、前瞻標準） | `docs/research/rebound_20261127/HAMMER_V012_FREEZE_20261205.md` |")
A("| 規格全文（A–H 逐條、版本紀錄 v0.0.1–v0.0.11） | `docs/research/rebound_20261127/HAMMER_V011_logic_spec_20261203.md` |")
A("| 規格全文（保本 E3、v0.0.12 版本紀錄） | `docs/research/rebound_20261127/HAMMER_V012_logic_spec_20261205.md` |")
A("| 保本前後 MC 完整比對 | `docs/research/rebound_20261127/L7_BE60_MC_COMPARE_20261205.md` |")
A("| 12/4–12/5 研究結案統整（保本、停損週期、降週期） | `docs/research/rebound_20261127/L7_CLOSEOUT_20261205.md` |")
A("| 12/5 優化報告（可上傳版） | `docs/research/rebound_20261127/L7_DAY_REPORT_20261205.md` |")
A("| 前瞻程式／帳本／狀態 | `scripts/research/rebound_20261127/l7_v0012_forward.py`；`docs/research/rebound_20261127/l7_v0012_forward/` |")
A("")
A("# 附錄 B｜怎麼驗證這份文件")
A("")
A(f"- 產生程式：`scripts/research/rebound_20261127/l7_final_v0012_20261206.py`（閱讀版 `.py.txt`）；自我檢查 {len(CHECKS) + 3} 項。")
A("- 數字來源：MC 凍結報表（72 組逐組讀出）；同一套統計對帳保本前後比對 CSV 的「保本後」，變化率重算對帳；"
  "不採用方向的變化率對帳結案統整 CSV；72 組逐組對 Python 凍結基準（點數與出場方式都相同）。")
A("- 只讀不改：執行前後所有輸入檔雜湊相同。")
A("")

text = "\n".join(L) + "\n"
heads = [ln for ln in text.splitlines() if ln.startswith("# ")]
check("五段標題順序正確（標題／重點說明／圖形示意圖說明／操作邏輯／程式碼邏輯）",
      heads[:5] == ["# 標題", "# 重點說明", "# 圖形示意圖說明", "# 操作邏輯", "# 程式碼邏輯"], str(heads[:5]))
check("文件沒有 nan／None／hyphen 負號數字", not re.search(r"\bnan\b|None|(?<![\w-])-\d", text.replace("```", "")),
      "")
after = {p: sha(p) for p in INPUTS}
check("所有輸入檔執行前後雜湊相同（只讀不改）", before == after, f"{len(INPUTS)} 個")

OUT.write_text(text, encoding="utf-8", newline="\n")
ok = all(c[1] for c in CHECKS)
print(f"輸出：{OUT.relative_to(ROOT).as_posix()}（{len(text.splitlines())} 行，SHA-256 {sha(OUT)[:16]}）")
if not ok:
    print(f"L7_FINAL_V0012 失敗：{sum(not c[1] for c in CHECKS)} 項沒過")
    sys.exit(1)
print(f"L7_FINAL_V0012 完成：自我檢查 {len(CHECKS)} 項全部通過")
