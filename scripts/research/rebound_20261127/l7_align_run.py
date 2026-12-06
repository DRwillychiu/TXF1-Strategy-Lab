"""L7_ReboundLong 切法分散研究（Willy 12/5「研究切法分散」）。設計（跑之前寫好）：docs/research/rebound_20261127/L7_ALIGN_ENSEMBLE_20261205.md 第 1–5 節。
1. 凍結檔、原始資料、引擎雜湊。
2. 引擎 l7_tf_ref.py（SigMode 1、SigTF 60）跑 12 種切法：進場用的 60 分 K 起點往後挪 k＝0、5、…、55 分鐘；出場照舊整點 60 分 K。
3. 檢查：k＝0＝凍結基準 78 組逐筆（atr 以外）；k＝15、30、45＝上次 7 組的 D 逐位元組相同。
4. 描述表：12 種切法分布、v0.0.12 排名；組合 2（0、30）、組合 4（0、15、30、45）、組合 12（全部），
   組合損益＝各切法 2 口損益相加 ÷ 切法數；同時持倉、交易重疊。
執行（任何資料夾都可以，約 1 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_align_run.py"
預期最後一行：L7_ALIGN_RUN 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/l7_tf/align/o<k>/、l7_tf/align/ALIGN_summary.csv、L7_ALIGN_ENSEMBLE_DATA_20261205.md
"""
import hashlib
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
TF = DOC / "l7_tf"
OUT = TF / "align"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
ENGINE = HERE / "l7_tf_ref.py"
BASE_T = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
SHA = {RAW: "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a",
       HERE / "Hammer_Long_v0.0.12.txt": "01161a2da4e26df419cf017a024ec10a69c50686efc6353a0d24b72288b475e7",
       HERE / "l7_v0012_ref.py": "b6c462094e8aeedcf2e34641970e477913628544d8d4144e65952ead46e65e93",
       BASE_T: "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21",
       DOC / "l7_v0012_forward/FREEZE_BASELINE_legs.csv": "e8fc0ee373f073d87e1c74aa25f858edf32fcb6c2e87b9f81e8357016c407381",
       ENGINE: "6bb4e2d104d4f910f7d61d45916bd786b425af69271297534ef7a6597c065de7"}
PARAMS = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999,
              BEMode=1, BECheck=3, BEProfit=1)
OFFS = list(range(0, 60, 5))
ENS = {"組合 2（0、30）": [0, 30], "組合 4（0、15、30、45）": [0, 15, 30, 45], "組合 12（全部）": OFFS}
PER = {"2025–2026": ("2025-01-01", "2027-01-01"), "2018–2024（參考）": ("2018-01-01", "2025-01-01")}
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


def f2(x):
    return "—" if isinstance(x, float) and (math.isnan(x) or math.isinf(x)) else f"{x:.2f}"


for p, h in SHA.items():
    check(f"開始：{p.name} 雜湊", sha(p) == h, h[:8])

# ---- 跑 12 種切法（同時最多 4 個）----
jobs = [(k, [sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW), *[f"{a}={b}" for a, b in PARAMS.items()],
             "SigMode=1", "SigTF=60", f"SigOff={k}", f"tag=align/o{k:02d}"]) for k in OFFS]
running, res = [], {}
t0 = time.time()
while jobs or running:
    while jobs and len(running) < 4:
        k, args = jobs.pop(0)
        running.append((k, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)))
    for k, pr in list(running):
        if pr.poll() is not None:
            so, se = pr.communicate()
            res[k] = (pr.returncode, so.decode("utf-8", "replace"), se.decode("utf-8", "replace"))
            running.remove((k, pr))
    time.sleep(0.5)
print(f"12 種切法跑完，{time.time() - t0:.0f} 秒")
for k in OFFS:
    rc, so, se = res[k]
    check(f"k＝{k}：正常結束、清倉／結算日／市價全出後都空手、停損都出清",
          rc == 0 and so.count("持倉不為零：0 次") == 3 and "全部停損出場都出清：通過" in so, "" if rc == 0 else se[-800:])

T = {k: pd.read_csv(OUT / f"o{k:02d}/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"]) for k in OFFS}
base = pd.read_csv(BASE_T, encoding="utf-8-sig")
x0 = pd.read_csv(OUT / "o00/trades.csv", encoding="utf-8-sig")
cols = [c for c in base.columns if c != "atr"]
check("k＝0＝凍結基準 78 組逐筆（atr 以外全部原欄位）", x0[cols].equals(base[cols]), f"{len(x0)} 組")
for k in (15, 30, 45):
    for f in ("trades.csv", "exit_legs.csv"):
        check(f"k＝{k}：{f}＝上次 7 組的 D_off{k} 逐位元組相同",
              (OUT / f"o{k:02d}" / f).read_bytes() == (TF / f"D_off{k}" / f).read_bytes())


def stats(t, lo, hi):
    """t：交易（含 exit_time、net_pts、權重 w）。期間依進場時間；月、日依出場時間。"""
    t = t[(t.entry_time >= lo) & (t.entry_time < hi)].sort_values(["exit_time", "entry_time"], kind="stable")
    s = t.net_pts * t.w
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    months = pd.period_range(pd.Timestamp(lo), pd.Timestamp(hi) - pd.Timedelta(days=1), freq="M")
    mon = s.groupby(t.exit_time.dt.to_period("M")).sum().reindex(months, fill_value=0.0)
    mon = mon[mon.index <= pd.Timestamp("2026-12-05").to_period("M")]
    day = s.groupby(t.exit_time.dt.date).sum()
    return dict(n=len(t), net=float(s.sum()), pf=float(s[s > 0].sum() / -s[s < 0].sum()) if (s < 0).any() else math.inf,
                mdd=float((np.maximum.accumulate(eq) - eq).max()), worst=float(s.min()) if len(s) else math.nan,
                worst_day=float(day.min()) if len(day) else math.nan, mstd=float(mon.std(ddof=1)), mneg=int((mon < 0).sum()),
                months=len(mon), win=100 * float((s > 0).mean()) if len(s) else math.nan)


def concurrency(ts):
    """同時持倉的切法數：最多、有持倉時的時間加權平均。"""
    ev = sorted([(a, 1) for a in ts.entry_time] + [(b, -1) for b in ts.exit_time], key=lambda x: (x[0], x[1]))
    cur = mx = 0
    area = dur = 0.0
    prev = None
    for tm, d in ev:
        if prev is not None and cur > 0:
            sec = (tm - prev).total_seconds()
            area += cur * sec
            dur += sec
        cur += d
        mx = max(mx, cur)
        prev = tm
    return mx, area / dur if dur else math.nan


for k in OFFS:
    T[k]["w"] = 1.0
    T[k]["k"] = k
rows = []
for pname, (lo, hi) in PER.items():
    for k in OFFS:
        rows.append(dict(period=pname, kind="single", name=f"k＝{k}", **stats(T[k], lo, hi)))
    for en, ks in ENS.items():
        u = pd.concat([T[k].assign(w=1.0 / len(ks)) for k in ks], ignore_index=True)
        st = stats(u, lo, hi)
        check(f"{pname} {en}：淨點＝各切法淨點平均", abs(st["net"] - np.mean([r["net"] for r in rows if r["period"] == pname
                                                                        and r["kind"] == "single" and int(r["name"][2:]) in ks])) < 1e-6)
        uu = u[(u.entry_time >= lo) & (u.entry_time < hi)]
        mx, av = concurrency(uu)
        rows.append(dict(period=pname, kind="ensemble", name=en, **st, conc_max=mx, conc_avg=av))
S = pd.DataFrame(rows)
S.to_csv(OUT / "ALIGN_summary.csv", index=False, encoding="utf-8-sig")


def overlap(a, b):
    """a 的交易裡，持倉時間和 b 任何一組重疊的比例。"""
    hit = 0
    for s1, e1 in zip(a.entry_time, a.exit_time):
        hit += int(((b.entry_time < e1) & (b.exit_time > s1)).any())
    return hit / len(a) if len(a) else math.nan


for p, h in SHA.items():
    check(f"結束：{p.name} 雜湊", sha(p) == h, h[:8])
md = ["# L7 切法分散｜描述表（程式產生，勿手改；2026-12-05）", "",
      "- 程式：`scripts/research/rebound_20261127/l7_align_run.py`（引擎 `l7_tf_ref.py`，SigMode 1、SigTF 60）。Python 推論，不是 MC 證據。",
      "- 口徑：每種切法 2 口、每口每邊 5 點滑價、點數；組合＝各切法相加 ÷ 切法數（總風險＝2 口）。期間依進場時間，月與日依出場時間。",
      f"- 檢查 {len(OK)} 項全過。試驗數 1,086 → 1,097。", ""]
for pname in PER:
    s = S[(S.period == pname) & (S.kind == "single")].reset_index(drop=True)
    nets = s.net.to_numpy()
    rank = int((nets > nets[0]).sum()) + 1
    md += [f"## {pname}：12 種切法", "",
           "| 起點往後挪 | 組數 | 勝率 | 淨點 | 獲利因子 | 平倉 MDD | 最大單筆虧損 | 每月損益標準差 | 虧損月數 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in s.itertuples():
        lab = r.name + " 分" + ("（v0.0.12）" if r.name == "k＝0" else "")
        md.append(f"| {lab} | {r.n} | {r.win:.1f}% | {f0(r.net)} | {f2(r.pf)} | {f0(r.mdd)} | {f0(r.worst)} | {f0(r.mstd)} | {r.mneg}／{r.months} |")
    md += ["", f"- 賺錢的切法：{int((nets > 0).sum())}／12；淨點中位數 {f0(float(np.median(nets)))}、平均 {f0(float(nets.mean()))}"
               f"（和 v0.0.12 比 {pct(float(nets.mean()), float(nets[0]))}）、最少 {f0(float(nets.min()))}、最多 {f0(float(nets.max()))}；"
               f"v0.0.12 排第 {rank}／12。", ""]
    e = S[(S.period == pname) & (S.kind == "ensemble")]
    b0 = s.iloc[0]
    md += [f"## {pname}：分散組合（和 v0.0.12 比）", "",
           "| 組合 | 交易數 | 淨點 | 獲利因子 | 平倉 MDD | 最大單筆虧損 | 最大單日虧損 | 每月損益標準差 | 虧損月數 | 同時持倉的切法（最多／平均） |",
           "|---|---|---|---|---|---|---|---|---|---|",
           f"| v0.0.12（k＝0） | {b0.n} | {f0(b0.net)} | {f2(b0.pf)} | {f0(b0.mdd)} | {f0(b0.worst)} | {f0(b0.worst_day)} | {f0(b0.mstd)} | {b0.mneg}／{b0.months} | 1／1 |"]
    for r in e.itertuples():
        md.append(f"| {r.name} | {r.n} | {f0(r.net)} {pct(r.net, b0.net)} | {f2(r.pf)} | {f0(r.mdd)} {pct(r.mdd, b0.mdd)} | {f0(r.worst)} | "
                  f"{f0(r.worst_day)} | {f0(r.mstd)} {pct(r.mstd, b0.mstd)} | {r.mneg}／{r.months} | {r.conc_max}／{r.conc_avg:.2f} |")
    md.append("")
md += ["## 交易重疊（組合 2：k＝0 和 k＝30）", "", "| 期間 | k＝0 的交易和 k＝30 重疊 | k＝30 的交易和 k＝0 重疊 |", "|---|---|---|"]
for pname, (lo, hi) in PER.items():
    a = T[0][(T[0].entry_time >= lo) & (T[0].entry_time < hi)]
    b = T[30][(T[30].entry_time >= lo) & (T[30].entry_time < hi)]
    md.append(f"| {pname} | {100 * overlap(a, b):.0f}%（{len(a)} 組） | {100 * overlap(b, a):.0f}%（{len(b)} 組） |")
# 原本切法的 K 棒從開盤起算：訊號 K 是盤別第幾根（第 1 根＝日盤 08:45–09:45、夜盤 15:00–16:00；晚一分鐘才收的也算同一根）
md += ["", "## v0.0.12 的訊號 K 在盤別的第幾根（原本切法從開盤起算，位移後第 1 根會被切開）", "",
       "| 期間 | 第 1 根：組數 | 淨點 | 第 2 根以後：組數 | 淨點 |", "|---|---|---|---|---|"]
st0 = pd.read_csv(OUT / "o00/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "sig_time"])
mod0 = st0.sig_time.dt.hour * 60 + st0.sig_time.dt.minute
el0 = (mod0 - 525).where((mod0 > 525) & (mod0 <= 825), (mod0 - 900) % 1440)
first = (el0 - 2) // 60 == 0
for pname, (lo, hi) in PER.items():
    m = (st0.entry_time >= lo) & (st0.entry_time < hi)
    md.append(f"| {pname} | {int((m & first).sum())} | {f0(float(st0[m & first].net_pts.sum()))} | "
              f"{int((m & ~first).sum())} | {f0(float(st0[m & ~first].net_pts.sum()))} |")
(DOC / "L7_ALIGN_ENSEMBLE_DATA_20261205.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"L7_ALIGN_RUN 完成：檢查 {len(OK)} 項全過")
