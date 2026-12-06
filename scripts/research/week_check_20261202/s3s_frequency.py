"""S3_S v0.1.0（MC 11/21 報表，102 筆）進場頻率與空窗期。
Usage: python -X utf8 scripts/research/week_check_20261202/s3s_frequency.py docs/ops/S3S_rerun_20261120/MC_S3S_scan1_55_20261121.xls
"""
import collections, datetime as dt, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402
tr = trades(load(sys.argv[1]))
E = [dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M") for t in tr]
X = [dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M") for t in tr]
net = [float(t["net_ntd"]) for t in tr]
print(f"筆數 {len(tr)}，{E[0]:%Y-%m-%d} ～ {X[-1]:%Y-%m-%d}，淨利 {sum(net):,.0f}（大台 2 口）")
yr = collections.defaultdict(lambda: [0, 0.0])
for e, n in zip(E, net):
    yr[e.year][0] += 1; yr[e.year][1] += n
print("年    筆數  淨利")
for y in sorted(yr): print(f"{y}  {yr[y][0]:4d}  {yr[y][1]:12,.0f}")
gaps = sorted(((E[i] - X[i - 1]).days, X[i - 1], E[i]) for i in range(1, len(E)))
print("出場到下一次進場的空窗（天）：中位數", gaps[len(gaps) // 2][0], "；最長 5 次：")
for g in gaps[-5:][::-1]: print(f"  {g[0]} 天：{g[1]:%Y-%m-%d} → {g[2]:%Y-%m-%d}")
mon = collections.Counter(e.strftime("%Y-%m") for e in E)
months = sorted({f"{y}-{m:02d}" for y in range(E[0].year, X[-1].year + 1) for m in range(1, 13)
                 if f"{y}-{m:02d}" >= E[0].strftime('%Y-%m') and f"{y}-{m:02d}" <= X[-1].strftime('%Y-%m')})
zero = sum(1 for mm in months if mon[mm] == 0)
print(f"有交易的月份 {len(months) - zero}/{len(months)}；沒交易的月份 {zero}")
