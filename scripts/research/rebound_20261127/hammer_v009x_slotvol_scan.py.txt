"""【提案實驗】放量第三種算法（同時段量比，VolMode 3）測試：用 hammer_v009x_slotvol_ref.py 跑 12 組。
先跑：hammer_v009_missed.py（產生大反彈清單）
執行（在專案根目錄，約 30 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v009x_slotvol_scan.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：SLOTVOL 完成：12 組設定，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V009X_SLOTVOL_20261203.csv
判讀標準（跑之前寫死，2026-12-03）：2025–2026 組數 >= 10、獲利因子 >= 1.5、扣掉最大一筆為正；
  對照＝現行放量算法 1.5 倍（12 組）與 1.0 倍（17 組）。口徑：2 口、扣滑價每口每邊 5 點、支撐關。
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v009x_slotvol_ref.py"
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]
big = pd.read_csv(DOC / "HAMMER_V009_MISSED_20261203.csv", parse_dates=["買進時間"])
BIG = set(big["買進時間"])
TESTS = [("同時段 20 根 × %s" % v, dict(VolMode=3, VolLen=20, VolMult=v)) for v in (1.0, 1.25, 1.5, 2.0, 2.5, 3.0)]
TESTS += [("同時段 10 根 × %s" % v, dict(VolMode=3, VolLen=10, VolMult=v)) for v in (1.5, 2.0)]
TESTS += [("同時段 20 根 × %s＋上引線 2 倍" % v, dict(VolMode=3, VolLen=20, VolMult=v, UpperMaxRatio=2.0)) for v in (1.5, 2.0)]
TESTS += [("同時段 20 根 × %s＋下引線 1 倍" % v, dict(VolMode=3, VolLen=20, VolMult=v, WickMult=1.0)) for v in (1.5, 2.0)]


def run(job):
    n, (name, par) = job
    args = ["KeyMode=0"] + [f"{k}={v}" for k, v in par.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=slotvol/{n:02d}"],
                       capture_output=True, text=True, encoding="utf-8")
    return n, name, r.returncode


with ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(run, enumerate(TESTS)))
rows, fails = [], 0
for n, name, rc in res:
    f = DOC / f"hammer_v009/slotvol/{n:02d}/trades.csv"
    if rc != 0 or not f.exists():
        fails += 1
        continue
    try:
        tr = pd.read_csv(f, parse_dates=["entry_time"])
    except pd.errors.EmptyDataError:
        tr = pd.DataFrame(dict(entry_time=pd.to_datetime([]), net_pts=[]))
    row = {"設定": name}
    for label, a, bb in (("2025-2026", 2025, 2026), ("2020-2024", 2020, 2024)):
        s = tr.net_pts[(tr.entry_time.dt.year >= a) & (tr.entry_time.dt.year <= bb)].reset_index(drop=True)
        gp, gl = s[s > 0].sum(), -s[s < 0].sum()
        eq = s.cumsum()
        row.update({f"{label}_組數": len(s), f"{label}_勝率%": round(100 * (s > 0).mean(), 1) if len(s) else None,
                    f"{label}_點數": round(s.sum(), 0), f"{label}_每組平均": round(s.mean(), 1) if len(s) else None,
                    f"{label}_PF": round(gp / gl, 2) if gl > 0 else None,
                    f"{label}_扣最大一筆點數": round(s.sum() - s.max(), 0) if len(s) else 0,
                    f"{label}_最大回撤點數": round(float((eq.cummax().clip(lower=0) - eq).max()), 0) if len(s) else 0})
    hit = tr[tr.entry_time.isin(BIG)]
    row["抓到大反彈_根"] = len(hit)
    row["抓到的大反彈_實際賺點數"] = round(hit.net_pts.sum(), 0)
    row["夜盤進場組數_2025-2026"] = int(((tr.entry_time.dt.year >= 2025) & ~tr.entry_time.dt.hour.between(8, 13)).sum())
    rows.append(row)
pd.DataFrame(rows).to_csv(DOC / "HAMMER_V009X_SLOTVOL_20261203.csv", index=False, encoding="utf-8-sig")
print(f"SLOTVOL 完成：{len(rows)} 組設定，{fails} 組失敗")
