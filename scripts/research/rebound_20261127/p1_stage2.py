"""P1 RSI(2) 第二階段：照 P1_STAGE2_criteria_LOCKED_20261128_1349.md 執行（啟動核對 SHA）。

固定規則：日 K＝期交所交易日、13:45 收盤訊號；15:00 夜盤開盤市價（+5）進場；收盤 > SMA(X) → 下一根開盤（−5）出場；
          停損＝進場成交價 − m × ATR20（訊號那天，簡單平均真實區間），1 分 K 判斷，成交＝min(停損, 開盤) − 5；
          長假（之後休市超過 3 個日曆天＝> 96 小時，三天連假不算）：那一根不進場；持倉在休市前最後一分鐘收盤 − 5 平倉（長假可能落在一根日 K 中間）；跨結算日扣換倉成本。
掃描：E∈{5,10,15}、N∈{150,200,250}、X∈{3,5,7}、m∈{2,3,4}；2018–24 每筆報酬率 t；高原＝每組與 ±1 格鄰居 t 的中位數，取最高；
      平手取離原版（E10、N200、X5、m3）最近。
判定：樣本內 每筆 > 0、t ≥ 2.0、扣同年同持有根數平均多單後超額 t ≥ 1.65；樣本外 每筆 > 0、t ≥ 1.65、2025、2026 各 > 0、
      勝過 95% 隨機（同年、同持有根數、同 m 停損）、每邊滑價 10 點仍 > 0；樣本內 ≥ 30 筆，樣本外 < 15 筆只列觀察。
寫死檔沒寫、程式採用的細節：(1) 停損當天收盤若又出現進場訊號，下一根照常進場；(2) 持有根數＝出場那根 − 進場那根（停損當天算 1 根以上）；
  (3) 平均多單基準＝同年所有交易日開盤進、持有 h 根後開盤出（同成本、不設停損）的平均報酬率；(4) 單筆上限 U 用原始點數 × 10 元＋成本。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/p1_stage2.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_screen as PS  # noqa: E402

LOCK = "P1_STAGE2_criteria_LOCKED_20261128_1349.md"
GRID = {"E": [5, 10, 15], "N": [150, 200, 250], "X": [3, 5, 7], "m": [2, 3, 4]}
ORIG = (1, 1, 1, 1)
SLIP, N_RAND, SEED = 5.0, 1000, 20261128
IS0, IS1, OOS0 = "2018-01-01", "2024-12-31 23:59", "2025-01-01"
U_LIST = [7500, 15000, 22500]


def check_lock(base):
    info = json.loads((base / "p1s2_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if info["file"] != LOCK or sha != info["sha256"]:
        raise SystemExit(f"寫死檔 SHA 不符，拒跑：{sha}")
    return sha


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None


def prep(m, b):
    C, H, L = b["C"], b["H"], b["L"]
    pc = np.r_[np.nan, C[:-1]]
    tr = np.nanmax(np.c_[H - L, np.abs(H - pc), np.abs(L - pc)], axis=1)
    atr = pd.Series(tr).rolling(20).mean().values
    rsi = PS.rsi_wilder(C, 2)
    sma = {n: pd.Series(C).rolling(n).mean().values for n in set(GRID["N"]) | set(GRID["X"])}
    gap = np.r_[np.diff(m["ts"]).astype(np.int64), 10 ** 7]               # 到下一分鐘的分鐘數
    clo_last = np.flatnonzero(gap > 96 * 60)                             # 長假前最後一分鐘（休市超過 3 個日曆天＝> 96 小時；三天連假 75.8 小時不算）
    bar_long = np.zeros(len(C), bool)                                    # 這根結束後是長假
    bar_long[np.searchsorted(b["i1"], clo_last)] = True
    return {"atr": atr, "rsi": rsi, "sma": sma, "clo_last": clo_last, "bar_long": bar_long}


def hol_in(P, k0, k1):
    i = int(np.searchsorted(P["clo_last"], k0))
    return int(P["clo_last"][i]) if i < len(P["clo_last"]) and P["clo_last"][i] <= k1 else None


def trade_rec(m, b, k_in, k_out, X, why, j_in, j_out):
    E = m["O"][k_in] + SLIP
    ratio = PS.raw_ratio(m, k_in)
    Er, Xr = E / ratio, X / ratio
    fee = PS.fee(Er, Xr)
    ns = PS.n_settle_between(m, k_in, k_out)
    roll = ns * (PS.fee(Er, Er) + 2 * SLIP)
    pnl = (X - E) / ratio - fee - roll
    return {"entry_time": str(pd.Timestamp(m["ts"][k_in])), "exit_time": str(pd.Timestamp(m["ts"][k_out])),
            "year": int(str(m["tdate"][k_in])[:4]), "k_in": int(k_in), "k_out": int(k_out), "j_in": int(j_in), "hold": int(max(j_out - j_in, 1)),
            "entry_raw": float(Er), "exit_raw": float(Xr), "reason": why, "n_settle": int(ns), "fee": float(fee), "roll": float(roll),
            "pnl": float(pnl), "pct": float(pnl / Er * 100)}


def sim_exit(m, b, P, k_in, j_in, stop, X_n, ex_sig):
    """從 k_in 起持有；回傳 (k_out, 出場價(調整後), 原因, j_out)。"""
    n = len(b["C"])
    j = j_in
    while j < n:
        k0 = k_in if j == j_in else b["i0"][j]
        k1 = b["i1"][j]
        kc = hol_in(P, k0, k1)                                           # 這根裡面的長假前最後一分鐘
        k_end = kc if kc is not None else k1
        seg = m["L"][k0:k_end + 1] <= stop
        if seg.any():
            k = k0 + int(np.argmax(seg))
            px = stop - SLIP if k == k_in else min(stop, m["O"][k]) - SLIP
            return k, px, "stop", j
        if kc is not None:
            return kc, m["C"][kc] - SLIP, "holiday", j
        if ex_sig[j] and j + 1 < n:
            k = b["i0"][j + 1]
            return k, m["O"][k] - SLIP, "exit", j + 1
        j += 1
    return b["i1"][n - 1], m["C"][b["i1"][n - 1]] - SLIP, "end", n - 1


def run(m, b, P, E, N, X, mm, entries_only=None):
    C = b["C"]
    n = len(C)
    ent = (C > P["sma"][N]) & (P["rsi"] < E) & np.isfinite(P["atr"])
    ex_sig = C > P["sma"][X]
    start = int(np.searchsorted(b["date"], np.datetime64(IS0)))
    trades, t = [], max(start - 1, 260)
    while t < n - 1:
        if ent[t] and b["date"][t + 1] >= np.datetime64(IS0) and not P["bar_long"][t + 1]:
            j_in = t + 1
            k_in = b["i0"][j_in]
            Eprice = m["O"][k_in] + SLIP
            stop = Eprice - mm * P["atr"][t]
            k_out, X_px, why, j_out = sim_exit(m, b, P, k_in, j_in, stop, X, ex_sig)
            rec = trade_rec(m, b, k_in, k_out, X_px, why, j_in, j_out)
            rec["stop_raw_dist"] = float((Eprice - stop) / PS.raw_ratio(m, k_in))
            trades.append(rec)
            t = j_out          # 出場那根（停損、長假那根；或出場開盤那根）的收盤起才再看進場訊號
            continue
        t += 1
    return pd.DataFrame(trades)


def baseline(m, b):
    """同年、同持有根數、開盤進開盤出的平均報酬率（含成本）：dict[(year, h)] → %"""
    O = b["O"]
    yrs = pd.to_datetime(b["date"]).year.values
    out = {}
    for h in range(1, 41):
        r = np.full(len(O), np.nan)
        for j in range(len(O) - h):
            Er = (O[j] + SLIP) / PS.raw_ratio(m, b["i0"][j])
            Xr = (O[j + h] - SLIP) / PS.raw_ratio(m, b["i0"][j])
            r[j] = ((Xr - Er) - PS.fee(Er, Xr)) / Er * 100
        for y in np.unique(yrs):
            v = r[(yrs == y) & np.isfinite(r)]
            if len(v):
                out[(int(y), h)] = float(v.mean())
    return out


def random_oos(m, b, P, tr, mm, rng):
    yrs = pd.to_datetime(b["date"]).year.values
    n = len(b["C"])
    ex_never = np.zeros(n, bool)
    means = np.empty(N_RAND)
    for rep in range(N_RAND):
        pn = []
        for _, r in tr.iterrows():
            pool = np.flatnonzero((yrs == r.year) & (np.arange(n) + r.hold + 1 < n) & ~P["bar_long"] & np.isfinite(P["atr"]))
            j = int(rng.choice(pool))
            k_in = b["i0"][j]
            Ep = m["O"][k_in] + SLIP
            stop = Ep - mm * P["atr"][j - 1]
            # 持有同樣根數：到第 j+hold 根開盤出場，期間照停損與長假
            jj, out = j, None
            while jj < j + r.hold:
                k0 = k_in if jj == j else b["i0"][jj]
                kc = hol_in(P, k0, b["i1"][jj])
                k_end = kc if kc is not None else b["i1"][jj]
                seg = m["L"][k0:k_end + 1] <= stop
                if seg.any():
                    k = k0 + int(np.argmax(seg))
                    out = (k, (stop - SLIP) if k == k_in else min(stop, m["O"][k]) - SLIP, "stop", jj)
                    break
                if kc is not None:
                    out = (kc, m["C"][kc] - SLIP, "holiday", jj)
                    break
                jj += 1
            if out is None:
                k = b["i0"][j + r.hold]
                out = (k, m["O"][k] - SLIP, "exit", j + r.hold)
            pn.append(trade_rec(m, b, k_in, out[0], out[1], out[2], j, out[3])["pct"])
        means[rep] = np.mean(pn)
    return means


def stats(tr):
    if not len(tr):
        return {"n": 0}
    w = tr.pnl > 0
    aw, al = tr.pct[w].mean() if w.any() else 0.0, -tr.pct[~w].mean() if (~w).any() else 0.0
    k, n = int(w.sum()), len(tr)
    z = 1.96
    p = k / n
    lo = (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)
    return {"n": int(n), "mean_pct": float(tr.pct.mean()), "t": tstat(tr.pct), "mean_pts": float(tr.pnl.mean()),
            "win": float(p), "win_lo95": float(lo), "breakeven": float(al / (aw + al)) if aw + al > 0 else None,
            "worst_pts": float(tr.pnl.min()), "worst_pct": float(tr.pct.min()), "reasons": tr.reason.value_counts().to_dict()}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "p1s2_out"
    m = PS.load(src)
    b = PS.daily(m)
    P = prep(m, b)
    grid = {}
    for idx in itertools.product(range(3), repeat=4):
        E, N, X, mm = (GRID[k][i] for k, i in zip("ENXm", idx))
        tr = run(m, b, P, E, N, X, mm)
        isr = tr[(tr.entry_time >= IS0) & (tr.entry_time <= IS1)]
        oos = tr[tr.entry_time >= OOS0]
        grid[idx] = {"E": E, "N": N, "X": X, "m": mm, "IS": stats(isr), "OOS": stats(oos), "tr": tr}
    for idx, g in grid.items():
        nb = [grid[j]["IS"].get("t") for j in itertools.product(*[[i - 1, i, i + 1] for i in idx]) if j in grid]
        nb = [v for v in nb if v is not None]
        g["score"] = float(np.median(nb)) if nb else -9
    best = max(grid, key=lambda i: (round(grid[i]["score"], 9), -sum(abs(a - o) for a, o in zip(i, ORIG)), -abs(i[3] - 1)))
    g = grid[best]
    tr = g["tr"]
    tr.to_csv(out / "trades_selected.csv", index=False, encoding="utf-8-sig")
    grid[ORIG]["tr"].to_csv(out / "trades_orig_m3.csv", index=False, encoding="utf-8-sig")
    isr = tr[(tr.entry_time >= IS0) & (tr.entry_time <= IS1)].copy()
    oos = tr[tr.entry_time >= OOS0].copy()
    bl = baseline(m, b)
    isr["excess"] = isr.pct - [bl.get((y, h), np.nan) for y, h in zip(isr.year, isr.hold)]
    oos["excess"] = oos.pct - [bl.get((y, h), np.nan) for y, h in zip(oos.year, oos.hold)]
    rng = np.random.default_rng(SEED)
    rnd = random_oos(m, b, P, oos, g["m"], rng) if len(oos) else np.array([0.0])
    st10 = (oos.pnl - 2 * (10 - SLIP) * (1 + oos.n_settle)) / oos.entry_raw * 100
    S_is, S_oos = stats(isr), stats(oos)
    by_year = {int(y): {"n": int(len(s)), "mean_pct": float(s.pct.mean()), "mean_pts": float(s.pnl.mean())} for y, s in tr.groupby("year")}
    caps = {}
    for U in U_LIST:
        risk = (tr.stop_raw_dist + 2 * SLIP) * 10 + tr.fee * 10
        keep = tr[risk <= U]
        caps[U] = {"blocked_IS": int(((risk > U) & (tr.entry_time < OOS0)).sum()), "blocked_OOS": int(((risk > U) & (tr.entry_time >= OOS0)).sum()),
                   "kept": stats(keep), "kept_OOS": stats(keep[keep.entry_time >= OOS0])}
    chk = {
        "IS 每筆 > 0、t ≥ 2.0": bool(S_is["n"] and S_is["mean_pct"] > 0 and (S_is["t"] or 0) >= 2.0),
        "IS 超額 t ≥ 1.65": bool((tstat(isr.excess.dropna()) or 0) >= 1.65),
        "OOS 每筆 > 0、t ≥ 1.65": bool(S_oos["n"] and S_oos["mean_pct"] > 0 and (S_oos["t"] or 0) >= 1.65),
        "2025、2026 各 > 0": bool(all(by_year.get(y, {"mean_pct": -1})["mean_pct"] > 0 for y in (2025, 2026))),
        "勝過 95% 隨機": bool(S_oos["n"] and S_oos["mean_pct"] > np.percentile(rnd, 95)),
        "滑價 10 點仍 > 0": bool(len(oos) and st10.mean() > 0)}
    observe = S_is["n"] < 30 or S_oos["n"] < 15
    res = {"lock_sha256": sha, "selected": {k: g[k] for k in "ENXm"}, "score": g["score"], "IS": S_is, "OOS": S_oos,
           "IS_excess": {"mean": float(isr.excess.mean()), "t": tstat(isr.excess.dropna())},
           "OOS_excess": {"mean": float(oos.excess.mean()) if len(oos) else None, "t": tstat(oos.excess.dropna()) if len(oos) > 2 else None},
           "rand": {"p95": float(np.percentile(rnd, 95)), "median": float(np.median(rnd)), "pct_rank": float((rnd < S_oos.get('mean_pct', -9)).mean())},
           "stress10_pct": float(st10.mean()) if len(oos) else None, "by_year": by_year, "caps": {str(k): v for k, v in caps.items()},
           "crisis": {"2020-03": float(tr[tr.entry_time.str.startswith("2020-03")].pnl.sum()),
                      "2025-04": float(tr[tr.entry_time.str.startswith("2025-04")].pnl.sum()),
                      "2026-10~11": float(tr[tr.entry_time.str[:7].isin(["2026-10", "2026-11"])].pnl.sum())},
           "checks": chk, "pass": bool(all(chk.values()) and not observe), "observe": bool(observe),
           "orig_m3": {"IS": grid[ORIG]["IS"], "OOS": grid[ORIG]["OOS"], "score": grid[ORIG]["score"]},
           "grid": [{"E": v["E"], "N": v["N"], "X": v["X"], "m": v["m"], "score": v["score"],
                     "IS_n": v["IS"].get("n"), "IS_mean": v["IS"].get("mean_pct"), "IS_t": v["IS"].get("t"),
                     "OOS_n": v["OOS"].get("n"), "OOS_mean": v["OOS"].get("mean_pct"), "OOS_t": v["OOS"].get("t")} for v in grid.values()]}
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print("selected", res["selected"], "score", round(g["score"], 2))
    print("IS", S_is, res["IS_excess"])
    print("OOS", S_oos, res["OOS_excess"], res["rand"], "st10", res["stress10_pct"])
    print("years", by_year)
    print("checks", chk, "pass", res["pass"], "observe", observe)
    print("orig_m3", res["orig_m3"])
    print("caps", {k: (v["blocked_IS"], v["blocked_OOS"], v["kept_OOS"].get("n"), v["kept_OOS"].get("mean_pct")) for k, v in caps.items()})


if __name__ == "__main__":
    main()
