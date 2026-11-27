"""S3_S：下跌速度、2025–2026 抓到／沒抓到的急跌（推論）。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_episodes.py <TXF1 1 分鐘.txt> <S3_S MC 報表.xls>
"""
import bisect, datetime as dt, statistics as st, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402
from s3s_exit_replay import load_1m  # noqa: E402
f1, rep = sys.argv[1:3]
ts, O, H, L, C, V = load_1m(f1, 2024)
T = trades(load(rep))
for t in T:
    t["e"] = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M"); t["x"] = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M"); t["net"] = t["net_ntd"] / 20
# 1. 停利筆：幾分鐘跌到 2 ATR
tp = [t for t in T if t["exit_label"] == "SX_VS_TP"]
mins = sorted((t["x"] - t["e"]).total_seconds() / 60 for t in tp)
q = lambda p: mins[int(p * (len(mins) - 1))]
print(f"停利 {len(tp)} 筆：進場到停利 最快 {mins[0]:.0f} 分、25% {q(.25):.0f} 分、中位 {q(.5):.0f} 分、75% {q(.75):.0f} 分、最慢 {mins[-1]:.0f} 分")
print(f"  60 分鐘內到停利：{sum(m <= 60 for m in mins)} 筆；4 小時內：{sum(m <= 240 for m in mins)} 筆")
# 2. 2025–2026 每日：前一日收盤（13:45）到當天（含夜盤至隔日 05:00）最大跌幅；前 60 日漲跌
day_close = {}
for t_, c in zip(ts, C):
    if 8 <= t_.hour and t_.hour * 60 + t_.minute <= 825:
        day_close[t_.date()] = c
days = sorted(day_close)
rows = []
for i in range(61, len(days)):
    d0, d = days[i - 1], days[i]
    a = bisect.bisect_left(ts, dt.datetime.combine(d0, dt.time(15, 0))); b = bisect.bisect_right(ts, dt.datetime.combine(d, dt.time(13, 45)))
    if b <= a or d.year < 2025:
        continue
    # 這個交易日（前一晚夜盤＋當天日盤）內，先高後低的最大跌幅
    hi = -1e9; dd = 0; hi_t = lo_t = None
    for k in range(a, b):
        if H[k] > hi: hi, cand = H[k], ts[k]
        if hi - L[k] > dd: dd, hi_t, lo_t = hi - L[k], cand, ts[k]
    r60 = day_close[d0] / day_close[days[i - 61]] - 1
    held = [t for t in T if t["e"] <= lo_t and t["x"] >= hi_t]
    rows.append((dd / day_close[d0], d, hi_t, lo_t, dd, r60, held))
rows.sort(key=lambda r: -r[0])
print("\n2025–2026 單一交易日內最大跌幅前 20 名（夜盤＋日盤；跌幅＝當日最高到之後最低）")
print("| 交易日 | 跌幅 | 點數 | 高→低時間 | 前 60 日漲跌 | S3_S 有沒有在場 | S3_S 那幾筆淨利 |")
print("|---|---|---|---|---|---|---|")
for p, d, a_, b_, dd, r60, held in rows[:20]:
    print(f"| {d} | {p * 100:.1f}% | {dd:.0f} | {a_:%m-%d %H:%M}→{b_:%m-%d %H:%M} | {r60 * 100:+.0f}% | {'有' if held else '沒有'} | {sum(t['net'] for t in held):,.0f} |")
caught = sum(1 for r in rows[:20] if r[6])
print(f"\n前 20 大急跌，S3_S 在場 {caught} 次；其中前 60 日上漲（多頭格局）的有 {sum(1 for r in rows[:20] if r[5] > 0)} 次，S3_S 在場 {sum(1 for r in rows[:20] if r[5] > 0 and r[6])} 次")
# 3. 2025–2026 抓到的每段（3 天內連續算同一段）
S = [t for t in T if t["e"].year >= 2025]
eps, cur = [], [S[0]]
for x, y in zip(S, S[1:]):
    if (y["e"] - x["x"]).days < 3: cur.append(y)
    else: eps.append(cur); cur = [y]
eps.append(cur)
print("\n2025–2026 S3_S 的每一段")
print("| 期間 | 筆數 | 淨利 | 前 60 日漲跌 | 段內最大浮盈（點） |")
print("|---|---|---|---|---|")
for g in eps:
    d0 = g[0]["e"].date(); i = bisect.bisect_left(days, d0)
    r60 = day_close[days[i - 1]] / day_close[days[i - 61]] - 1 if i >= 61 else float("nan")
    a = bisect.bisect_left(ts, g[0]["e"]); b = bisect.bisect_right(ts, g[-1]["x"])
    mfe = max(t["entry_px"] - min(L[bisect.bisect_left(ts, t["e"]):bisect.bisect_right(ts, t["x"])] or [t["entry_px"]]) for t in g)
    print(f"| {g[0]['e']:%Y-%m-%d}～{g[-1]['x']:%m-%d} | {len(g)} | {sum(t['net'] for t in g):,.0f} | {r60 * 100:+.0f}% | {mfe:.0f} |")
