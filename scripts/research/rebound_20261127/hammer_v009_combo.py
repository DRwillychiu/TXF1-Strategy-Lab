"""Hammer_Long v0.0.9 進場條件組合比較：5 個進場條件各取幾個強度，全部組合跑一遍。
用途：回答「2025–2026 至少 10 組，同時每組效率更好」要從哪幾個條件下手；不是用來挑最佳值。
執行（在專案根目錄，約 4 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v009_combo.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：COMBO 完成：128 組設定，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V009_COMBO_20261203.csv（每組設定一列）
     docs/research/rebound_20261127/hammer_v009/combo/<設定>/trades.csv（逐筆）

判讀標準（跑之前寫死，2026-12-03）：
  1. 門檻：2025–2026 組數 >= 10（Willy 12/3 目標）。
  2. 排序：先看「2025–2026 扣掉最大一筆後的點數」，再看獲利因子、每組平均。
  3. 對照：v0.0.9 預設（支撐開，5 組）與支撐關（12 組）。
  4. 一共試 128 組，報告必須寫出這個數字；只有 2 年資料、每組十幾筆，排名第一的不等於之後會賺。
口徑：2 口、扣滑價每口每邊 5 點、點數（1 點 200 元）；其他參數維持 v0.0.9 預設（MinHoldToFlat 60）。
"""
import itertools
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v009_ref.py"
BASE = ROOT / "docs/research/rebound_20261127/hammer_v009/combo"
DATA = sys.argv[1]

GRID = {
    "FadeDropPct": [0.0, 0.2, 0.3, 0.37632523647990723],
    "VolMult": [0.0, 1.0, 1.25, 1.5],
    "TrendMode": [2, 4],
    "KeyMode": [0, 2],
    "CandleColor": [0, 2],
}
keys = list(GRID)
jobs = [dict(zip(keys, vals)) for vals in itertools.product(*GRID.values())]
PERIODS = [("2025-2026", 2025, 2026), ("2020-2024", 2020, 2024), ("2020起", 2020, 2026)]


def name(j):
    return "D{:.4f}_V{}_T{}_K{}_C{}".format(j["FadeDropPct"], j["VolMult"], j["TrendMode"], j["KeyMode"], j["CandleColor"])


def run(j):
    args = [f"{k}={v}" for k, v in j.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=combo/{name(j)}"],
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
    row = {"跌幅門檻%": round(j["FadeDropPct"], 4), "放量倍數": j["VolMult"], "趨勢": j["TrendMode"],
           "支撐": j["KeyMode"], "顏色": j["CandleColor"]}
    for label, a, b in PERIODS:
        s = tr.net_pts[(yr >= a) & (yr <= b)].reset_index(drop=True) if len(tr) else pd.Series(dtype=float)
        st = stat(s)
        row.update({f"{label}_組數": st["n"], f"{label}_勝率%": st["win"], f"{label}_點數": st["net"],
                    f"{label}_每組平均": st["avg"], f"{label}_PF": st["pf"],
                    f"{label}_扣最大一筆點數": st["net_ex"], f"{label}_最大回撤點數": st["mdd"]})
    rows.append(row)
out = ROOT / "docs/research/rebound_20261127/HAMMER_V009_COMBO_20261203.csv"
pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")
print("輸出：", out)
print(f"COMBO 完成：{len(rows)} 組設定，{fails} 組失敗")
