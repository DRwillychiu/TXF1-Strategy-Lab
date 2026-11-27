"""L3 大週期濾網的機會成本（規格：docs/ops/l3_filter_cost_20261127/L3_FILTER_criteria_20261127.md，跑之前寫死）。
把 60 分趨勢、日線濾網改成永遠成立（只換掉策略模組裡的 average；其他規則不動），比較多出來的交易。
Usage: python -X utf8 scripts/research/l3_filter_cost_20261127/l3_filter_cost.py
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts/research/tearsheet_20261126"))
import ts_engine as E  # noqa: E402
import txfcore.strategies.l3_consollong_v110 as L3  # noqa: E402
from txfcore.quotes import fast  # noqa: E402

REAL_AVG = L3.average
FLAGS = {"no60": False, "noD": False}


def patched(series, n):
    if FLAGS["no60"] and n == 12:            # 60 分 MA12
        return -1e18
    if FLAGS["noD"] and n in (20, 60):       # 日 MA20／MA60
        return -1e18
    return REAL_AVG(series, n)


L3.average = patched
assert L3.DEFAULT_PARAMS["MA_Len"] == 12 and L3.DEFAULT_PARAMS["Daily_MA_Fast"] == 20 and L3.DEFAULT_PARAMS["Daily_MA_Slow"] == 60

# 日 ATR(20)（已收盤）
EP = np.datetime64("1970-01-01T00:00")
M = fast.load_minutes(E.DATA)
D = M.daily()
dh, dl, dc, dts = D.h, D.l, D.c, D.ts
tr = np.maximum(dh[1:] - dl[1:], np.maximum(abs(dh[1:] - dc[:-1]), abs(dl[1:] - dc[:-1])))
ATR = np.full(len(dc), np.nan)
for i in range(20, len(dc)):
    ATR[i] = tr[i - 20:i].mean()


def mi(s):
    return int((np.datetime64(s.replace(" ", "T")) - EP).astype("timedelta64[m]").astype(np.int64))


def trades(rows):
    T = {}
    for r in rows:
        k = r[0]
        t = T.setdefault(k, {"entry": r[0], "net": 0.0})
        t["net"] += r[7]
    out = []
    for t in sorted(T.values(), key=lambda x: x["entry"]):
        j = int(np.searchsorted(dts, mi(t["entry"]), "right") - 1)
        p = t["net"] / 400.0
        out.append({"entry": t["entry"], "pts": p, "u": p / ATR[j], "y": int(t["entry"][:4]), "ntd": t["net"]})
    return out


def summ(tr_):
    if not tr_:
        return {"n": 0}
    p = np.array([t["pts"] for t in tr_])
    u = np.array([t["u"] for t in tr_])
    w = p > 0
    aw = float(p[w].mean()) if w.any() else 0.0
    al = float(-p[~w].mean()) if (~w).any() else 0.0
    se = u.std(ddof=1) / np.sqrt(len(u)) if len(u) > 1 else float("nan")
    return {"n": len(tr_), "win": round(float(w.mean()), 3), "payoff": round(aw / al, 2) if al else None,
            "exp_pts": round(float(p.mean()), 1), "u_sum": round(float(u.sum()), 2),
            "t": round(float(u.mean() / se), 2) if se == se and se > 0 else None}


def mdd(tr_):
    eq = pk = dd = 0.0
    for t in tr_:
        eq += t["ntd"]
        pk = max(pk, eq)
        dd = min(dd, eq - pk)
    return round(dd)


feed = E.Feed("L3")
VAR = {"F0": (False, False, {}), "F1": (True, False, {}), "F2": (False, True, {}), "F3": (True, True, {}),
       "F4": (False, False, {"Night_Only": False})}
NAME = {"F0": "現行", "F1": "關 60 分趨勢", "F2": "關日線", "F3": "兩個都關", "F4": "不限夜盤"}
res, base = {}, None
for k, (a, b, over) in VAR.items():
    FLAGS["no60"], FLAGS["noD"] = a, b
    rows = feed.run(over)
    tr_ = trades(rows)
    if k == "F0":
        ref = list(csv.DictReader((E.OUT / "trades_L3_base.csv").open(encoding="utf-8")))
        ok = len(ref) == len(rows) and all(x["entry_dt"] == y[0] and abs(float(x["net_ntd"]) - y[7]) < 1e-6 for x, y in zip(ref, rows))
        print(f"F0 自我檢查（對體檢 trades_L3_base.csv 逐列）：{'PASS' if ok else 'FAIL'}")
        if not ok:
            sys.exit(1)
        base = tr_
    be = {t["entry"] for t in base}
    me = {t["entry"] for t in tr_}
    added = [t for t in tr_ if t["entry"] not in be]
    lost = [t for t in base if t["entry"] not in me]
    r = {"name": NAME[k], "all": summ(tr_), "mdd": mdd(tr_), "added": summ(added), "lost": summ(lost),
         "added_h1": summ([t for t in added if t["y"] <= 2021]), "added_h2": summ([t for t in added if t["y"] >= 2022]),
         "added_years": {y: round(sum(t["pts"] for t in added if t["y"] == y), 1) for y in range(2017, 2027)}}
    if k != "F0":
        b0 = res["F0"]
        g = [r["added"].get("exp_pts", -1) > 0 and (r["added"].get("t") or 0) >= 2.0,
             r["added_h1"].get("exp_pts", -1) > 0 and r["added_h2"].get("exp_pts", -1) > 0,
             r["all"]["u_sum"] > b0["all"]["u_sum"] and r["mdd"] >= 1.10 * b0["mdd"]]
        r["gates"], r["filter_costs_opportunity"] = g, all(g)
    res[k] = r
    a_ = r["all"]
    print(f"\n## {k} {NAME[k]}：{a_['n']} 筆｜勝率 {a_['win']:.1%} 盈虧比 {a_['payoff']}｜每筆 {a_['exp_pts']} 點｜u 合計 {a_['u_sum']} t={a_['t']}｜最大平倉回撤（大台 2 口）{r['mdd']:,}")
    if k != "F0":
        ad, lo = r["added"], r["lost"]
        print(f"  多出來 {ad['n']} 筆：勝率 {ad.get('win')} 盈虧比 {ad.get('payoff')} 每筆 {ad.get('exp_pts')} 點 u 合計 {ad.get('u_sum')} t={ad.get('t')}")
        print(f"    2017–21：{r['added_h1'].get('n')} 筆 每筆 {r['added_h1'].get('exp_pts')} 點｜2022–26：{r['added_h2'].get('n')} 筆 每筆 {r['added_h2'].get('exp_pts')} 點")
        print(f"    逐年（點）：" + "  ".join(f"{y}:{v:+.0f}" for y, v in r["added_years"].items()))
        print(f"  被擠掉 {lo['n']} 筆：每筆 {lo.get('exp_pts')} 點 u 合計 {lo.get('u_sum')}")
        print(f"  判定 1-3：{''.join('過' if x else '✗' for x in r['gates'])} → 濾網{'有在丟賺錢機會' if r['filter_costs_opportunity'] else '擋掉的不是賺錢機會'}")
L3.average = REAL_AVG
(HERE / "out").mkdir(exist_ok=True)
(HERE / "out/l3_filter_cost.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
