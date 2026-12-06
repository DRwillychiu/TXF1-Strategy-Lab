"""Hammer_Long v0.0.7 參數逐一掃描：一次只改一個參數（其他維持 v0.0.7 預設），看樣本數與三段期間表現。
用途：決定 MC 最佳化的範圍（哪些值還有足夠樣本），不是用來挑最佳值。
執行（在專案根目錄）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v007_scan.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：SCAN 完成：N 組設定，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V007_PARAM_SCAN_20261202.csv（每組設定一列）
     docs/research/rebound_20261127/hammer_v007/scan/<參數>_<值>/trades.csv（逐筆）
口徑：2020 起、2 口、扣滑價每口每邊 5 點、點數；三段＝2020–2022、2023–2024、2025–2026。
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v007_ref.py"
BASE = ROOT / "docs/research/rebound_20261127/hammer_v007/scan"
DATA = sys.argv[1]

GRID = {
    "CandleColor": [0, 1, 2],
    "WickMult": [1.5, 2, 2.5, 3, 3.5, 4],
    "UpperMaxRatio": [0.25, 0.5, 0.75, 1, 1.5, 2],
    "MinBody": [1, 3, 5, 10, 15, 20],
    "MaxLowerWick": [0, 30, 60, 100, 150],
    "StopFrac": [0.2, 0.25, 0.3333333, 0.5, 0.6667, 1.0],
    "MoveOffset": [0, 3, 5, 10],
    "LowBreakFrom": [2, 3],
    "TrendMode": [0, 2],
    "TrendLen": [10, 20, 30, 40, 60],
    "TrendShift": [1, 3, 5, 10],
    "WaveLen": [3, 4, 5, 6, 8, 10],
    "FadeDropPct": [0, 0.2, 0.3, 0.3763, 0.5, 0.75, 1.0],
    "VolLen": [5, 10, 14, 20, 30],
    "VolMult": [1.0, 1.25, 1.5, 1.75, 2.0, 2.5],
    "MALen": [3, 5, 8, 10, 20],
    "TargetLen": [3, 5, 8, 10, 20],
    "MinHoldToFlat": [0, 60, 120],
}
jobs = [("base", "default", [])]
for k, vals in GRID.items():
    for v in vals:
        jobs.append((k, str(v), [f"{k}={v}"]))
# 放量第二種：前 VolLen 根平均 × VolMult
for v in GRID["VolLen"]:
    jobs.append(("VolMode2_VolLen", str(v), ["VolMode=2", f"VolLen={v}"]))
for v in GRID["VolMult"]:
    jobs.append(("VolMode2_VolMult", str(v), ["VolMode=2", f"VolMult={v}"]))

PERIODS = [("2020-2022", 2020, 2022), ("2023-2024", 2023, 2024), ("2025-2026", 2025, 2026), ("2020起", 2020, 2026)]


def run(job):
    name, val, args = job
    tag = f"scan/{name}_{val}"
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag={tag}"],
                       capture_output=True, text=True, encoding="utf-8")
    return job, r.returncode, r.stderr[-300:]


def stat(s):
    if len(s) == 0:
        return dict(n=0, win=None, net=0.0, pf=None, net_ex=0.0)
    gp, gl = s[s > 0].sum(), -s[s < 0].sum()
    return dict(n=len(s), win=round(100 * (s > 0).mean(), 1), net=round(s.sum(), 0),
                pf=round(gp / gl, 2) if gl > 0 else None, net_ex=round(s.sum() - s.max(), 0))


with ThreadPoolExecutor(max_workers=6) as ex:
    results = list(ex.map(run, jobs))

rows, fails = [], 0
for (name, val, args), rc, err in results:
    f = BASE / f"{name}_{val}" / "trades.csv"
    if rc != 0 or not f.exists():
        fails += 1
        print("失敗：", name, val, err)
        continue
    try:
        tr = pd.read_csv(f)
    except pd.errors.EmptyDataError:
        tr = pd.DataFrame(columns=["entry_time", "net_pts"])
    yr = pd.to_datetime(tr.entry_time).dt.year if len(tr) else pd.Series(dtype=int)
    row = {"參數": name, "值": val}
    for label, a, b in PERIODS:
        st = stat(tr.net_pts[(yr >= a) & (yr <= b)]) if len(tr) else stat(pd.Series(dtype=float))
        row.update({f"{label}_組數": st["n"], f"{label}_勝率%": st["win"], f"{label}_點數": st["net"],
                    f"{label}_PF": st["pf"], f"{label}_扣最大一筆點數": st["net_ex"]})
    rows.append(row)
out = ROOT / "docs/research/rebound_20261127/HAMMER_V007_PARAM_SCAN_20261202.csv"
pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")
print("輸出：", out)
print(f"SCAN 完成：{len(rows)} 組設定，{fails} 組失敗")
