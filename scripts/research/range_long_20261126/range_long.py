"""盤整格局多單（低買高賣）研究，規格：docs/ops/range_long_20261126/RANGE_LONG_criteria_20261126.md（跑之前寫死）。
四個變體 R60、R60a、RD、RDa；量勝率、盈虧比、期望值、隨機漫步基準勝率 p0、位置優勢（對同停利停損的隨便進場）、逐年與格局。
Usage: python -X utf8 scripts/research/range_long_20261126/range_long.py
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from txfcore.quotes import fast  # noqa: E402

DATA = ROOT / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt"
COST, ER_MAX, W_MIN, ZONE, TGT, STP = 10.0, 0.30, 100.0, 0.2, 0.8, 0.2
VARS = {"R60": (60, 16, True, 3 * 1440), "R60a": (60, 16, False, 3 * 1440),
        "RD": ("D", 10, True, 14 * 1440), "RDa": ("D", 10, False, 14 * 1440)}
RNG = np.random.default_rng(20261126)
import os
FILL_MC = os.environ.get("FILL") == "mc"
EPOCH = np.datetime64("1970-01-01T00:00")


def yr(t):
    return int(str(EPOCH + np.timedelta64(int(t), "m"))[:4])


M = fast.load_minutes(DATA)
k0 = int(np.searchsorted(M.ts, (np.datetime64("2007-01-01T00:00") - EPOCH).astype(np.int64)))
TS, O, H, L, C = (a[k0:] for a in (M.ts, M.o, M.h, M.l, M.c))
START = int((np.datetime64("2008-01-01T00:00") - EPOCH).astype(np.int64))
Dd = M.daily()
dts, dh, dl, dc = Dd.ts, Dd.h, Dd.l, Dd.c
tr = np.maximum(dh[1:] - dl[1:], np.maximum(abs(dh[1:] - dc[:-1]), abs(dl[1:] - dc[:-1])))
ATR = np.full(len(dc), np.nan)
MA60 = np.full(len(dc), np.nan)
for i in range(20, len(dc)):
    ATR[i] = tr[i - 20:i].mean()
for i in range(59, len(dc)):
    MA60[i] = dc[i - 59:i + 1].mean()
V = ATR / dc
REG = np.full(len(dc), -1)
for i in range(770, len(dc)):
    r = float((V[i - 750:i] <= V[i]).mean())
    REG[i] = 0 if r <= 1 / 3 else 1 if r <= 2 / 3 else 2
TREND = np.full(len(dc), -1)                     # 0 多頭 1 空頭 2 盤整（前一日已收盤）
for i in range(80, len(dc)):
    s = MA60[i] - MA60[i - 20]
    TREND[i] = 0 if (dc[i] > MA60[i] and s > 0) else 1 if (dc[i] < MA60[i] and s < 0) else 2


def first_exit(i, e, tp, sl, tmax):
    """從 i+1 分鐘起找第一個碰到停損／停利／時間；回傳（出場價, 出場索引, 結果）。"""
    j1 = int(np.searchsorted(TS, TS[i] + tmax, "right"))
    j1 = min(max(j1, i + 2), len(TS))
    h, l = H[i + 1:j1], L[i + 1:j1]
    hs = np.nonzero(l <= sl)[0]
    ht = np.nonzero(h >= tp)[0]
    a = hs[0] if len(hs) else 10**9
    b = ht[0] if len(ht) else 10**9
    if a == 10**9 and b == 10**9:
        return float(C[j1 - 1]), j1 - 1, "time"
    if a <= b:
        k = i + 1 + a
        return float(min(sl, O[k])), k, "sl"
    k = i + 1 + b
    # 預設（事前寫死）：停利一律用 tp 成交（保守）。FILL=mc：開盤跳空越過 tp 時用開盤價成交（MC 限價單實際行為），只當敏感度
    return (float(max(tp, O[k])) if FILL_MC else float(tp)), k, "tp"


def run(tf, n, use_er, tmax):
    B = M.bars(tf) if tf != "D" else Dd
    bts, bh, bl, bc = B.ts, B.h, B.l, B.c
    trades, busy_until, last_box = [], -1, None
    for j in range(n, len(bts) - 1):
        if bts[j] < START:
            continue
        top, btm = bh[j - n + 1:j + 1].max(), bl[j - n + 1:j + 1].min()
        w = top - btm
        if w < W_MIN:
            continue
        if use_er:
            den = np.abs(np.diff(bc[j - n:j + 1])).sum()
            if den <= 0 or abs(bc[j] - bc[j - n]) / den > ER_MAX:
                continue
        if last_box == (top, btm):
            continue
        a = int(np.searchsorted(TS, bts[j], "right"))
        b = int(np.searchsorted(TS, bts[j + 1], "right"))
        a = max(a, busy_until + 1)
        if a >= b:
            continue
        c = C[a:b]
        hit = np.nonzero((c >= btm) & (c <= btm + ZONE * w))[0]
        if not len(hit):
            continue
        i = a + int(hit[0])
        e = float(C[i])
        tp, sl = btm + TGT * w, btm - STP * w
        x, k, why = first_exit(i, e, tp, sl, tmax)
        di = int(np.searchsorted(dts, TS[i], "right") - 1)
        trades.append({"i": i, "e": e, "x": x, "why": why, "W": tp - e, "L": e - sl, "A": float(ATR[di]),
                       "net": x - e - COST, "y": yr(TS[i]), "trend": int(TREND[di]), "reg": int(REG[di])})
        busy_until, last_box = k, (top, btm)
    return trades


def baseline(t, tmax, R=10):
    """同月份（±15 天）隨便挑 R 個時間，同樣的停利停損點數與時間出場。"""
    lo = int(np.searchsorted(TS, TS[t["i"]] - 15 * 1440))
    hi = min(int(np.searchsorted(TS, TS[t["i"]] + 15 * 1440)) - 1, len(TS) - 2)
    out = []
    for i in RNG.integers(lo, hi, R):
        e = float(C[i])
        x, _, _ = first_exit(int(i), e, e + t["W"], e - t["L"], tmax)
        out.append(x - e - COST)
    return float(np.mean(out))


def summ(ts_):
    if not ts_:
        return {"n": 0}
    net = np.array([t["net"] for t in ts_])
    u = np.array([t["net"] / t["A"] for t in ts_])
    win = net > 0
    p0 = float(np.mean([t["L"] / (t["W"] + t["L"]) for t in ts_]))
    aw = float(net[win].mean()) if win.any() else 0.0
    al = float(-net[~win].mean()) if (~win).any() else 0.0
    se = u.std(ddof=1) / np.sqrt(len(u)) if len(u) > 1 else float("nan")
    streak = mx = 0
    for v in net:
        streak = streak + 1 if v <= 0 else 0
        mx = max(mx, streak)
    return {"n": len(ts_), "win": round(float(win.mean()), 3), "p0": round(p0, 3), "avg_win": round(aw, 1),
            "avg_loss": round(al, 1), "payoff": round(aw / al, 2) if al else None, "exp_pts": round(float(net.mean()), 1),
            "u_mean": round(float(u.mean()), 4), "t": round(float(u.mean() / se), 2) if se == se and se > 0 else None,
            "worst_pts": round(float(net.min()), 1), "max_losing_streak": mx}


RES = {}
for name, (tf, n, use_er, tmax) in VARS.items():
    T = run(tf, n, use_er, tmax)
    for t in T:
        t["base"] = baseline(t, tmax)
    d = np.array([(t["net"] - t["base"]) / t["A"] for t in T])
    s = summ(T)
    s["loc_edge_u"] = round(float(d.mean()), 4)
    s["loc_t"] = round(float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))), 2)
    s["base_exp_pts"] = round(float(np.mean([t["base"] for t in T])), 1)
    # 穩健性（不改門檻，只多報）：配對差的中位數、去掉頭尾各 1% 後的 t
    q1, q99 = np.percentile(d, [1, 99]); dw = d[(d >= q1) & (d <= q99)]
    s["loc_edge_median_u"] = round(float(np.median(d)), 4)
    s["loc_t_trim1"] = round(float(dw.mean() / (dw.std(ddof=1) / np.sqrt(len(dw)))), 2)
    import csv as _csv
    with (HERE / f"out/trades_{name}{'_fillmc' if FILL_MC else ''}.csv").open("w", encoding="utf-8", newline="") as f:
        wr = _csv.writer(f); wr.writerow(["entry_ts_min", "entry", "exit", "why", "W", "L", "A", "net", "base", "year", "trend", "reg"])
        for t in T: wr.writerow([int(TS[t["i"]]), t["e"], round(t["x"], 1), t["why"], round(t["W"], 1), round(t["L"], 1), round(t["A"], 1), round(t["net"], 1), round(t["base"], 1), t["y"], t["trend"], t["reg"]])
    s["h1"] = summ([t for t in T if t["y"] <= 2016])
    s["h2"] = summ([t for t in T if t["y"] >= 2017])
    years = sorted({t["y"] for t in T})
    s["years"] = {y: round(sum(t["net"] for t in T if t["y"] == y), 1) for y in years}
    s["pos_year_share"] = round(sum(1 for v in s["years"].values() if v > 0) / len(years), 3)
    s["trend"] = {nm: summ([t for t in T if t["trend"] == g]) for g, nm in enumerate(["多頭", "空頭", "盤整"])}
    s["vol"] = {nm: summ([t for t in T if t["reg"] == g]) for g, nm in enumerate(["低", "中", "高"])}
    s["why"] = {w: sum(1 for t in T if t["why"] == w) for w in ("tp", "sl", "time")}
    g = [s["u_mean"] > 0 and (s["t"] or 0) >= 2.7, s["loc_t"] >= 2.0,
         s["h1"].get("u_mean", -1) > 0 and s["h2"].get("u_mean", -1) > 0, s["pos_year_share"] >= 0.70]
    s["gates"] = g
    s["pass"] = all(g)
    s["any_regime"] = all(v.get("exp_pts", -1) > 0 for v in s["trend"].values())
    RES[name] = s
    print(f"\n## {name}  箱 {tf}×{n}  盤整條件 {'ER≤0.30' if use_er else '不看'}")
    print(f"筆 {s['n']}｜勝率 {s['win']:.1%}（隨機漫步基準 {s['p0']:.1%}）｜平均賺 {s['avg_win']} 點、平均賠 {s['avg_loss']} 點、盈虧比 {s['payoff']}")
    print(f"每筆期望值 {s['exp_pts']} 點（扣成本）｜u 平均 {s['u_mean']} t={s['t']}｜同停利停損隨便進場 {s['base_exp_pts']} 點｜位置優勢 u {s['loc_edge_u']} t={s['loc_t']}（中位數 {s['loc_edge_median_u']}、去頭尾 1% t={s['loc_t_trim1']}）")
    print(f"出場：停利 {s['why']['tp']}、停損 {s['why']['sl']}、時間 {s['why']['time']}｜最大單筆 {s['worst_pts']} 點、最長連虧 {s['max_losing_streak']}")
    print(f"2008–16：{s['h1'].get('n')} 筆 期望 {s['h1'].get('exp_pts')} 點 t={s['h1'].get('t')}｜2017–26：{s['h2'].get('n')} 筆 期望 {s['h2'].get('exp_pts')} 點 t={s['h2'].get('t')}｜正年比例 {s['pos_year_share']:.0%}")
    for nm, v in s["trend"].items():
        print(f"  趨勢 {nm}：{v.get('n')} 筆 勝率 {v.get('win')} 期望 {v.get('exp_pts')} 點 t={v.get('t')}")
    for nm, v in s["vol"].items():
        print(f"  波動 {nm}：{v.get('n')} 筆 勝率 {v.get('win')} 期望 {v.get('exp_pts')} 點 t={v.get('t')}")
    print(f"門檻1-4：{''.join('過' if x else '✗' for x in g)} → {'通過' if s['pass'] else '不通過'}｜「任何格局都能用」：{'成立' if s['any_regime'] else '不成立'}")
(HERE / ("out/range_long_fillmc.json" if FILL_MC else "out/range_long.json")).write_text(json.dumps(RES, ensure_ascii=False, indent=1), encoding="utf-8")
