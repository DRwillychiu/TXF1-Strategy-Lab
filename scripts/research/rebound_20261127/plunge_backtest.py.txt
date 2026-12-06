"""下殺反彈研究第 4 步：S1 盤中下殺回補、S2 多日超跌回補。

通過標準：PLUNGE_STEP4_criteria_LOCKED_20261127_2053.md（啟動時核對 SHA-256，被改過就拒跑）
樣本內：跑完整格點 → 高原分數挑參數 → 檢定；樣本外：讀樣本內挑出的參數（--select），不再挑。
讀資料只到 --end，--end 之後一根都不讀。

S2 的價格用「結算日換月缺口」向後調整（缺口＝結算日夜盤第一根開盤 − 結算日 13:30 收盤），
持有期間跨過結算日要換月，多算一次來回成本（看結果前決定，報告中揭露）。

執行（樣本內）：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_backtest.py --minute .cache/quotes_merged/TXF1_1min_merged_20261125.txt ^
      --criteria docs/research/rebound_20261127/PLUNGE_STEP4_criteria_LOCKED_20261127_2053.md ^
      --lock docs/research/rebound_20261127/plunge_out/criteria_lock.json ^
      --start 2018-01-01 --end 2023-12-31 --tag IS --out docs/research/rebound_20261127/plunge_out
樣本外：加 --select docs/research/rebound_20261127/plunge_out/plunge_IS.json，--start 2024-01-01 --end 2026-11-25 --tag OOS
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from step4_backtest import settlement_days, cost_pts  # noqa: E402

SEED = 20261127
S1_GRID = {"w": [15, 30], "k": [3.0, 4.0, 5.0], "h": [5, 10, 15]}
S2_GRID = {"N": [3, 5], "k": [1.5, 2.0, 2.5], "H": [3, 5]}
DECLUSTER = 30
ACCOUNT, BUDGET = 150_000.0, 0.15


def check_lock(criteria: Path, lock: Path):
    info = json.loads(lock.read_text(encoding="utf-8"))
    got = hashlib.sha256(criteria.read_bytes()).hexdigest()
    if got != info["sha256"] or criteria.name != info["file"]:
        raise SystemExit("拒跑：通過標準檔和寫死時不同")
    return info


def load(path: Path, start: dt.date, end: dt.date):
    lo = start - dt.timedelta(days=150)
    rows, dates, night_open = {}, [], {}
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            y, m, d_ = (int(x) for x in p[0].split("/"))
            d = dt.date(y, m, d_)
            if d < lo:
                continue
            if d > end:
                break
            t = p[1]
            hh, mm = int(t[0:2]), int(t[3:5])
            hhmm = hh * 100 + mm
            if 846 <= hhmm <= 1345:
                if d not in rows:
                    rows[d] = (np.full(301, np.nan), np.zeros(301))
                    dates.append(d)
                mi = hh * 60 + mm - 525
                rows[d][0][mi] = float(p[5])
                rows[d][1][mi] = float(p[8])
            elif hhmm == 1501 and d not in night_open:
                night_open[d] = float(p[2])
    P = np.vstack([rows[d][0] for d in dates])
    V = np.vstack([rows[d][1] for d in dates])
    last_real = np.zeros(len(dates), int)
    for i in range(len(dates)):
        last = np.nan
        for mi in range(1, 301):
            if np.isnan(P[i, mi]):
                P[i, mi] = last
            else:
                last = P[i, mi]
                last_real[i] = mi
    return dates, P, V, night_open, last_real


def net_pts(entry, exit_, product="TXF", rolls=0):
    return (exit_ - entry) - cost_pts(product, entry, exit_) * (1 + rolls)


# ------------------------------------------------------------------ S1
def s1_signals(dates, P, V, start):
    """回傳 {(w,k): [(i, mi, z, vol_ratio)]}；只在 start 以後的日子。"""
    n = len(dates)
    lp = np.log(P)
    r1 = np.full_like(P, np.nan)
    r1[:, 2:] = lp[:, 2:] - lp[:, 1:-1]
    a = np.abs(r1)
    out = {(w, k): [] for w in S1_GRID["w"] for k in S1_GRID["k"]}
    for i in range(60, n):
        if dates[i] < start:
            continue
        sig = np.nanstd(r1[i - 20:i, 2:])
        seas = np.nanmean(a[i - 60:i, :], axis=0) / np.nanmean(a[i - 60:i, 2:])
        f2 = np.nan_to_num(seas ** 2)
        cs = np.cumsum(f2)
        vol_ref = V[i - 20:i, :].mean(axis=0)
        cv = np.cumsum(V[i])
        cref = np.cumsum(vol_ref)
        for w in S1_GRID["w"]:
            mis = np.arange(w + 1, 299)          # 審查修正：從 w+1 開始；最晚 13:43 訊號、13:44 進場，不做零持有
            varw = cs[mis] - cs[mis - w]
            z = (lp[i, mis] - lp[i, mis - w]) / (sig * np.sqrt(np.maximum(varw, 1e-12)))
            vr = (cv[mis] - cv[mis - w]) / np.maximum(cref[mis] - cref[mis - w], 1e-9)
            for k in S1_GRID["k"]:
                last = -999
                for j in np.flatnonzero(z <= -k):
                    mi = int(mis[j])
                    if mi - last >= DECLUSTER:
                        out[(w, k)].append((i, mi, float(z[j]), float(vr[j])))
                        last = mi
    return out


def s1_trades(sig, P, dates, h, product="TXF"):
    tr = []
    for (i, mi, z, vr) in sig:
        e = mi + 1
        x = min(e + h, 300)
        if e > 300:
            continue
        tr.append({"date": dates[i].isoformat(), "year": dates[i].year, "i": i, "entry_mi": e, "exit_mi": x,
                   "entry": float(P[i, e]), "exit": float(P[i, x]), "z": z, "vol_ratio": vr,
                   "net": float(net_pts(P[i, e], P[i, x], product))})
    return tr


def s1_placebo(tr, P, dates, reps=2000):
    rng = np.random.default_rng(SEED)
    years = np.array([d.year for d in dates])
    pools = {y: np.flatnonzero(years == y) for y in set(t["year"] for t in tr)}
    means = np.empty(reps)
    for r in range(reps):
        s = 0.0
        for t in tr:
            j = rng.choice(pools[t["year"]])
            s += net_pts(P[j, t["entry_mi"]], P[j, t["exit_mi"]])
        means[r] = s / len(tr)
    return means


# ------------------------------------------------------------------ S2
def s2_series(dates, P, night_open, last_real):
    """回傳：結算日旗標、缺口、加法調整價（算點數損益）、原始 13:44 價（算成本）、
    以及只用過去資訊的乘法調整價（算訊號、σ、均線；審查修正，避免用到未來的換月缺口）。"""
    n = len(dates)
    settle = settlement_days(dates)
    is_set = np.array([d in settle for d in dates])
    gap = np.zeros(n)
    ratio = np.ones(n)
    for i, d in enumerate(dates):
        if is_set[i] and d in night_open:
            old = P[i, last_real[i]]
            gap[i] = night_open[d] - old
            ratio[i] = night_open[d] / old
    adj = np.cumsum(gap[::-1])[::-1]          # 加法：第 i 天（含）之後所有缺口
    c_add, p44_add = P[:, 300] + adj, P[:, 299] + adj
    # 乘法、只用過去：結算日「之後」的價格除以累積比例 → 和換月前接續
    cum = np.ones(n)
    run = 1.0
    for i in range(n):
        cum[i] = run                          # 第 i 天日盤（結算日當天仍是舊合約）
        if is_set[i]:
            run *= ratio[i]
    q_c, q_43 = P[:, 300] / cum, P[:, 298] / cum
    return is_set, gap, c_add, p44_add, P[:, 299].copy(), q_c, q_43


def s2_signals(dates, P, night_open, last_real, start, N, k):
    is_set, gap, c_add, p44_add, p44_raw, q_c, q_43 = s2_series(dates, P, night_open, last_real)
    n = len(dates)
    r = np.full(n, np.nan)
    r[1:] = q_c[1:] / q_c[:-1] - 1
    sig = []
    for t in range(61, n):
        if dates[t] < start or is_set[t]:
            continue
        sd = np.nanstd(r[t - 60:t], ddof=1)
        z = (q_43[t] / q_c[t - N] - 1) / (sd * math.sqrt(N))
        if z <= -k:
            ma60 = (np.sum(q_c[t - 59:t]) + q_43[t]) / 60          # 用 13:43 價取代 t 日收盤（審查修正）
            sig.append((t, float(z), bool(q_43[t] >= ma60)))
    return sig, is_set, (p44_add, p44_raw)


def s2_trades(sig, dates, is_set, prices, H, product="TXF"):
    p44_add, p44_raw = prices
    n = len(dates)
    tr, busy_until = [], -1
    for (t, z, above) in sig:
        if t <= busy_until:
            continue
        x = t + H
        while x < n and is_set[x]:
            x += 1
        if x >= n:
            continue
        rolls = int(is_set[t + 1:x + 1].sum())
        gross = float(p44_add[x] - p44_add[t])               # 點數損益（跨換月扣掉缺口）
        cost = cost_pts(product, p44_raw[t], p44_raw[x]) * (1 + rolls)   # 成本用原始價格（審查修正）
        tr.append({"date": dates[t].isoformat(), "year": dates[t].year, "t": t, "x": x, "exit_date": dates[x].isoformat(),
                   "entry_raw": float(p44_raw[t]), "exit_raw": float(p44_raw[x]), "gross": gross, "z": z,
                   "above_ma60": above, "rolls": rolls, "net": gross - cost})
        busy_until = x
    return tr


def s2_placebo(tr, dates, is_set, prices, reps=2000):
    p44_add, p44_raw = prices
    rng = np.random.default_rng(SEED)
    n = len(dates)
    years = np.array([d.year for d in dates])
    means = np.empty(reps)
    for r in range(reps):
        s = 0.0
        for t in tr:
            H = t["x"] - t["t"]
            pool = np.flatnonzero((years == t["year"]) & (~is_set) & (np.arange(n) + H < n))
            u = rng.choice(pool)
            x = u + H
            rolls = int(is_set[u + 1:x + 1].sum())
            s += (p44_add[x] - p44_add[u]) - cost_pts("TXF", p44_raw[u], p44_raw[x]) * (1 + rolls)
        means[r] = s / len(tr)
    return means


# ------------------------------------------------------------------ 統計
def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 1 and x.std() > 0 else float("nan")


def summary(tr):
    if not tr:
        return {"n": 0}
    net = np.array([t["net"] for t in tr])
    wins, losses = net[net > 0], net[net <= 0]
    streak = cur = 0
    for v in net:
        cur = cur + 1 if v <= 0 else 0
        streak = max(streak, cur)
    k = max(1, int(0.05 * len(net)))
    es95 = float(np.sort(net)[:k].mean())
    by_year = {}
    for t in tr:
        by_year.setdefault(t["year"], []).append(t["net"])
    return {"n": len(net), "mean": float(net.mean()), "median": float(np.median(net)), "t": tstat(net),
            "win": float((net > 0).mean()), "payoff": float(wins.mean() / -losses.mean()) if len(wins) and len(losses) and losses.mean() < 0 else None,
            "worst": float(net.min()), "max_losing_streak": streak, "es95_pts": es95,
            "max_tmf_for_budget": int((ACCOUNT * BUDGET) // max(1.0, -es95 * 10)) if es95 < 0 else None,
            "by_year": {y: {"n": len(v), "mean": float(np.mean(v))} for y, v in sorted(by_year.items())}}


def plateau_pick(cells: dict, dims: dict):
    keys = list(dims)
    idx = {kk: {v: j for j, v in enumerate(dims[kk])} for kk in keys}
    score = {}
    for c, st_ in cells.items():
        ts = [st_["t"]] if st_["n"] > 1 else []
        for d, kk in enumerate(keys):
            for step in (-1, 1):
                j = idx[kk][c[d]] + step
                if 0 <= j < len(dims[kk]):
                    nb = list(c)
                    nb[d] = dims[kk][j]
                    nb = tuple(nb)
                    if nb in cells and cells[nb]["n"] > 1 and np.isfinite(cells[nb]["t"]):
                        ts.append(cells[nb]["t"])
        score[c] = float(np.mean(ts)) if ts else float("-inf")
    best = max(cells, key=lambda c: (score[c], cells[c]["n"]))
    return best, score


def verdict(st_, placebo_share, is_is):
    yrs = st_.get("by_year", {})
    pos = sum(1 for v in yrs.values() if v["mean"] > 0)
    if is_is:
        conds = {"n_ge_30": st_["n"] >= 30, "mean_pos": st_.get("mean", -1) > 0, "t_ge_3": st_.get("t", 0) >= 3.0,
                 "placebo_95": placebo_share >= 0.95, "years_pos_ge_4": pos >= 4}
    else:
        if st_["n"] < 15:
            return {"result": "僅列觀察", "n": st_["n"]}
        conds = {"mean_pos": st_["mean"] > 0, "t_ge_1.65": st_["t"] >= 1.65, "placebo_90": placebo_share >= 0.90,
                 "years_pos_ge_2": pos >= 2}
    conds["years_pos"] = pos
    conds["result"] = "通過" if all(v for k_, v in conds.items() if k_ not in ("years_pos",)) else "不通過"
    return conds


def main():
    ap = argparse.ArgumentParser()
    for a_ in ("--minute", "--criteria", "--lock", "--start", "--end", "--tag", "--out"):
        ap.add_argument(a_, required=True)
    ap.add_argument("--select", default=None)
    a = ap.parse_args()
    lock = check_lock(Path(a.criteria), Path(a.lock))
    start, end = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dates, P, V, night_open, last_real = load(Path(a.minute), start, end)
    is_is = a.select is None
    res = {"tag": a.tag, "lock": lock, "read_last_date": dates[-1].isoformat(), "n_days_loaded": len(dates)}
    # ---- S1 格點
    sigs = s1_signals(dates, P, V, start)
    cells1, trades1 = {}, {}
    for (w, k), sg in sigs.items():
        for h in S1_GRID["h"]:
            tr = s1_trades(sg, P, dates, h)
            trades1[(w, k, h)] = tr
            st_ = summary(tr)
            cells1[(w, k, h)] = {"n": st_["n"], "mean": st_.get("mean"), "t": st_.get("t", float("nan"))}
    # ---- S2 格點
    cells2, trades2, s2ctx = {}, {}, None
    for N in S2_GRID["N"]:
        for k in S2_GRID["k"]:
            sg, is_set, prices = s2_signals(dates, P, night_open, last_real, start, N, k)
            s2ctx = (is_set, prices)
            for H in S2_GRID["H"]:
                tr = s2_trades(sg, dates, is_set, prices, H)
                trades2[(N, k, H)] = tr
                st_ = summary(tr)
                cells2[(N, k, H)] = {"n": st_["n"], "mean": st_.get("mean"), "t": st_.get("t", float("nan"))}
    res["S1_grid"] = {str(c): v for c, v in cells1.items()}
    res["S2_grid"] = {str(c): v for c, v in cells2.items()}
    if is_is:
        b1, sc1 = plateau_pick(cells1, S1_GRID)
        b2, sc2 = plateau_pick(cells2, S2_GRID)
        res["S1_plateau_score"] = {str(c): v for c, v in sc1.items()}
        res["S2_plateau_score"] = {str(c): v for c, v in sc2.items()}
    else:
        sel = json.loads(Path(a.select).read_text(encoding="utf-8"))
        b1 = tuple(sel["S1_selected"]["params"])
        b2 = tuple(sel["S2_selected"]["params"])
    # ---- 挑出的參數：完整統計＋安慰劑
    for name, best, trades, plac in (("S1", b1, trades1, lambda tr: s1_placebo(tr, P, dates)),
                                     ("S2", b2, trades2, lambda tr: s2_placebo(tr, dates, s2ctx[0], s2ctx[1]))):
        tr = trades[tuple(best)]
        st_ = summary(tr)
        share = float((plac(tr) < st_["mean"]).mean()) if st_["n"] > 0 else 0.0
        extra = {}
        if name == "S1" and tr:
            for lab, cond in (("open_0846_0915", lambda t: t["entry_mi"] <= 31), ("mid", lambda t: 31 < t["entry_mi"] <= 196),
                              ("late", lambda t: t["entry_mi"] > 196),
                              ("vol_ratio_ge2", lambda t: t["vol_ratio"] >= 2), ("vol_ratio_lt2", lambda t: t["vol_ratio"] < 2)):
                sub = [t["net"] for t in tr if cond(t)]
                extra[lab] = {"n": len(sub), "mean": float(np.mean(sub)) if sub else None, "t": tstat(sub) if len(sub) > 2 else None}
        if name == "S2" and tr:
            for lab, cond in (("above_ma60", lambda t: t["above_ma60"]), ("below_ma60", lambda t: not t["above_ma60"])):
                sub = [t["net"] for t in tr if cond(t)]
                extra[lab] = {"n": len(sub), "mean": float(np.mean(sub)) if sub else None, "t": tstat(sub) if len(sub) > 2 else None}
            extra["trades_with_roll"] = sum(1 for t in tr if t["rolls"] > 0)
        prods = {}
        for p in ("MXF", "TMF"):
            if name == "S1":
                v = [net_pts(t["entry"], t["exit"], p) for t in tr]
            else:
                v = [t["gross"] - cost_pts(p, t["entry_raw"], t["exit_raw"]) * (1 + t["rolls"]) for t in tr]
            prods[p] = {"mean": float(np.mean(v)) if v else None, "t": tstat(v) if len(v) > 2 else None}
        res[f"{name}_selected"] = {"params": list(best), "stats": st_, "placebo_share_below": share,
                                   "verdict": verdict(st_, share, is_is), "splits": extra, "other_products": prods}
        with (out / f"plunge_{a.tag}_{name}_trades.csv").open("w", newline="", encoding="utf-8-sig") as f:
            if tr:
                w_ = csv.DictWriter(f, fieldnames=list(tr[0].keys()))
                w_.writeheader()
                w_.writerows(tr)
    (out / f"plunge_{a.tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for name in ("S1", "S2"):
        s = res[f"{name}_selected"]
        print(name, s["params"], {k: s["stats"].get(k) for k in ("n", "mean", "t", "win", "payoff")},
              "placebo", round(s["placebo_share_below"], 3), s["verdict"])


if __name__ == "__main__":
    main()
