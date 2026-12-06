"""Hammer_Long v0.0.10 分階段最佳化（Python 預篩）：五個階段依序跑，前一階段定案的值帶到下一階段。
執行（在專案根目錄，約 25 分鐘，放背景跑）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v010_opt.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：OPT 完成：5 個階段，共 740 組，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V010_OPT_<階段>_20261203.csv（每階段每組設定一列）
     docs/research/rebound_20261127/HAMMER_V010_OPT_SUMMARY_20261203.csv（每階段定案後的績效）
     docs/research/rebound_20261127/hammer_v010/opt/<階段>/<設定>/trades.csv

起點：v0.0.10 預設＋KeyMode 0（支撐關）＋VolMode 3、VolLen 20、VolMult 1.5。紅黑都做、MinHoldToFlat 60 不動。
只看 2025–2026（Willy 12/3 定）；2020–2024 只列出來參考，不當標準。

選法（跑之前寫死，2026-12-03；每個階段都一樣，程式自己選，不用人看了再挑）：
  1. 及格：2025–2026 組數 >= 10、勝率 >= 50%、獲利因子 >= 1.5、扣掉最大一筆後點數 > 0。
  2. 鄰居：只差一個參數、而且只差一格的設定。及格的設定還要「所有鄰居的組數都 >= 10」才能當候選。
  3. 分數＝自己和所有鄰居的「扣掉最大一筆後點數」取中位數（看一片，不看單點；看扣掉最大一筆，不看總點數）。
  4. 選分數最高的；同分選離目前值最近的。沒有任何候選就維持目前值不動。
口徑：2 口、扣滑價每口每邊 5 點、點數（1 點 200 元）。
"""
import itertools
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v010_ref.py"
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]

BASE = dict(KeyMode=0, VolMode=3, VolLen=20, VolMult=1.5)
CUR = dict(VolLen=20, VolMult=1.5, FadeDropPct=0.37632523647990723, WickMult=2.0, UpperMaxRatio=1.0, WaveLen=5,
           TrendLen=20, TrendShift=5, TrendMode=4, StopFrac=0.3333333, MALen=5, TargetLen=5)
STAGES = [
    ("A_vol_drop", dict(VolLen=[10, 20, 30], VolMult=[1.0, 1.25, 1.5, 1.75, 2.0, 2.25],
                        FadeDropPct=[0.2, 0.25, 0.3, 0.35, 0.4, 0.45])),
    ("B_hammer_shape", dict(WickMult=[1.0, 1.5, 2.0, 2.5, 3.0], UpperMaxRatio=[0.5, 1.0, 1.5, 2.0],
                      WaveLen=[3, 4, 5, 6, 7, 8])),
    ("C_trend", dict(TrendLen=[10, 20, 30, 40, 50, 60], TrendShift=[1, 3, 5, 7, 9], TrendMode=[3, 4])),
    ("D_stop_target", dict(StopFrac=[0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0], MALen=[3, 6, 9, 12, 15, 18, 21],
                      TargetLen=[3, 6, 9, 12, 15, 18, 21])),
]
SMOKE = len(sys.argv) > 2 and sys.argv[2] == "smoke"  # 只用來試跑程式本身：每個參數只取前 2 個值
if SMOKE:
    STAGES = [(n, {k: v[:2] for k, v in g.items()}) for n, g in STAGES]
total_runs, total_fail = 0, 0


def run(job):
    tag, par = job
    args = [f"{k}={v}" for k, v in par.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag={tag}"],
                       capture_output=True, text=True, encoding="utf-8")
    return tag, r.returncode


def stats(tag):
    f = DOC / "hammer_v010" / tag / "trades.csv"
    try:
        tr = pd.read_csv(f, parse_dates=["entry_time"])
    except (pd.errors.EmptyDataError, FileNotFoundError):
        tr = pd.DataFrame(dict(entry_time=pd.to_datetime([]), net_pts=[]))
    out = {}
    for label, a, b in (("2025-2026", 2025, 2026), ("2020-2024", 2020, 2024)):
        s = tr.net_pts[(tr.entry_time.dt.year >= a) & (tr.entry_time.dt.year <= b)].reset_index(drop=True)
        n = len(s)
        gp, gl = s[s > 0].sum(), -s[s < 0].sum()
        eq = s.cumsum()
        out.update({f"{label}_組數": n, f"{label}_勝率%": round(100 * (s > 0).mean(), 1) if n else 0.0,
                    f"{label}_點數": round(s.sum(), 0), f"{label}_每組平均": round(s.mean(), 1) if n else 0.0,
                    f"{label}_PF": round(gp / gl, 2) if gl > 0 else (99.0 if gp > 0 else 0.0),
                    f"{label}_扣最大一筆點數": round(s.sum() - s.max(), 0) if n else 0.0,
                    f"{label}_最大回撤點數": round(float((eq.cummax().clip(lower=0) - eq).max()), 0) if n else 0.0})
    return out


def passed(r):
    return (r["2025-2026_組數"] >= 10 and r["2025-2026_勝率%"] >= 50 and r["2025-2026_PF"] >= 1.5
            and r["2025-2026_扣最大一筆點數"] > 0)


def do_stage(name, cells, neigh, label_of, dist_of, par_of):
    """cells: list of keys; neigh(key)->list of keys; par_of(key)->dict of params to run."""
    global total_runs, total_fail
    jobs = [(f"opt/{name}/{label_of(k)}", {**BASE, **par_of(k)}) for k in cells]
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(run, jobs))
    total_runs += len(jobs)
    total_fail += sum(rc != 0 for _, rc in res)
    st = {k: stats(tag) for k, (tag, _) in zip(cells, jobs)}
    rows, best = [], None
    for k in cells:
        nb = [k] + [x for x in neigh(k) if x in st]
        ok = passed(st[k]) and all(st[x]["2025-2026_組數"] >= 10 for x in nb)
        score = statistics.median(st[x]["2025-2026_扣最大一筆點數"] for x in nb)
        rows.append({**par_of(k), **st[k], "鄰居數": len(nb) - 1, "分數": score, "候選": ok})
        if ok and (best is None or (score, -dist_of(k)) > (best[0], -dist_of(best[1]))):
            best = (score, k)
    df = pd.DataFrame(rows)
    df.to_csv(DOC / f"HAMMER_V010_OPT_{name}_20261203.csv", index=False, encoding="utf-8-sig")
    print(f"[{name}] {len(cells)} 組｜及格 {int(sum(passed(st[k]) for k in cells))} 組｜候選 {int(df['候選'].sum())} 組")
    return best, st


summary = []
for name, grid in STAGES:
    keys = list(grid)
    cells = list(itertools.product(*[range(len(grid[k])) for k in keys]))

    def par_of(c, keys=keys, grid=grid):
        return {**CUR, **{k: grid[k][i] for k, i in zip(keys, c)}}

    def neigh(c):
        out = []
        for d in range(len(c)):
            for step in (-1, 1):
                x = list(c)
                x[d] += step
                out.append(tuple(x))
        return out

    def label_of(c, keys=keys, grid=grid):
        return "_".join(f"{k}{grid[k][i]}" for k, i in zip(keys, c))

    def dist_of(c, keys=keys, grid=grid):
        return sum(abs(i - min(range(len(grid[k])), key=lambda j: abs(grid[k][j] - CUR[k]))) for k, i in zip(keys, c))

    best, st = do_stage(name, cells, neigh, label_of, dist_of, par_of)
    if best is None:
        print(f"[{name}] 沒有候選，維持目前值")
        row = {"階段": name, "定案": "沒有候選，維持目前值", "分數": None}
        row.update({k: CUR[k] for k in keys})
    else:
        score, c = best
        for k, i in zip(keys, c):
            CUR[k] = grid[k][i]
        row = {"階段": name, "定案": "、".join(f"{k}={grid[k][i]}" for k, i in zip(keys, c)), "分數": score, **st[c]}
        print(f"[{name}] 定案：{row['定案']}｜分數 {score}")
    summary.append(row)

# ---------- E 第二口：固定目標價 對 兩種回檔停利 ----------
name = "E_second_lot"
opts = [("M1", dict(TargetMode=1))]
opts += [(f"M2_{p}", dict(TargetMode=2, TrailPricePct=p)) for p in (0.3, 0.6, 0.9, 1.2, 1.5)]
opts += [(f"M3_{p}", dict(TargetMode=3, TrailGivePct=float(p))) for p in (20, 30, 40, 50, 60)]
if SMOKE:
    opts = opts[:3]
labels = [o[0] for o in opts]
pars = dict(opts)


def neigh_e(k):
    i = labels.index(k)
    return [labels[j] for j in (i - 1, i + 1) if 0 <= j < len(labels) and labels[j][:2] == k[:2]]


best, st = do_stage(name, labels, neigh_e, lambda k: k, lambda k: 0 if k == "M1" else 1,
                    lambda k: {**CUR, **pars[k]})
if best is None:
    summary.append({"階段": name, "定案": "沒有候選，維持固定目標價", "分數": None})
    FINAL = dict(CUR)
else:
    score, k = best
    FINAL = {**CUR, **pars[k]}
    summary.append({"階段": name, "定案": "、".join(f"{a}={b}" for a, b in pars[k].items()), "分數": score, **st[k]})
    print(f"[{name}] 定案：{summary[-1]['定案']}｜分數 {score}")

# ---------- 起點與最終 ----------
START = dict(VolLen=20, VolMult=1.5)
jobs = [("opt/_start", {**BASE, **START}), ("opt/_final", {**BASE, **FINAL})]
for j in jobs:
    run(j)
total_runs += 2
summary.insert(0, {"階段": "起點", "定案": "VolMode=3、VolLen=20、VolMult=1.5，其餘預設", **stats("opt/_start")})
summary.append({"階段": "最終", "定案": "、".join(f"{a}={b}" for a, b in FINAL.items()), **stats("opt/_final")})
pd.DataFrame(summary).to_csv(DOC / "HAMMER_V010_OPT_SUMMARY_20261203.csv", index=False, encoding="utf-8-sig")
print("最終參數：", {**BASE, **FINAL})
print(f"OPT 完成：5 個階段，共 {total_runs - 2} 組，{total_fail} 組失敗")
