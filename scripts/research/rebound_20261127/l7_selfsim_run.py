"""L7_ReboundLong 自我相似版 15／30 分（Willy 12/5「跑一次。然後記住，對應的參數絕對要做調整。」）。
設計與檢查（跑之前寫好）：docs/research/rebound_20261127/L7_MULTISCALE_LENS_20261205.md 第 4–6 節。
整套策略（進場、出場、保本）搬到 15／30 分 K；根數照舊；下引線、下跌幅度門檻乘 √(週期÷60)；離收盤太近＝1 根 K。描述表，不判通過。
執行（任何資料夾都可以，約 1 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_selfsim_run.py"
預期最後一行：L7_SELFSIM_RUN 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/l7_tf/selfsim/<組>/、L7_SELFSIM_DATA_20261205.md
"""
import hashlib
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
OUT = DOC / "l7_tf/selfsim"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
ENGINE = HERE / "l7_tf_ref.py"
BASE_T = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
BASE_L = DOC / "l7_v0012_forward/FREEZE_BASELINE_legs.csv"
SHA = {RAW: "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a",
       HERE / "Hammer_Long_v0.0.12.txt": "01161a2da4e26df419cf017a024ec10a69c50686efc6353a0d24b72288b475e7",
       HERE / "l7_v0012_ref.py": "b6c462094e8aeedcf2e34641970e477913628544d8d4144e65952ead46e65e93",
       BASE_T: "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21",
       BASE_L: "e8fc0ee373f073d87e1c74aa25f858edf32fcb6c2e87b9f81e8357016c407381",
       ENGINE: "6bb4e2d104d4f910f7d61d45916bd786b425af69271297534ef7a6597c065de7"}
PARAMS = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999,
              BEMode=1, BECheck=3, BEProfit=1)
VAR = {tf: dict(BlockMinutes=tf, MinWickPct=0.3 * math.sqrt(tf / 60), FadeDropPct=0.3 * math.sqrt(tf / 60), MinHoldToFlat=tf)
       for tf in (15, 30)}
NAME = {60: "v0.0.12（60 分）", 15: "自我相似 15 分", 30: "自我相似 30 分"}
CUT = pd.Timestamp("2026-06-30 23:59")
P1 = pd.Timestamp("2025-01-01")
PER = {"2025–2026": lambda t: t[t.entry_time >= P1], "2018–2024（參考）": lambda t: t[t.entry_time < P1]}
CLOSE_EXITS = {"HM_MAHalf", "HM_CloseStop", "HM_LowBreak", "HM_BE60"}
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


for p, h in SHA.items():
    check(f"開始：{p.name} 雜湊", sha(p) == h, h[:8])

# ---- 原始資料（檢查用）：時間、盤別、開盤後第幾分鐘 ----
raw = pd.read_csv(RAW, skipinitialspace=True, usecols=[0, 1, 4])
raw.columns = [c.strip("<>") for c in raw.columns]
TS = pd.to_datetime(raw.Date + " " + raw.Time.str[:5], format="%Y/%m/%d %H:%M")
TSV, LOW = TS.to_numpy(), raw.Low.to_numpy(float)
mod = (TS.dt.hour * 60 + TS.dt.minute).to_numpy()
EL = np.where((mod > 525) & (mod <= 825), mod - 525, (mod - 900) % 1440)
SESS = (TS.diff().dt.total_seconds().fillna(1e9) > 3600).cumsum().to_numpy()

# ---- 截斷資料（暫存；原始檔不動）----
tmp = Path(tempfile.mkdtemp(prefix="l7ss_"))
last = int(np.searchsorted(TSV, np.datetime64(CUT), side="right")) - 1
TR = tmp / "TXF1_1min_to_20260630.txt"
TR.write_bytes(b"".join(RAW.read_bytes().splitlines(keepends=True)[:last + 2]))
LAST_TR = TS.iloc[last]
check("截斷資料：只到 2026-06-30、和原始檔前段逐位元組相同", RAW.read_bytes().startswith(TR.read_bytes()), str(LAST_TR))

jobs = [("reg60", RAW, dict(BlockMinutes=60))] + [(f"s{tf}", RAW, kv) for tf, kv in VAR.items()] + \
       [(f"trunc_s{tf}", TR, kv) for tf, kv in VAR.items()]
running, done = [], {}
t0 = time.time()
while jobs or running:
    while jobs and len(running) < 4:
        tag, data, kv = jobs.pop(0)
        args = [sys.executable, "-I", "-X", "utf8", str(ENGINE), str(data),
                *[f"{k}={v}" for k, v in {**PARAMS, **kv}.items()], "SigMode=0", f"tag=selfsim/{tag}"]
        running.append((tag, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)))
    for tag, pr in list(running):
        if pr.poll() is not None:
            so, se = pr.communicate()
            done[tag] = (pr.returncode, so.decode("utf-8", "replace"), se.decode("utf-8", "replace"))
            running.remove((tag, pr))
    time.sleep(0.5)
shutil.rmtree(tmp)
print(f"5 個執行完成，{time.time() - t0:.0f} 秒")
for tag, (rc, so, se) in done.items():
    check(f"{tag}：正常結束、清倉／結算日／市價全出後都空手、停損都出清",
          rc == 0 and so.count("持倉不為零：0 次") == 3 and "全部停損出場都出清：通過" in so, "" if rc == 0 else se[-800:])


def load(tag):
    return pd.read_csv(OUT / tag / "trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time", "sig_time"])


def legs(tag):
    return pd.read_csv(OUT / tag / "exit_legs.csv", encoding="utf-8-sig", parse_dates=["entry_time", "time"])


base_t = pd.read_csv(BASE_T, encoding="utf-8-sig")
x = pd.read_csv(OUT / "reg60/trades.csv", encoding="utf-8-sig")
check("同引擎 BlockMinutes 60＝凍結基準 78 組逐筆（全部原欄位）", x[list(base_t.columns)].equals(base_t), f"{len(x)} 組")
check("同引擎 BlockMinutes 60：出場明細＝凍結基準（逐位元組）", (OUT / "reg60/exit_legs.csv").read_bytes() == BASE_L.read_bytes())

T = {60: load("reg60"), 15: load("s15"), 30: load("s30")}
L = {60: legs("reg60"), 15: legs("s15"), 30: legs("s30")}


def at_close(rows, tf):
    """決策那一分鐘：剛好是 tf 分 K 最後一分鐘，或是新 K 的第一筆資料（上一根晚一分鐘才收）。"""
    key = SESS * 100000 + (EL - 1) // tf
    on = EL[rows] % tf == 0
    late = key[rows] != key[rows - 1]
    return on, late, key


for tf in (15, 30):
    t = T[tf]
    r = np.searchsorted(TSV, t.sig_time.to_numpy())
    check(f"{NAME[tf]}：判斷時間都在原始資料裡、進場＝下一根", bool((TSV[r] == t.sig_time.to_numpy()).all()
                                                       and (TSV[r + 1] == t.entry_time.to_numpy()).all()), f"{len(t)} 組")
    on, late, key = at_close(r, tf)
    check(f"{NAME[tf]}：每筆進場都在 {tf} 分 K 收盤（或晚一分鐘才收）時決定", bool((on | late).all()),
          f"準時 {int(on.sum())}、晚一分鐘 {int((~on & late).sum())}")
    kr = np.where(on, key[r], key[r - 1])
    lo, hi = np.searchsorted(key, kr, "left"), np.searchsorted(key, kr, "right")
    bad = sum(int(LOW[a:b].min() != s) for a, b, s in zip(lo, hi, t.sig_low))
    check(f"{NAME[tf]}：每筆槌子最低價＝原始資料那根 {tf} 分 K 的最低價", bad == 0, f"{len(t)} 組，不同 {bad}")
    lg = L[tf][L[tf].name.isin(CLOSE_EXITS)]
    rr = np.searchsorted(TSV, lg.time.to_numpy()) - 1
    on2, late2, _ = at_close(rr, tf)
    check(f"{NAME[tf]}：均線、收盤停損、跌破前低、保本出場都在 {tf} 分 K 收盤時決定", bool((on2 | late2).all()), f"{len(lg)} 筆")
    tr = load(f"trunc_s{tf}")
    a = t[t.exit_time < LAST_TR].reset_index(drop=True).astype(str)
    b = tr[tr.exit_time < LAST_TR].reset_index(drop=True).astype(str)
    check(f"{NAME[tf]}：截到 2026-06-30 重跑，之前出場的交易逐筆相同", a.equals(b), f"{len(a)} 組")
for tf in (15, 30):
    shutil.rmtree(OUT / f"trunc_s{tf}")


def stats(t, lg):
    s = t.net_pts
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    gross, cost = t.gross_pts.sum(), (t.gross_pts - t.net_pts).sum()
    hold = (t.exit_time - t.entry_time).dt.total_seconds() / 60
    return dict(n=len(t), win=100 * float((s > 0).mean()) if len(t) else math.nan, net=float(s.sum()), gross=float(gross),
                cost=float(cost), cost_share=100 * cost / gross if gross > 0 else math.nan,
                pf=float(s[s > 0].sum() / -s[s < 0].sum()) if (s < 0).any() else math.inf,
                mdd=float((np.maximum.accumulate(eq) - eq).max()), worst=float(s.min()) if len(t) else math.nan,
                hold_med=float(hold.median()) if len(t) else math.nan)


def match(b, v):
    pairs, taken = [], set()
    for bi, bt in zip(b.index, b.entry_time):
        c = v[(v.entry_time >= bt - pd.Timedelta(minutes=180)) & (v.entry_time <= bt + pd.Timedelta(minutes=60))
              & ~v.index.isin(list(taken))]
        if len(c):
            vi = (c.entry_time - bt).abs().sort_values(kind="stable").index[0]
            taken.add(vi)
            pairs.append((bi, vi))
    return pairs


md = ["# L7 自我相似版 15／30 分｜描述表（程式產生，勿手改；2026-12-05）", "",
      "- 程式：`scripts/research/rebound_20261127/l7_selfsim_run.py`（引擎 `l7_tf_ref.py`）。Python 推論，不是 MC 證據。",
      "- 整套策略（進場、出場、保本）搬到 15／30 分 K；根數照舊；下引線與下跌幅度門檻乘 √(週期÷60)："
      f"15 分 {VAR[15]['MinWickPct']:.4f}%、30 分 {VAR[30]['MinWickPct']:.4f}%；離收盤太近＝1 根 K。其餘＝v0.0.12。",
      "- 口徑：2 口、每口每邊 5 點滑價、點數。", ""]
rows = []
for pname, cut in PER.items():
    b = cut(T[60])
    sb = stats(b, L[60])
    md += [f"## {pname}", "",
           "| 版本 | 組數 | 勝率 | 淨點 | 和 v0.0.12 比 | 獲利因子 | 平倉 MDD | 最大單筆虧損 | 毛利點 | 成本點 | 成本佔毛利 | 持有分鐘（中位數） |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for tf in (60, 15, 30):
        v = cut(T[tf])
        sv = stats(v, L[tf])
        rows.append(dict(period=pname, tf=tf, **sv))
        md.append(f"| {NAME[tf]} | {sv['n']} | {f1(sv['win'])}% | {f0(sv['net'])} | {'—' if tf == 60 else pct(sv['net'], sb['net'])} | "
                  f"{sv['pf']:.2f} | {f0(sv['mdd'])} | {f0(sv['worst'])} | {f0(sv['gross'])} | {f0(sv['cost'])} | "
                  f"{f1(sv['cost_share'])}% | {f0(sv['hold_med'])} |")
    md += ["", "| 版本 | 配對到 v0.0.12 的組數 | 早進場（分，中位數） | 配對組淨點 v0.0.12 → 新 | 新增組 | 新增組淨點 | 消失組 | 消失組淨點（v0.0.12） |",
           "|---|---|---|---|---|---|---|---|"]
    for tf in (15, 30):
        v = cut(T[tf])
        pr = match(b, v)
        bi, vi = [p_[0] for p_ in pr], [p_[1] for p_ in pr]
        early = [(T[60].entry_time[p_[0]] - T[tf].entry_time[p_[1]]).total_seconds() / 60 for p_ in pr]
        md.append(f"| {NAME[tf]} | {len(pr)}／{len(b)} | {f0(float(np.median(early))) if pr else '—'} | "
                  f"{f0(float(b.net_pts.loc[bi].sum()))} → {f0(float(v.net_pts.loc[vi].sum()))} | {len(v) - len(vi)} | "
                  f"{f0(float(v.drop(index=vi).net_pts.sum()))} | {len(b) - len(bi)} | {f0(float(b.drop(index=bi).net_pts.sum()))} |")
    md.append("")
md += ["## 出場方式（全期，筆數）", "", "| 版本 | " + " | ".join(sorted(set().union(*[set(L[k].name) for k in L]))) + " |",
       "|---|" + "---|" * len(set().union(*[set(L[k].name) for k in L]))]
names = sorted(set().union(*[set(L[k].name) for k in L]))
for tf in (60, 15, 30):
    vc = L[tf].name.value_counts()
    md.append(f"| {NAME[tf]} | " + " | ".join(str(int(vc.get(n, 0))) for n in names) + " |")
md += ["", "## 2026-11-06 那一波（11/05 日盤到 11/06 日盤的進場）", "", "| 版本 | 進場 | 進場價 | 出場 | 出場方式 | 淨點 |", "|---|---|---|---|---|---|"]
for tf in (60, 15, 30):
    t = T[tf]
    w = t[(t.entry_time >= pd.Timestamp("2026-11-05 08:45")) & (t.entry_time <= pd.Timestamp("2026-11-06 13:45"))]
    if w.empty:
        md.append(f"| {NAME[tf]} | — | — | — | 沒有進場 | — |")
    for r_ in w.itertuples():
        md.append(f"| {NAME[tf]} | {r_.entry_time:%m-%d %H:%M} | {r_.entry:,.0f} | {r_.exit_time:%m-%d %H:%M} | {r_.exits} | {f0(r_.net_pts)} |")
md += ["", "## 逐年淨點", "", "| 年 | " + " | ".join(NAME[k] for k in (60, 15, 30)) + " |", "|---|---|---|---|"]
for y in range(2018, 2027):
    md.append(f"| {y} | " + " | ".join(f"{f0(float(T[k][T[k].entry_time.dt.year == y].net_pts.sum()))}（{int((T[k].entry_time.dt.year == y).sum())} 組）"
                                      for k in (60, 15, 30)) + " |")
pd.DataFrame(rows).to_csv(OUT / "SELFSIM_summary.csv", index=False, encoding="utf-8-sig")
for p, h in SHA.items():
    check(f"結束：{p.name} 雜湊", sha(p) == h, h[:8])
md.insert(4, f"- 檢查 {len(OK)} 項全過（同引擎 60 分＝凍結基準；進出場決策時點、槌子最低價、截斷重跑）。試驗數 1,097 → 1,099。")
(DOC / "L7_SELFSIM_DATA_20261205.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"L7_SELFSIM_RUN 完成：檢查 {len(OK)} 項全過")
