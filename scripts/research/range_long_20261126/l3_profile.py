"""L3（現行上架的盤整多）用和 range_long.py 同一套指標：勝率、平均賺賠、盈虧比、每筆期望值、u 的 t 值、趨勢格局、波動、前後兩段。
另算「同一筆交易的停利停損點數，換成隨便挑時間進場」的位置優勢（同月份 ±15 天，各 10 次，時間出場用該筆實際持有時間）。
輸入：體檢逐筆 scripts/research/tearsheet_20261126/out/trades_L3_base.csv（Python 移植版，MC 11/22 報表 524 筆逐筆相同）。
Usage: python -X utf8 scripts/research/range_long_20261126/l3_profile.py
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import range_long as R  # noqa: E402  （重用資料、ATR、趨勢與波動分類、first_exit、summ）

EP = R.EPOCH


def mi(s):
    return int((np.datetime64(s.replace(" ", "T")) - EP).astype("timedelta64[m]").astype(np.int64))


rows = list(csv.DictReader((R.ROOT / "scripts/research/tearsheet_20261126/out/trades_L3_base.csv").open(encoding="utf-8")))
T = {}
for r in rows:
    k = (r["entry_dt"], r["entry_label"])
    t = T.setdefault(k, {"entry": r["entry_dt"], "e": float(r["entry_px"]), "net_ntd": 0.0, "last": r["exit_dt"], "xs": []})
    t["net_ntd"] += float(r["net_ntd"])
    t["last"] = max(t["last"], r["exit_dt"])
    t["xs"].append(float(r["exit_px"]))
rng = np.random.default_rng(3)
out = []
for t in sorted(T.values(), key=lambda x: x["entry"]):
    e_min = mi(t["entry"]) - 15                          # MC 戳記是 15 分 K 結束時間；進場在該根內
    i = int(np.searchsorted(R.TS, e_min, "right"))
    di = int(np.searchsorted(R.dts, R.TS[i], "right") - 1)
    net_pts = t["net_ntd"] / 400.0                       # 大台 2 口 → 每口點數（已含成本）
    hold = max(mi(t["last"]) - e_min, 60)
    gross = net_pts + R.COST
    W = max(gross, 0) if gross > 0 else None
    out.append({"i": i, "e": t["e"], "net": net_pts, "A": float(R.ATR[di]), "y": int(t["entry"][:4]),
                "trend": int(R.TREND[di]), "reg": int(R.REG[di]), "hold": hold, "W": 1.0, "L": 1.0})
s = R.summ(out)
s["h1"] = R.summ([t for t in out if t["y"] <= 2021])
s["h2"] = R.summ([t for t in out if t["y"] >= 2022])
s["trend"] = {nm: R.summ([t for t in out if t["trend"] == g]) for g, nm in enumerate(["多頭", "空頭", "盤整"])}
s["vol"] = {nm: R.summ([t for t in out if t["reg"] == g]) for g, nm in enumerate(["低", "中", "高"])}
years = sorted({t["y"] for t in out})
s["years"] = {y: round(sum(t["net"] for t in out if t["y"] == y), 1) for y in years}
s["pos_year_share"] = round(sum(1 for v in s["years"].values() if v > 0) / len(years), 3)
# 位置優勢：同月份隨便進場、持有同樣時間（L3 停利停損是動態的，這裡只比「同持有時間的漂移」）
d = []
for t in out:
    lo = int(np.searchsorted(R.TS, R.TS[t["i"]] - 15 * 1440))
    hi = min(int(np.searchsorted(R.TS, R.TS[t["i"]] + 15 * 1440)) - 1, len(R.TS) - 2)
    b = []
    for j in rng.integers(lo, hi, 10):
        k = min(int(np.searchsorted(R.TS, R.TS[j] + t["hold"], "right")) - 1, len(R.TS) - 1)
        b.append(float(R.C[k] - R.C[j]) - R.COST)
    d.append((t["net"] - float(np.mean(b))) / t["A"])
d = np.array(d)
s["loc_edge_u"] = round(float(d.mean()), 4)
s["loc_t"] = round(float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))), 2)
print(f"L3：{s['n']} 筆（{years[0]}–{years[-1]}）｜勝率 {s['win']:.1%}｜平均賺 {s['avg_win']} 點、平均賠 {s['avg_loss']} 點、盈虧比 {s['payoff']}")
print(f"每筆期望值 {s['exp_pts']} 點（每口、扣成本）｜u 平均 {s['u_mean']} t={s['t']}｜最大單筆 {s['worst_pts']} 點、最長連虧 {s['max_losing_streak']}")
print(f"對同月份隨便進場、持有同樣時間：u 差 {s['loc_edge_u']} t={s['loc_t']}")
print(f"2017–21：{s['h1']['n']} 筆 期望 {s['h1']['exp_pts']} 點 t={s['h1']['t']}｜2022–26：{s['h2']['n']} 筆 期望 {s['h2']['exp_pts']} 點 t={s['h2']['t']}｜正年比例 {s['pos_year_share']:.0%}")
for nm, v in s["trend"].items():
    print(f"  趨勢 {nm}：{v.get('n')} 筆 勝率 {v.get('win')} 盈虧比 {v.get('payoff')} 期望 {v.get('exp_pts')} 點 t={v.get('t')}")
for nm, v in s["vol"].items():
    print(f"  波動 {nm}：{v.get('n')} 筆 勝率 {v.get('win')} 盈虧比 {v.get('payoff')} 期望 {v.get('exp_pts')} 點 t={v.get('t')}")
print("逐年（每口點數合計）：", "  ".join(f"{y}:{v:+.0f}" for y, v in s["years"].items()))
(HERE / "out/l3_profile.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
