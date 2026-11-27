"""S3_S 說明用統計（MC 現行版報表 → 微台 2 口）。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_explain_stats.py <S3_S MC 報表.xls>
"""
import collections, datetime as dt, statistics as st, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402
T = trades(load(sys.argv[1]))
for t in T:
    t["e"] = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M"); t["x"] = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M")
    t["net"] = t["net_ntd"] / 20; t["pts"] = t["entry_px"] - t["exit_px"]; t["bp"] = t["pts"] / t["entry_px"] * 10000
    t["h"] = (t["x"] - t["e"]).total_seconds() / 3600
W = [t for t in T if t["net"] > 0]; Lo = [t for t in T if t["net"] <= 0]
print(f"筆數 {len(T)} 勝率 {len(W)/len(T)*100:.1f}% 平均賺 {st.mean(t['net'] for t in W):,.0f} 平均賠 {st.mean(t['net'] for t in Lo):,.0f} 賺賠比 {st.mean(t['net'] for t in W)/-st.mean(t['net'] for t in Lo):.2f}")
print(f"持有時間中位 {st.median(t['h'] for t in T):.1f} 小時；賺的 {st.median(t['h'] for t in W):.1f}、賠的 {st.median(t['h'] for t in Lo):.1f}")
print("出場方式：")
for k, v in collections.Counter(t["exit_label"] for t in T).most_common():
    g = [t for t in T if t["exit_label"] == k]
    print(f"  {k} {v} 筆 平均 {st.mean(x['net'] for x in g):,.0f} 合計 {sum(x['net'] for x in g):,.0f} 平均點數 {st.mean(x['pts'] for x in g):.0f}")
print("逐年（每筆平均：元、點、萬分之）：")
for y in sorted({t['x'].year for t in T}):
    g = [t for t in T if t["x"].year == y]
    print(f"  {y} {len(g)} 筆 淨 {sum(t['net'] for t in g):,.0f} 勝率 {sum(t['net']>0 for t in g)/len(g)*100:.0f}% 每筆 {st.mean(t['net'] for t in g):,.0f} 元 / {st.mean(t['pts'] for t in g):.0f} 點 / {st.mean(t['bp'] for t in g):.1f} bp  進場價中位 {st.median(t['entry_px'] for t in g):,.0f}")
cut = dt.datetime(2026, 7, 26)
for lab, g in (("7/26 前", [t for t in T if t["x"] < cut]), ("7/26 後", [t for t in T if t["x"] >= cut])):
    print(f"{lab}: {len(g)} 筆 淨 {sum(t['net'] for t in g):,.0f} 每筆 {st.mean(t['bp'] for t in g):.1f} bp 勝率 {sum(t['net']>0 for t in g)/len(g)*100:.0f}%")
day = [t for t in T if 845 <= t["e"].hour * 100 + t["e"].minute <= 1345]; ngt = [t for t in T if t not in day]
print(f"日盤進場 {len(day)} 筆 淨 {sum(t['net'] for t in day):,.0f}；夜盤進場 {len(ngt)} 筆 淨 {sum(t['net'] for t in ngt):,.0f}")
# 一段崩盤裡連續進場（同一段 = 前一筆出場到下一筆進場 < 3 天）
eps, cur = [], [T[0]]
for a, b in zip(T, T[1:]):
    if (b["e"] - a["x"]).days < 3: cur.append(b)
    else: eps.append(cur); cur = [b]
eps.append(cur)
eps.sort(key=lambda g: -sum(t["net"] for t in g))
print(f"行情段數 {len(eps)}；最賺 5 段：")
for g in eps[:5]: print(f"  {g[0]['e']:%Y-%m-%d}～{g[-1]['x']:%m-%d} {len(g)} 筆 {sum(t['net'] for t in g):,.0f}")
print("最虧 3 段：")
for g in eps[-3:]: print(f"  {g[0]['e']:%Y-%m-%d}～{g[-1]['x']:%m-%d} {len(g)} 筆 {sum(t['net'] for t in g):,.0f}")
