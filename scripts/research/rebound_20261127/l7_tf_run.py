"""L7_ReboundLong 降週期 7 組（Willy 12/5「7 組全跑」）。設計：docs/research/rebound_20261127/L7_TF_REDUCTION_RESEARCH_20261205.md
第 4、6 節與「12/5 裁決與實作細節」（跑之前寫好）。描述表，不判通過／不通過。
1. 凍結檔與原始資料雜湊（資料＝v0.0.12 凍結時那一份）。
2. 引擎 l7_tf_ref.py 跑：回歸 3 組、7 組、截斷資料 4 組（同時最多 4 個）。
3. 回歸：原模式、訊號 K 棒 60 分不位移、視窗只在 60 分 K 收盤判斷 → 都＝凍結基準 78 組逐筆（含出場明細）。
4. 防前視：判斷時間＝進場前一根；A、B 槌子視窗最低價用原始資料重算；截到 2026-06-30 重跑，之前出場的交易逐筆相同。
5. 描述表：2025–2026 為主、2018–2024 參考；配對（前 180 分到後 60 分內最接近、一對一）、新增、消失、最賺 5 組、2026-11-06。
執行（任何資料夾都可以，約 2–3 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_tf_run.py"
預期最後一行：L7_TF_RUN 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/l7_tf/<組>/trades.csv、l7_tf/TF7_summary.csv、l7_tf/TF7_match.csv、
      docs/research/rebound_20261127/L7_TF_7GROUPS_DATA_20261205.md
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
OUT = DOC / "l7_tf"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
ENGINE = HERE / "l7_tf_ref.py"
BASE_T = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
BASE_L = DOC / "l7_v0012_forward/FREEZE_BASELINE_legs.csv"
SHA = {RAW: "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a",
       HERE / "Hammer_Long_v0.0.12.txt": "01161a2da4e26df419cf017a024ec10a69c50686efc6353a0d24b72288b475e7",
       HERE / "l7_v0012_ref.py": "b6c462094e8aeedcf2e34641970e477913628544d8d4144e65952ead46e65e93",
       BASE_T: "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21",
       BASE_L: "e8fc0ee373f073d87e1c74aa25f858edf32fcb6c2e87b9f81e8357016c407381"}
PARAMS = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999,
              BEMode=1, BECheck=3, BEProfit=1)
REG = {"reg_mode0": dict(SigMode=0), "reg_s60o0": dict(SigMode=1, SigTF=60, SigOff=0),
       "reg_win_std": dict(SigMode=2, WinSched=2)}
VAR = {"A_roll60": dict(SigMode=2, WinSched=1), "B_early30": dict(SigMode=2, WinSched=3, EarlyN=30),
       "C_30m": dict(SigMode=1, SigTF=30), "C_15m": dict(SigMode=1, SigTF=15),
       "D_off15": dict(SigMode=1, SigTF=60, SigOff=15), "D_off30": dict(SigMode=1, SigTF=60, SigOff=30),
       "D_off45": dict(SigMode=1, SigTF=60, SigOff=45)}
NAME = {"base": "v0.0.12（對照）", "A_roll60": "A 滾動 60 分", "B_early30": "B 第 30 分鐘提前",
        "C_30m": "C 30 分 K", "C_15m": "C 15 分 K", "D_off15": "D 起點 +15 分", "D_off30": "D 起點 +30 分",
        "D_off45": "D 起點 +45 分"}
TRUNC = ("A_roll60", "B_early30", "C_15m", "D_off15")
CUT = pd.Timestamp("2026-06-30 23:59")
P1 = pd.Timestamp("2025-01-01")
OK = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


def pct(new, old):
    return "—" if old == 0 else f"（{(new - old) / abs(old) * 100:+.1f}%）".replace("-", "−")


for p, h in SHA.items():
    check(f"開始：{p.name} 雜湊", sha(p) == h, h[:8])

# ---- 原始資料時間軸（防前視檢查用）----
raw = pd.read_csv(RAW, skipinitialspace=True, usecols=[0, 1, 4])
raw.columns = [c.strip("<>") for c in raw.columns]
TS = pd.to_datetime(raw.Date + " " + raw.Time.str[:5], format="%Y/%m/%d %H:%M")
check("原始資料時間遞增、無重複", bool(TS.is_monotonic_increasing and TS.is_unique), f"{len(TS):,} 根")
TSV, LOW = TS.to_numpy(), raw.Low.to_numpy(float)

# ---- 截斷資料（暫存資料夾；原始檔不動）----
tmp = Path(tempfile.mkdtemp(prefix="l7tf_"))
last = int(np.searchsorted(TSV, np.datetime64(CUT), side="right")) - 1
lines = RAW.read_bytes().splitlines(keepends=True)
TR = tmp / "TXF1_1min_to_20260630.txt"
TR.write_bytes(b"".join(lines[:last + 2]))
LAST_TR = TS.iloc[last]
check("截斷資料：只到 2026-06-30，和原始檔前段逐位元組相同", RAW.read_bytes().startswith(TR.read_bytes()), str(LAST_TR))

# ---- 平行跑（同時最多 4 個）----
jobs = [(t, RAW, kv) for t, kv in {**REG, **VAR}.items()] + [(f"trunc/{t}", TR, VAR[t]) for t in TRUNC]
running, done = [], {}
t0 = time.time()
while jobs or running:
    while jobs and len(running) < 4:
        tag, data, kv = jobs.pop(0)
        args = [sys.executable, "-I", "-X", "utf8", str(ENGINE), str(data),
                *[f"{k}={v}" for k, v in {**PARAMS, **kv}.items()], f"tag={tag}"]
        running.append((tag, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)))
    for tag, pr in list(running):
        if pr.poll() is not None:
            so, se = pr.communicate()
            done[tag] = (pr.returncode, so.decode("utf-8", "replace"), se.decode("utf-8", "replace"))
            running.remove((tag, pr))
    time.sleep(0.5)
print(f"14 個執行完成，{time.time() - t0:.0f} 秒")
shutil.rmtree(tmp)
for tag, (rc, so, se) in done.items():
    check(f"{tag}：正常結束、清倉／結算日／市價全出後都空手、停損都出清",
          rc == 0 and so.count("持倉不為零：0 次") == 3 and "全部停損出場都出清：通過" in so,
          "" if rc == 0 else se[-800:])


def load(tag):
    return pd.read_csv(OUT / tag / "trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time", "sig_time"])


# ---- 回歸 ----
base_t = pd.read_csv(BASE_T, encoding="utf-8-sig")
for tag in REG:
    x = pd.read_csv(OUT / tag / "trades.csv", encoding="utf-8-sig")
    if tag == "reg_mode0":
        check(f"回歸 {tag}：78 組逐筆＝凍結基準（全部原欄位）", x[list(base_t.columns)].equals(base_t), f"{len(x)} 組")
    else:   # 新模式不算 atr（v0.0.12 的 ATR 功能全關，只是紀錄欄）；其餘欄位全部比
        cols = [c for c in base_t.columns if c != "atr"]
        check(f"回歸 {tag}：78 組逐筆＝凍結基準（atr 以外全部原欄位）", x[cols].equals(base_t[cols]), f"{len(x)} 組")
        check(f"回歸 {tag}：atr 欄空白（新模式不算 ATR）", bool(x.atr.isna().all()))
    check(f"回歸 {tag}：出場明細＝凍結基準（逐位元組）", (OUT / tag / "exit_legs.csv").read_bytes() == BASE_L.read_bytes())

# ---- 防前視 ----
T = {"base": load("reg_mode0"), **{k: load(k) for k in VAR}}
for k, t in T.items():
    idx = np.searchsorted(TSV, t.sig_time.to_numpy())
    okf = (TSV[idx] == t.sig_time.to_numpy()).all() and (TSV[idx + 1] == t.entry_time.to_numpy()).all()
    check(f"{NAME[k]}：每筆判斷時間＝進場前一根", bool(okf), f"{len(t)} 組")
for k in ("A_roll60", "B_early30"):
    t = T[k]
    bad = 0
    for st, kind, lo in zip(t.sig_time, t.sig_kind, t.sig_low):
        wl = int(kind[3:])
        a = np.searchsorted(TSV, np.datetime64(st - pd.Timedelta(minutes=wl)), side="right")
        b = np.searchsorted(TSV, np.datetime64(st), side="right")
        bad += int(LOW[a:b].min() != lo)
    check(f"{NAME[k]}：槌子視窗最低價用原始資料重算相同（只用判斷那一分鐘以前）", bad == 0, f"{len(t)} 組，不同 {bad}")
for k in TRUNC:
    f = T[k]
    tr = load(f"trunc/{k}")
    a = f[f.exit_time < LAST_TR].reset_index(drop=True).astype(str)
    b = tr[tr.exit_time < LAST_TR].reset_index(drop=True).astype(str)
    check(f"{NAME[k]}：截到 2026-06-30 重跑，之前出場的交易逐筆相同", a.equals(b), f"{len(a)} 組")
shutil.rmtree(OUT / "trunc")

# ---- 描述表 ----
legs = {"base": pd.read_csv(OUT / "reg_mode0/exit_legs.csv", encoding="utf-8-sig", parse_dates=["entry_time", "time"]),
        **{k: pd.read_csv(OUT / k / "exit_legs.csv", encoding="utf-8-sig", parse_dates=["entry_time", "time"]) for k in VAR}}


def low_minutes(t):
    """進場離槌子最低點：點數（進場價 − 槌子最低價）、分鐘（最低價最後出現到進場）。"""
    mins = []
    for st, et, lo in zip(t.sig_time, t.entry_time, t.sig_low):
        a = np.searchsorted(TSV, np.datetime64(st - pd.Timedelta(minutes=120)), side="right")
        b = np.searchsorted(TSV, np.datetime64(st), side="right")
        hit = np.nonzero(LOW[a:b] == lo)[0]
        mins.append((et - TS.iloc[a + hit[-1]]).total_seconds() / 60 if len(hit) else math.nan)
    return t.entry - t.sig_low, pd.Series(mins, index=t.index)


def stats(t, lg):
    s = t.net_pts
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    first = lg.groupby("entry_time").time.min()
    fast = int(((first.reindex(t.entry_time).to_numpy() - t.entry_time.to_numpy()) <= np.timedelta64(60, "m")).sum())
    pts, mins = low_minutes(t)
    return dict(n=len(t), win=100 * (s > 0).mean() if len(t) else math.nan, net=s.sum(),
                pf=s[s > 0].sum() / -s[s < 0].sum() if (s < 0).any() else math.inf,
                worst=s.min() if len(t) else math.nan, mdd=float((np.maximum.accumulate(eq) - eq).max()),
                miss_pts=pts.median(), miss_min=mins.median(), fast=fast)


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


rows, mrows = [], []
per = {"2025–2026": lambda t: t[t.entry_time >= P1], "2018–2024（參考）": lambda t: t[t.entry_time < P1]}
for pname, cut in per.items():
    b = cut(T["base"])
    sb = stats(b, legs["base"])
    for k in ["base", *VAR]:
        v = cut(T[k])
        sv = stats(v, legs[k])
        pr = match(b, v) if k != "base" else [(i, i) for i in b.index]
        bi = [x for x, _ in pr]
        vi = [y for _, y in pr]
        early = [(T["base"].entry_time[x] - T[k].entry_time[y]).total_seconds() / 60 for x, y in pr]
        cheap = [T["base"].entry[x] - T[k].entry[y] for x, y in pr]
        new_ = v.drop(index=vi)
        gone = b.drop(index=bi)
        rows.append(dict(period=pname, group=k, name=NAME[k], **sv, net_chg=pct(sv["net"], sb["net"]),
                         matched=len(pr), early_min_med=float(np.median(early)) if pr else math.nan,
                         cheaper_pts_mean=float(np.mean(cheap)) if pr else math.nan,
                         matched_base_net=float(b.net_pts.loc[bi].sum()), matched_new_net=float(v.net_pts.loc[vi].sum()),
                         new_n=len(new_), new_net=float(new_.net_pts.sum()), gone_n=len(gone), gone_net=float(gone.net_pts.sum())))
        if k != "base":
            for x, y in pr:
                mrows.append(dict(period=pname, group=k, base_entry_time=T["base"].entry_time[x], base_entry=T["base"].entry[x],
                                  base_net=T["base"].net_pts[x], new_entry_time=T[k].entry_time[y], new_entry=T[k].entry[y],
                                  new_net=T[k].net_pts[y]))
            for x in gone.index:
                mrows.append(dict(period=pname, group=k, base_entry_time=T["base"].entry_time[x], base_entry=T["base"].entry[x],
                                  base_net=T["base"].net_pts[x]))
            for y in new_.index:
                mrows.append(dict(period=pname, group=k, new_entry_time=T[k].entry_time[y], new_entry=T[k].entry[y],
                                  new_net=T[k].net_pts[y]))
S = pd.DataFrame(rows)
M = pd.DataFrame(mrows)
S.to_csv(OUT / "TF7_summary.csv", index=False, encoding="utf-8-sig")
M.to_csv(OUT / "TF7_match.csv", index=False, encoding="utf-8-sig")
check("2025–2026 對照組＝v0.0.12 凍結基數 33 組", int(S[(S.period == "2025–2026") & (S.group == "base")].n.iloc[0]) == 33)


def f0(x):
    return "—" if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else f"{x:,.0f}".replace("-", "−")


def f1(x):
    return "—" if isinstance(x, float) and (math.isnan(x) or math.isinf(x)) else f"{x:,.1f}".replace("-", "−")


def f2(x):
    return "—" if isinstance(x, float) and (math.isnan(x) or math.isinf(x)) else f"{x:.2f}"


md = ["# L7 降週期 7 組｜描述表（程式產生，勿手改；2026-12-05）", "",
      "- 程式：`scripts/research/rebound_20261127/l7_tf_run.py`（引擎 `l7_tf_ref.py`）。Python 推論，不是 MC 證據。",
      "- 口徑：2 口、每口每邊 5 點滑價、點數；出場規則全部照 v0.0.12（60 分 K）。",
      f"- 檢查 {len(OK)} 項全過（回歸 3 種＝凍結基準 78 組逐筆；防前視 3 種）。試驗數 1,079 → 1,086。", ""]
for pname in per:
    s = S[S.period == pname]
    md += [f"## {pname}", "",
           "| 做法 | 組數 | 勝率 | 淨點 | 和 v0.0.12 比 | 獲利因子 | 最大單筆虧損 | 平倉 MDD | 進場離槌子最低（點，中位數） | 最低到進場（分，中位數） | 進場後 60 分內就出第一口 |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in s.itertuples():
        md.append(f"| {r.name} | {r.n} | {f1(r.win)}% | {f0(r.net)} | {r.net_chg if r.group != 'base' else '—'} | {f2(r.pf)} | "
                  f"{f0(r.worst)} | {f0(r.mdd)} | {f0(r.miss_pts)} | {f0(r.miss_min)} | {r.fast} |")
    md += ["", "| 做法 | 配對到 v0.0.12 的組數 | 早進場（分，中位數） | 進場便宜（點，平均） | 配對組淨點 v0.0.12 → 新 | 新增組 | 新增組淨點 | 消失組 | 消失組淨點（v0.0.12） |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in s[s.group != "base"].itertuples():
        md.append(f"| {r.name} | {r.matched}／{int(S[(S.period == pname) & (S.group == 'base')].n.iloc[0])} | {f0(r.early_min_med)} | "
                  f"{f1(r.cheaper_pts_mean)} | {f0(r.matched_base_net)} → {f0(r.matched_new_net)} | {r.new_n} | {f0(r.new_net)} | "
                  f"{r.gone_n} | {f0(r.gone_net)} |")
    md.append("")

b1 = T["base"][T["base"].entry_time >= P1]
top = b1.sort_values("net_pts", ascending=False).head(5)
keyrows = list(top.index) + list(b1[b1.entry_time.dt.date == pd.Timestamp("2026-11-06").date()].index)
md += ["## v0.0.12 最賺 5 組與 2026-11-06（各做法配對到的那一組；— ＝消失）", "",
       "| v0.0.12 進場 | v0.0.12 淨點 | " + " | ".join(NAME[k] for k in VAR) + " |", "|---|---|" + "---|" * len(VAR)]
m1 = M[M.period == "2025–2026"]
for x in keyrows:
    bt = T["base"].entry_time[x]
    cells = []
    for k in VAR:
        r = m1[(m1.group == k) & (m1.base_entry_time == bt) & m1.new_entry_time.notna()]
        cells.append("—" if r.empty else f"{r.new_entry_time.iloc[0]:%m-%d %H:%M} @{r.new_entry.iloc[0]:,.0f}，{f0(r.new_net.iloc[0])}")
    md.append(f"| {bt:%Y-%m-%d %H:%M} @{T['base'].entry[x]:,.0f} | {f0(T['base'].net_pts[x])} | " + " | ".join(cells) + " |")

# ---- 診斷（為什麼）----
md += ["", "## 診斷一：同一波下跌裡提早進場（A、B；2025–2026；波＝連續下跌的 60 分 K）", "",
       "| 做法 | v0.0.12 有進場的波裡，新版比較早進場的組數 | 其中進場價比較便宜 | 這些組新版淨點 | 同一波 v0.0.12 淨點 | 和 v0.0.12 比 | v0.0.12 沒進場的波：組數 | 淨點 |",
       "|---|---|---|---|---|---|---|---|"]
for k in ("A_roll60", "B_early30"):
    t1 = T[k][T[k].entry_time >= P1]
    mm = t1.merge(b1[["wave", "entry_time", "entry", "net_pts"]], on="wave", suffixes=("", "_b"))
    e = mm[mm.entry_time < mm.entry_time_b]
    oth = t1[~t1.wave.isin(set(b1.wave))]
    md.append(f"| {NAME[k]} | {len(e)}／{len(b1)} | {int((e.entry < e.entry_b).sum())} | {f0(e.net_pts.sum())} | {f0(e.net_pts_b.sum())} | "
              f"{pct(e.net_pts.sum(), e.net_pts_b.sum())} | {len(oth)} | {f0(oth.net_pts.sum())} |")
b_1106 = b1[b1.entry_time.dt.date == pd.Timestamp("2026-11-06").date()].iloc[0]
md += ["", f"## 診斷二：2026-11-06 那一波（v0.0.12 {b_1106.entry_time:%m-%d %H:%M} @{b_1106.entry:,.0f} 進場、槌子最低 {b_1106.sig_low:,.0f}、淨 {f0(b_1106.net_pts)} 點）", "",
       "| 做法 | 判斷時間 | 進場 | 進場價 | 出場 | 出場方式 | 淨點 |", "|---|---|---|---|---|---|---|"]
for k in ["base", *VAR]:
    t = T[k]
    w = t[(t.entry_time >= pd.Timestamp("2026-11-05 08:45")) & (t.entry_time <= pd.Timestamp("2026-11-06 13:45"))]
    if w.empty:
        md.append(f"| {NAME[k]} | — | — | — | — | 11/05 日盤到 11/06 日盤沒有進場 | — |")
    for r in w.itertuples():
        md.append(f"| {NAME[k]} | {r.sig_time:%m-%d %H:%M} | {r.entry_time:%m-%d %H:%M} | {r.entry:,.0f} | {r.exit_time:%m-%d %H:%M} | {r.exits} | {f0(r.net_pts)} |")
md += ["", "## 診斷三：起點位移（D）——開盤短 K 出的訊號 vs 完整 60 分 K 出的訊號；4 種起點平均", "",
       "| 期間 | 做法 | 組數 | 開盤短 K 訊號：組數 | 淨點 | 完整 60 分 K 訊號：組數 | 淨點 |", "|---|---|---|---|---|---|---|"]
avg = {}
for pname, cut in per.items():
    nets = [cut(T["base"]).net_pts.sum()]
    for k, off in (("D_off15", 15), ("D_off30", 30), ("D_off45", 45)):
        t = cut(T[k])
        mod = t.sig_time.dt.hour * 60 + t.sig_time.dt.minute
        el = (mod - 525).where((mod > 525) & (mod <= 825), (mod - 900) % 1440)
        part = el <= off + 1
        nets.append(t.net_pts.sum())
        md.append(f"| {pname} | {NAME[k]} | {len(t)} | {int(part.sum())} | {f0(t[part].net_pts.sum())} | {int((~part).sum())} | {f0(t[~part].net_pts.sum())} |")
    avg[pname] = (sum(nets) / 4, nets[0])
md += ["", "| 期間 | 原本切法（v0.0.12）／+15／+30／+45 的淨點 | 4 種平均 | 平均和 v0.0.12 比 |", "|---|---|---|---|"]
for pname, cut in per.items():
    nets = [cut(T[k]).net_pts.sum() for k in ("base", "D_off15", "D_off30", "D_off45")]
    md.append(f"| {pname} | {'／'.join(f0(x) for x in nets)} | {f0(avg[pname][0])} | {pct(avg[pname][0], avg[pname][1])} |")
(DOC / "L7_TF_7GROUPS_DATA_20261205.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))

for p, h in SHA.items():
    check(f"結束：{p.name} 雜湊", sha(p) == h, h[:8])
shutil.copyfile(__file__, str(__file__) + ".txt")
shutil.copyfile(ENGINE, str(ENGINE) + ".txt")
print(f"引擎 l7_tf_ref.py SHA-256 {sha(ENGINE)}")
print(f"L7_TF_RUN 完成：檢查 {len(OK)} 項全過")
