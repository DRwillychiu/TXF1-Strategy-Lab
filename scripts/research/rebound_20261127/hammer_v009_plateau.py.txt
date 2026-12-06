"""Hammer_Long v0.0.9 高原檢查：128 組組合比較後，放量倍數 1.0 最一致，這支檢查它的鄰近值是不是一片都好。
執行（在專案根目錄，約 2 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v009_plateau.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：PLATEAU 完成：48 組設定，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V009_PLATEAU_20261203.csv
     docs/research/rebound_20261127/hammer_v009/plateau/<設定>/trades.csv

判讀標準（跑之前寫死，2026-12-03）：
  A 區（30 組）：放量倍數 0.8／0.9／1.0／1.1／1.25 × 跌幅門檻 0.2／0.25／0.3／0.35／0.3763／0.45，紅黑都做、趨勢 4、支撐關。
     高原＝某一格和它上下左右相鄰的格，2025–2026 都 >= 10 組而且扣掉最大一筆仍為正。
  B 區（20 組，其中 2 組和 A 區重複，合計 48 組）：停損比例 0.2／0.3333／0.5／0.6667／1.0 × 放量倍數 1.0／1.5 × 跌幅門檻 0.3／0.3763。
     看停損放寬的改善在放量 1.0 之下是否還在。
  連同先前 98＋28＋128 組，總共試過 302 組；只有 2 年、每組十幾筆，結果只用來縮小 MC 最佳化範圍。
口徑：2 口、扣滑價每口每邊 5 點、點數（1 點 200 元）。
"""
import itertools
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v009_ref.py"
BASE = ROOT / "docs/research/rebound_20261127/hammer_v009/plateau"
DATA = sys.argv[1]

D = 0.37632523647990723
jobs = [dict(FadeDropPct=d, VolMult=v, TrendMode=4, KeyMode=0, CandleColor=0, StopFrac=0.3333333)
        for v, d in itertools.product([0.8, 0.9, 1.0, 1.1, 1.25], [0.2, 0.25, 0.3, 0.35, D, 0.45])]
jobs += [dict(FadeDropPct=d, VolMult=v, TrendMode=4, KeyMode=0, CandleColor=0, StopFrac=sf)
         for sf, v, d in itertools.product([0.2, 0.3333333, 0.5, 0.6667, 1.0], [1.0, 1.5], [0.3, D])]
seen, uniq = set(), []
for j in jobs:
    k = tuple(j.items())
    if k not in seen:
        seen.add(k)
        uniq.append(j)
jobs = uniq
PERIODS = [("2025-2026", 2025, 2026), ("2020-2024", 2020, 2024), ("2020起", 2020, 2026)]


def name(j):
    return "D{:.4f}_V{}_S{:.4f}".format(j["FadeDropPct"], j["VolMult"], j["StopFrac"])


def run(j):
    args = [f"{k}={v}" for k, v in j.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=plateau/{name(j)}"],
                       capture_output=True, text=True, encoding="utf-8")
    return j, r.returncode, r.stderr[-300:]


def stat(s):
    if len(s) == 0:
        return dict(n=0, win=None, net=0.0, avg=None, pf=None, net_ex=0.0, mdd=0.0)
    gp, gl = s[s > 0].sum(), -s[s < 0].sum()
    eq = s.cumsum()
    mdd = float((eq.cummax().clip(lower=0) - eq).max())
    return dict(n=len(s), win=round(100 * (s > 0).mean(), 1), net=round(s.sum(), 0), avg=round(s.mean(), 1),
                pf=round(gp / gl, 2) if gl > 0 else None, net_ex=round(s.sum() - s.max(), 0), mdd=round(mdd, 0))


with ThreadPoolExecutor(max_workers=6) as ex:
    results = list(ex.map(run, jobs))

rows, fails = [], 0
for j, rc, err in results:
    f = BASE / name(j) / "trades.csv"
    if rc != 0 or not f.exists():
        fails += 1
        print("失敗：", name(j), err)
        continue
    try:
        tr = pd.read_csv(f)
    except pd.errors.EmptyDataError:
        tr = pd.DataFrame(columns=["entry_time", "net_pts"])
    yr = pd.to_datetime(tr.entry_time).dt.year if len(tr) else pd.Series(dtype=int)
    row = {"跌幅門檻%": round(j["FadeDropPct"], 4), "放量倍數": j["VolMult"], "停損比例": round(j["StopFrac"], 4)}
    for label, a, b in PERIODS:
        s = tr.net_pts[(yr >= a) & (yr <= b)].reset_index(drop=True) if len(tr) else pd.Series(dtype=float)
        st = stat(s)
        row.update({f"{label}_組數": st["n"], f"{label}_勝率%": st["win"], f"{label}_點數": st["net"],
                    f"{label}_每組平均": st["avg"], f"{label}_PF": st["pf"],
                    f"{label}_扣最大一筆點數": st["net_ex"], f"{label}_最大回撤點數": st["mdd"]})
    rows.append(row)
out = ROOT / "docs/research/rebound_20261127/HAMMER_V009_PLATEAU_20261203.csv"
pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")
print("輸出：", out)
print(f"PLATEAU 完成：{len(rows)} 組設定，{fails} 組失敗")
