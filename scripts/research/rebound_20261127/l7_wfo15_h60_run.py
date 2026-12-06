"""L7_ReboundLong 自我相似 15 分 walk-forward，MinHoldToFlat 60 版（Willy 12/5「再跑 MinHold60 walk-forward」）。
由 l7_wfo15_run.py 複製，只改 MinHoldToFlat 60、輸出位置、對帳檢查（c000＝h60 對帳組、接上 Willy MC 最佳化報表）。
設計與檢查（跑之前寫好）：docs/research/rebound_20261127/L7_MULTISCALE_LENS_20261205.md 第 8、10 節。
5 個參數 324 組（MC 輸入名稱相同）；訓練 12 個月選參數（平台分數）、下一季實測，一路滾動。描述表，不判通過。
執行（任何資料夾都可以，約 30–60 分鐘；中斷後重跑會接著跑沒跑完的組）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_wfo15_h60_run.py"
預期最後一行：L7_WFO15_H60_RUN 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/l7_tf/wfo15_h60/（WFO15_*.csv、全部交易 csv.gz）、L7_WFO15_H60_DATA_20261205.md
"""
import hashlib
import itertools
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
OUT = DOC / "l7_tf/wfo15_h60"
H60_C000 = DOC / "l7_tf/wfo15/diag/h60_c000"
MC = DOC / "mc_reports/20261205_1649_wfo15_grid324_optimization.csv"
RUNS = OUT / "runs"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
ENGINE = HERE / "l7_tf_ref.py"
BASE_T = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
BASE_L = DOC / "l7_v0012_forward/FREEZE_BASELINE_legs.csv"
SS = DOC / "l7_tf/selfsim"
SHA = {RAW: "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a",
       HERE / "Hammer_Long_v0.0.12.txt": "01161a2da4e26df419cf017a024ec10a69c50686efc6353a0d24b72288b475e7",
       HERE / "l7_v0012_ref.py": "b6c462094e8aeedcf2e34641970e477913628544d8d4144e65952ead46e65e93",
       BASE_T: "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21",
       BASE_L: "e8fc0ee373f073d87e1c74aa25f858edf32fcb6c2e87b9f81e8357016c407381",
       ENGINE: "6bb4e2d104d4f910f7d61d45916bd786b425af69271297534ef7a6597c065de7",
       MC: "117ab6d0dccc38c129a7e810c7b253838c659f668974eec5f52f9f84aae7a2e7"}
# v0.0.12 凍結參數＋自我相似 15 分（第 6 節）；格子裡的 5 個參數會蓋掉這裡的值
BASE = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
            WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999,
            BEMode=1, BECheck=3, BEProfit=1, BlockMinutes=15, MinHoldToFlat=60, SigMode=0)
# 格子（第 8 節，跑前寫死）：字串照 MC 起／迄／間距展開
AX = [("MinWickPct", ["0.15", "0.2", "0.25", "0.3"]),
      ("FadeDropPct", ["0.15", "0.3", "0.45"]),
      ("VolMult", ["1.25", "1.75", "2.25"]),
      ("MALen", ["5", "15", "25"]),
      ("TargetLen", ["5", "15", "25"])]
SHAPE = tuple(len(v) for _, v in AX)
GRID = list(itertools.product(*[v for _, v in AX]))          # 格子順序＝第一組是自我相似版
CID = [f"c{i:03d}" for i in range(len(GRID))]
WORKERS = 8
MIN_TRAIN_N = 8
P25 = pd.Timestamp("2025-01-01")
P19 = pd.Timestamp("2019-01-01")
P20 = pd.Timestamp("2020-01-01")
CUT = pd.Timestamp("2026-06-30 23:59")
QS = pd.date_range("2019-01-01", "2026-10-01", freq="QS")      # 32 個實測季的開始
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
    return "—" if isinstance(x, float) and (math.isnan(x) or math.isinf(x)) else f"{x:,.0f}".replace("-", "−")


def f1(x):
    return "—" if isinstance(x, float) and (math.isnan(x) or math.isinf(x)) else f"{x:,.1f}".replace("-", "−")


def f2(x):
    return "—" if isinstance(x, float) and math.isnan(x) else ("∞" if math.isinf(x) else f"{x:.2f}")


def label(i):
    return "／".join(GRID[i])


def run_ok(rc, so):
    return rc == 0 and so.count("持倉不為零：0 次") == 3 and "全部停損出場都出清：通過" in so


for p, h in SHA.items():
    check(f"開始：{p.name} 雜湊", sha(p) == h, h[:8])
check("格子 324 組、第一組＝自我相似 15 分 (0.15, 0.15, 1.25, 5, 5)", len(GRID) == 324 and GRID[0] == ("0.15", "0.15", "1.25", "5", "5"))

# ---- 324 組全期回測（中斷可接續：有 ok.flag 的組不重跑）----
RUNS.mkdir(parents=True, exist_ok=True)
jobs = [i for i in range(len(GRID)) if not (RUNS / CID[i] / "ok.flag").exists()]
print(f"要跑 {len(jobs)} 組（已完成 {len(GRID) - len(jobs)} 組），同時 {WORKERS} 個", flush=True)
running, bad = [], []
t0 = time.time()
n_done = 0
while jobs or running:
    while jobs and len(running) < WORKERS:
        i = jobs.pop(0)
        kv = {**BASE, **{k: GRID[i][a] for a, (k, _) in enumerate(AX)}}
        args = [sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW), *[f"{k}={v}" for k, v in kv.items()],
                f"tag=wfo15_h60/runs/{CID[i]}"]
        running.append((i, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)))
    for i, pr in list(running):
        if pr.poll() is not None:
            so, se = pr.communicate()
            so, se = so.decode("utf-8", "replace"), se.decode("utf-8", "replace")
            running.remove((i, pr))
            n_done += 1
            if run_ok(pr.returncode, so):
                line = next((x for x in so.splitlines() if x.startswith("全期：")), "")
                (RUNS / CID[i] / "ok.flag").write_text(label(i) + "\n" + line + "\n", encoding="utf-8")
            else:
                bad.append((CID[i], se[-600:]))
            el = time.time() - t0
            print(f"[{n_done}] {CID[i]} {label(i)} {'完成' if run_ok(pr.returncode, so) else '失敗'}｜"
                  f"已 {el / 60:.1f} 分，預估剩 {el / n_done * (len(jobs) + len(running)) / 60:.1f} 分", flush=True)
    time.sleep(0.5)
check("324 組全部正常結束（清倉、結算日、停損出清檢查都過）",
      not bad and all((RUNS / c / "ok.flag").exists() for c in CID), str(bad[:2]))

# ---- 檢查 1：第一組＝自我相似 15 分逐位元組 ----
check("c000 (0.15, 0.15, 1.25, 5, 5)＝第 9 節對帳用 MinHold60 c000：trades.csv 逐位元組相同",
      (RUNS / "c000/trades.csv").read_bytes() == (H60_C000 / "trades.csv").read_bytes())
check("c000＝第 9 節對帳用 MinHold60 c000：exit_legs.csv 逐位元組相同",
      (RUNS / "c000/exit_legs.csv").read_bytes() == (H60_C000 / "exit_legs.csv").read_bytes())

# ---- 合併全部交易 ----
COLS = ["entry_time", "entry", "exit_time", "exits", "gross_pts", "net_pts", "sig_time", "sig_low"]
parts = []
for i, c in enumerate(CID):
    t = pd.read_csv(RUNS / c / "trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time", "sig_time"])[COLS]
    t.insert(0, "combo", c)
    parts.append(t)
ALL = pd.concat(parts, ignore_index=True)
TR = {c: g.reset_index(drop=True) for c, g in ALL.groupby("combo", sort=False)}
for c in CID:
    TR.setdefault(c, ALL.iloc[0:0])
# ---- 檢查（第 10 節 2）：2020 年 1 月沒有交易的組，MC＝Python ----
mcr = pd.read_csv(MC)
mcr.columns = [c.replace(" (Hammer_Long_v0.0.12)", "") for c in mcr.columns]
mkey = {tuple(round(float(x), 4) for x in r_): k for k, r_ in enumerate(mcr[[k for k, _ in AX]].to_numpy().tolist())}
MCM = []
for i, c in enumerate(CID):
    r_ = mcr.iloc[mkey[tuple(round(float(x), 4) for x in GRID[i])]]
    t = TR[c][TR[c].entry_time >= P20]
    jan = int((t.entry_time < pd.Timestamp("2020-02-01")).sum())
    legs = int((t.exits.str.count(r"\+") + 1).sum())
    MCM.append(dict(combo=c, jan=jan, same=float(r_["Net Profit"]) == float(t.net_pts.sum()) * 200 and int(r_["Total Trades"]) == legs))
MCM = pd.DataFrame(MCM)
nj = MCM[MCM.jan == 0]
check("第 10 節檢查 2：2020/1 月沒有交易的組，MC 淨利＝Python×200、MC 筆數＝Python 出場筆數", bool(nj.same.all()),
      f"{int(nj.same.sum())}／{len(nj)} 組相同；2020/1 月有交易的 {int((MCM.jan > 0).sum())} 組中相同 {int(MCM[MCM.jan > 0].same.sum())} 組")
V12 = pd.read_csv(SS / "reg60/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time", "sig_time"])
WARM = pd.Timestamp("2020-01-30 16:01")
check("v0.0.12 對照：2020 年起扣掉已知暖機單 2020-01-30 16:01＝MC 凍結報表 72 組（MC 圖表從 2020 起、1 月有暖機）",
      int(((V12.entry_time >= P20) & (V12.entry_time != WARM)).sum()) == 72, f"{int((V12.entry_time >= P20).sum())} 組含暖機單")


# ---- walk-forward ----
def neighbours(idx):
    out = []
    for a in range(len(SHAPE)):
        for d in (-1, 1):
            j = list(idx)
            j[a] += d
            if 0 <= j[a] < SHAPE[a]:
                out.append(tuple(j))
    return out


IDX = [np.unravel_index(i, SHAPE) for i in range(len(GRID))]
NB = [[np.ravel_multi_index(j, SHAPE) for j in neighbours(IDX[i])] for i in range(len(GRID))]
ent = ALL.entry_time.to_numpy()
ext = ALL.exit_time.to_numpy()
cidx = ALL.combo.str[1:].astype(int).to_numpy()
net = ALL.net_pts.to_numpy(float)
qrows, picks = [], {}
for k, S in enumerate(QS):
    E = QS[k + 1] if k + 1 < len(QS) else pd.Timestamp("2027-01-01")
    A = S - pd.DateOffset(months=12)
    m_tr = (ent >= np.datetime64(A)) & (ext < np.datetime64(S))
    score = np.bincount(cidx[m_tr], weights=net[m_tr], minlength=len(GRID))
    ntr = np.bincount(cidx[m_tr], minlength=len(GRID))
    plat = np.array([(score[i] + score[NB[i]].sum()) / (1 + len(NB[i])) for i in range(len(GRID))])
    elig = ntr >= MIN_TRAIN_N
    row = dict(q=f"{S.year}Q{(S.month - 1) // 3 + 1}", start=S, end=E, train_from=A,
               train_max_exit=pd.Timestamp(ext[m_tr].max()) if m_tr.any() else pd.NaT)
    for nm, sc in (("main", plat), ("raw", score)):
        s = np.where(elig, sc, -np.inf)
        b = int(np.argmax(s))
        trade = bool(elig.any()) and s[b] > 0
        t = TR[CID[b]]
        oos = t[(t.entry_time >= S) & (t.entry_time < E)] if trade else t.iloc[0:0]
        row.update({f"{nm}_combo": CID[b] if trade else "", f"{nm}_params": label(b) if trade else "不交易",
                    f"{nm}_score": float(sc[b]) if trade else math.nan, f"{nm}_train_net": float(score[b]) if trade else math.nan,
                    f"{nm}_train_n": int(ntr[b]) if trade else 0, f"{nm}_oos_n": len(oos), f"{nm}_oos_net": float(oos.net_pts.sum())})
        picks.setdefault(nm, []).append(oos)
    qrows.append(row)
Q = pd.DataFrame(qrows)
check("32 個實測季（2019Q1–2026Q4）", len(Q) == 32 and Q.q.iloc[0] == "2019Q1" and Q.q.iloc[-1] == "2026Q4")
check("檢查 2：每一季選參數只用到實測季開始前已出場的交易", bool((Q.train_max_exit.dropna() < Q.start[Q.train_max_exit.notna()]).all()),
      f"最晚出場與實測季開始的最小間隔 {(Q.start - Q.train_max_exit).min()}")
WF = {nm: pd.concat(v, ignore_index=True).sort_values("entry_time", kind="stable").reset_index(drop=True) for nm, v in picks.items()}
OVL = {}
for nm in WF:
    w = WF[nm]
    OVL[nm] = int((w.entry_time.iloc[1:].to_numpy() < w.exit_time.iloc[:-1].to_numpy()).sum()) if len(w) > 1 else 0
    print(f"{nm}：實測 {len(w)} 組；換季時和前一組持倉重疊 {OVL[nm]} 組（描述，不刪）", flush=True)

# ---- 檢查：被選最多次的組，截到 2026-06-30 重跑（防前視）----
most = Q.main_combo[Q.main_combo != ""].value_counts()
mc = most.index[0] if len(most) else "c000"
mi = CID.index(mc)
rw = pd.read_csv(RAW, skipinitialspace=True, usecols=[0, 1])
raw_ts = pd.to_datetime(rw.iloc[:, 0] + " " + rw.iloc[:, 1].str[:5], format="%Y/%m/%d %H:%M")
last = int(np.searchsorted(raw_ts.to_numpy(), np.datetime64(CUT), side="right")) - 1
tmp = Path(tempfile.mkdtemp(prefix="l7wfo_"))
TRF = tmp / "TXF1_1min_to_20260630.txt"
TRF.write_bytes(b"".join(RAW.read_bytes().splitlines(keepends=True)[:last + 2]))
LAST_TR = raw_ts.iloc[last]
check("截斷資料：只到 2026-06-30、和原始檔前段逐位元組相同", RAW.read_bytes().startswith(TRF.read_bytes()), str(LAST_TR))
kv = {**BASE, **{k: GRID[mi][a] for a, (k, _) in enumerate(AX)}}
r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(ENGINE), str(TRF), *[f"{k}={v}" for k, v in kv.items()],
                    "tag=wfo15_h60/trunc"], capture_output=True)
check(f"截斷重跑 {mc} 正常結束", run_ok(r.returncode, r.stdout.decode("utf-8", "replace")), r.stderr.decode("utf-8", "replace")[-400:])
full = pd.read_csv(RUNS / mc / "trades.csv", encoding="utf-8-sig", parse_dates=["exit_time"])
trc = pd.read_csv(OUT / "trunc/trades.csv", encoding="utf-8-sig", parse_dates=["exit_time"])
a = full[full.exit_time < LAST_TR].reset_index(drop=True).astype(str)
b = trc[trc.exit_time < LAST_TR].reset_index(drop=True).astype(str)
check(f"{mc}（{label(mi)}）：截到 2026-06-30 重跑，之前出場的交易逐筆相同", a.equals(b), f"{len(a)} 組")
shutil.rmtree(OUT / "trunc")
shutil.rmtree(tmp)


# ---- 描述表 ----
def stats(t):
    s = t.net_pts.astype(float)
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    gross, cost = float(t.gross_pts.sum()), float((t.gross_pts - t.net_pts).sum())
    n = len(t)
    return dict(n=n, win=100 * float((s > 0).mean()) if n else math.nan, net=float(s.sum()),
                pf=float(s[s > 0].sum() / -s[s < 0].sum()) if (s < 0).any() else (math.inf if n else math.nan),
                mdd=float((np.maximum.accumulate(eq) - eq).max()), worst=float(s.min()) if n else math.nan,
                g_per=gross / n if n else math.nan, c_per=cost / n if n else math.nan, n_per=float(s.sum()) / n if n else math.nan)


PER = {"2025–2026": lambda t: t[t.entry_time >= P25], "2019–2024": lambda t: t[(t.entry_time >= P19) & (t.entry_time < P25)]}
VERS = [("v0.0.12（60 分，固定）", V12), ("自我相似 15 分（固定，MinHold60）", TR["c000"]),
        ("MC 淨利第一 0.3／0.45／1.25／25／25（固定；事後挑，不是樣本外）", TR["c305"]),
        ("walk-forward 15 分（平台分數，主結果）", WF["main"]), ("walk-forward 15 分（只挑最高，描述）", WF["raw"])]
md = ["# L7 自我相似 15 分 walk-forward，MinHoldToFlat 60 版｜描述表（程式產生，勿手改；2026-12-05）", "",
      "- 程式：`scripts/research/rebound_20261127/l7_wfo15_h60_run.py`（引擎 `l7_tf_ref.py`）。Python 推論；324 組全期和 Willy MC 最佳化報表逐組對帳（見檢查）。",
      "- 設計（跑前寫死）：`L7_MULTISCALE_LENS_20261205.md` 第 8、10 節；MinHoldToFlat 60（＝Willy MC 最佳化設定）。訓練 12 個月、實測 1 季、平台分數選參、訓練段至少 8 組，最高分 ≤ 0 該季不交易。",
      "- 口徑：2 口、每口每邊 5 點滑價、點數；實測段＝32 季（2019Q1–2026Q4，資料到 2026/12/5 05:00）。", ""]
srows = []
for pname, cut in PER.items():
    sb = stats(cut(V12))
    md += [f"## {pname}（實測段）", "",
           "| 版本 | 組數 | 勝率 | 淨點 | 和 v0.0.12 比 | 獲利因子 | 平倉 MDD | 最大單筆虧損 | 每組毛利 | 每組成本 | 每組淨利 |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for nm, t in VERS:
        sv = stats(cut(t))
        srows.append(dict(period=pname, version=nm, **sv))
        md.append(f"| {nm} | {sv['n']} | {f1(sv['win'])}% | {f0(sv['net'])} | {'—' if nm.startswith('v0.0.12') else pct(sv['net'], sb['net'])} | "
                  f"{f2(sv['pf'])} | {f0(sv['mdd'])} | {f0(sv['worst'])} | {f1(sv['g_per'])} | {f1(sv['c_per'])} | {f1(sv['n_per'])} |")
    md.append("")
md.append(f"- 換季時新選的組和上一季的持倉重疊：平台分數 {OVL['main']} 組、只挑最高 {OVL['raw']} 組（描述，沒有刪掉）。")

# walk-forward 效率、交易季數
for nm, title in (("main", "平台分數"), ("raw", "只挑最高")):
    tq = Q[Q[f"{nm}_combo"] != ""]
    for pname, sel in (("全部 32 季", Q.start >= P19), ("2025–2026", Q.start >= P25)):
        tqq = tq[sel[tq.index]]
        is_q = tqq[f"{nm}_train_net"].sum() / 4
        wfe = tqq[f"{nm}_oos_net"].sum() / is_q if is_q > 0 else math.nan
        md.append(f"- {title}｜{pname}：交易 {len(tqq)}／{int(sel.sum())} 季；實測淨點 {f0(float(tqq[f'{nm}_oos_net'].sum()))}；"
                  f"訓練段每季平均 {f0(is_q / max(len(tqq), 1))} 點、實測每季平均 {f0(float(tqq[f'{nm}_oos_net'].mean()) if len(tqq) else math.nan)} 點；"
                  f"walk-forward 效率 {f2(wfe)}")
md.append("")

md += ["## 每季選到的參數（MinWickPct／FadeDropPct／VolMult／MALen／TargetLen）", "",
       "| 季 | 平台分數選到 | 平台分數 | 訓練淨點（組數） | 實測組數 | 實測淨點 | 只挑最高選到 | 只挑最高實測淨點 |",
       "|---|---|---|---|---|---|---|---|"]
for r_ in Q.itertuples():
    md.append(f"| {r_.q} | {r_.main_params} | {f0(r_.main_score)} | {f0(r_.main_train_net)}（{r_.main_train_n}） | {r_.main_oos_n} | "
              f"{f0(r_.main_oos_net)} | {r_.raw_params} | {f0(r_.raw_oos_net)} |")
md += ["", "## 每個參數值被選中的次數（平台分數，交易的季）", "", "| 參數 | " + " | ".join(f"值 {j + 1}" for j in range(4)) + " |",
       "|---|---|---|---|---|"]
sel_idx = [CID.index(c) for c in Q.main_combo if c]
for a, (k, vals) in enumerate(AX):
    cnt = [sum(1 for i in sel_idx if GRID[i][a] == v) for v in vals]
    md.append(f"| {k} | " + " | ".join(f"{v}：{n}" for v, n in zip(vals, cnt)) + " |" + " — |" * (4 - len(vals)))

# 全期地形（MC 對帳用）
land = []
for i, c in enumerate(CID):
    t = TR[c]
    t20, t25 = t[t.entry_time >= P20], t[t.entry_time >= P25]
    s20, s25 = stats(t20), stats(t25)
    land.append(dict(combo=c, **{k: GRID[i][a] for a, (k, _) in enumerate(AX)},
                     n_2020=s20["n"], net_2020=s20["net"], ntd_2020=s20["net"] * 200, pf_2020=s20["pf"], mdd_2020=s20["mdd"],
                     n_jan2020=int(((t.entry_time >= P20) & (t.entry_time < pd.Timestamp("2020-02-01"))).sum()),
                     net_jan2020=float(t[(t.entry_time >= P20) & (t.entry_time < pd.Timestamp("2020-02-01"))].net_pts.sum()),
                     n_2526=s25["n"], net_2526=s25["net"], pf_2526=s25["pf"], mdd_2526=s25["mdd"],
                     n_all=len(t), net_all=float(t.net_pts.sum()), picked=int((Q.main_combo == c).sum())))
LAND = pd.DataFrame(land)
pos20, pos25 = int((LAND.net_2020 > 0).sum()), int((LAND.net_2526 > 0).sum())
md += ["", "## 324 組全期地形（2020/1/1–2026/12/5；MC 最佳化對帳用）", "",
       f"- 2020 年起淨點 > 0 的組：{pos20}／324；2025–26 淨點 > 0 的組：{pos25}／324。",
       f"- 2020 年起淨點：中位數 {f0(float(LAND.net_2020.median()))}、最好 {f0(float(LAND.net_2020.max()))}、最差 {f0(float(LAND.net_2020.min()))}。",
       "- MC 淨利（元）＝淨點 × 200；MC 圖表從 2020/1/1 開始時，2020 年 1 月的組可能因暖機少掉（表中另列）。", "",
       "| 排名 | 組 | MinWickPct | FadeDropPct | VolMult | MALen | TargetLen | 2020 起組數 | 2020 起淨點 | MC 淨利（元） | 獲利因子 | 2025–26 淨點 | 2020/1 月組數（淨點） | 被選季數 |",
       "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
show = LAND.sort_values("net_2020", ascending=False, kind="stable").head(10)
extra = LAND[LAND.combo.isin(["c000", mc]) & ~LAND.combo.isin(show.combo)]
rank = LAND.net_2020.rank(ascending=False, method="first").astype(int)
for r_ in pd.concat([show, extra]).itertuples():
    md.append(f"| {rank[r_.Index]} | {r_.combo} | {r_.MinWickPct} | {r_.FadeDropPct} | {r_.VolMult} | {r_.MALen} | {r_.TargetLen} | "
              f"{r_.n_2020} | {f0(r_.net_2020)} | {f0(r_.ntd_2020)} | {f2(r_.pf_2020)} | {f0(r_.net_2526)} | {r_.n_jan2020}（{f0(r_.net_jan2020)}） | {r_.picked} |")

# ---- 存檔 ----
Q.to_csv(OUT / "WFO15_quarters.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(srows).to_csv(OUT / "WFO15_summary.csv", index=False, encoding="utf-8-sig")
LAND.to_csv(OUT / "WFO15_landscape.csv", index=False, encoding="utf-8-sig")
for nm in WF:
    WF[nm].to_csv(OUT / f"WFO15_oos_trades_{nm}.csv", index=False, encoding="utf-8-sig")
ALL.to_csv(OUT / "WFO15_all_trades.csv.gz", index=False, compression="gzip")
chk = pd.read_csv(OUT / "WFO15_all_trades.csv.gz", parse_dates=["entry_time", "exit_time", "sig_time"])
check("合併交易檔讀回筆數相同（之後刪掉 324 個逐組資料夾）", len(chk) == len(ALL) and chk.net_pts.sum() == ALL.net_pts.sum(), f"{len(ALL)} 筆")
shutil.rmtree(RUNS)
for p, h in SHA.items():
    check(f"結束：{p.name} 雜湊", sha(p) == h, h[:8])
md.insert(4, f"- 檢查 {len(OK)} 項全過（324 組正常結束、c000＝MinHold60 對帳組逐位元組、MC＝Python、只用實測季前已出場交易、截斷重跑、雜湊）。試驗數維持 1,747（和 Willy MC 最佳化同一批 324 組）。")
(DOC / "L7_WFO15_H60_DATA_20261205.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"L7_WFO15_H60_RUN 完成：檢查 {len(OK)} 項全過")
