"""L6 下殺斜率門檻放寬對照（2019-01-01～2026-12-02 11:20，上架版 Python 引擎，只改 MinSlope_Rate）。
Usage: python -X utf8 scripts/research/week_check_20261202/l6_slope_relax.py "<TXF1 1 分鐘.txt>"

判斷標準（看結果前寫死，2026-12-02）：
  放寬版要同時做到才算「現行濾網太嚴」：
  1. 全期淨利 > 現行 × 1.10
  2. 2025-01-01 之後淨利 > 現行
  3. 依交易順序算的最大回撤 ≤ 現行 × 1.10
  4. 多出來的交易（現行沒有、放寬版才有的進場時間）平均每筆 > 0
  任何一條不過 → 維持 0.05。就算通過，實戰測試期（到 2027-01-05）也不改上架邏輯，只列為之後的候選。
口徑：net_ntd ＝ 大台 2 口、每口每邊 1,000 元（同 MC 回測）；微台 2 口 ＝ ÷20。
"""
import datetime as dt
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.quotes.bars5 import aggregate_5m
from txfcore.quotes.history import MC12MinuteSource
from txfcore.strategies import l6_macrossshort_v100 as m

P = sys.argv[1]
bars = aggregate_5m(MC12MinuteSource(P, validate=False).stream(), dt.datetime(2019, 1, 1), dt.datetime(2026, 12, 31))
base = m.load_params()
MC_START = dt.datetime(2020, 1, 1)


def stats(tr):
    tr = [t for t in tr if t.entry_dt >= MC_START and t.exit_dt]
    eq = pk = mdd = 0.0
    yr = defaultdict(float)
    for t in tr:
        eq += t.net_ntd; pk = max(pk, eq); mdd = max(mdd, pk - eq)
        yr[t.entry_dt.year] += t.net_ntd
    recent = sum(t.net_ntd for t in tr if t.entry_dt >= dt.datetime(2025, 1, 1))
    return dict(n=len(tr), net=eq, mdd=mdd, recent=recent, yr=dict(yr), tr=tr)


res = {}
for rate in (0.05, 0.04, 0.03, 0.02, 0.0, -1e9):
    p = dict(base); p["MinSlope_Rate"] = rate
    res[rate] = stats(m.run(bars, p).trades)
cur = res[0.05]
cur_e = {t.entry_dt for t in cur["tr"]}
years = sorted(cur["yr"])
print(f"資料到 {bars[-1].dt:%Y-%m-%d %H:%M}；統計 2020-01-01 起（MC 報表起點）；金額＝大台 2 口 net_ntd")
print("門檻      筆數  全期淨利     2025起淨利   最大回撤   多出筆數 多出平均   " + " ".join(f"{y}" for y in years))
for rate, s in res.items():
    extra = [t for t in s["tr"] if t.entry_dt not in cur_e]
    ea = sum(t.net_ntd for t in extra) / len(extra) if extra else 0.0
    name = "關閉" if rate < -1 else f"{rate:.2f}"
    print(f"{name:6} {s['n']:6d} {s['net']:12,.0f} {s['recent']:12,.0f} {s['mdd']:10,.0f} {len(extra):6d} {ea:10,.0f}   "
          + " ".join(f"{s['yr'].get(y, 0):9,.0f}" for y in years))
    if rate != 0.05:
        ok = [s["net"] > cur["net"] * 1.10, s["recent"] > cur["recent"], s["mdd"] <= cur["mdd"] * 1.10, ea > 0]
        print(f"       判斷：全期+10% {ok[0]}｜2025起較好 {ok[1]}｜回撤 {ok[2]}｜多出交易為正 {ok[3]} → {'通過' if all(ok) else '不通過'}")
print("\n=== 放寬版在 12/1–12/2 會不會進場 ===")
for rate, s in res.items():
    rec = [t for t in s["tr"] if t.entry_dt >= dt.datetime(2026, 12, 1)]
    name = "關閉" if rate < -1 else f"{rate:.2f}"
    print(f"{name}: " + ("; ".join(f"{t.entry_dt:%m/%d %H:%M} {t.entry_label} @{t.entry_px:.0f} → {t.exit_dt:%m/%d %H:%M} {t.exit_label} @{t.exit_px:.0f} ({t.entry_px - t.exit_px:+.0f} 點)"
                              for t in rec) or "無"))
