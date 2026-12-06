"""15K、45K 優化：照 ASYM_OPT_PROTOCOL_20261128.md（啟動核對 SHA）。
掃描 e（進場離低點）、k（移動停損 R 倍）、a（保本啟動 R 倍）、f（濾網）；樣本內 2018–2023 取高原，樣本外 2024–2026 考試。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/asym_opt.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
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
import asym as AS  # noqa: E402
import vregime as VR  # noqa: E402

LOCK = "ASYM_OPT_PROTOCOL_20261128.md"
TFS = [15, 45]
E_OFF = [1 / 6, 1 / 4, 1 / 3]
K_TR = [1.0, 1.5, 2.0]
A_BE = [1.0, 1.5]
FILT = ["none", "above200", "below200", "skip_open"]
SLIP, CAP, BIG, T_REQ, N_RAND, SEED = 5.0, 150.0, 300.0, 1.96, 1000, 20261128
IS_END, OOS0 = "2023-12-31 23:59", "2024-01-01"


def check_lock(base):
    info = json.loads((base / "asymopt_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if sha != info["sha256"]:
        raise SystemExit(f"協定 SHA 不符，拒跑：{sha}")
    return sha


def daily_above200(m):
    """每分鐘：前一個交易日（期交所，13:45 收盤）收盤是否 > 200 日均線。"""
    sess = m["sess"]
    sh = np.where(sess == 1, m["ts"] - np.timedelta64(6, "h"), m["ts"])
    day = sh.astype("datetime64[D]")
    ddays = np.unique(day[sess == 0])
    j = np.where(sess == 1, np.searchsorted(ddays, day, side="right"), np.searchsorted(ddays, day, side="left"))
    j = np.minimum(j, len(ddays) - 1)
    last = np.r_[np.flatnonzero(np.diff(j) != 0), len(j) - 1]
    C = m["C"][last]
    sma = pd.Series(C).rolling(200).mean().values
    above = C > sma
    tj = j[last]
    pos = np.searchsorted(tj, j) - 1                                   # 前一個交易日
    out = np.zeros(len(j), int) - 1
    okp = pos >= 0
    out[okp] = np.where(np.isfinite(sma[pos[okp]]), above[pos[okp]].astype(int), -1)
    return out


def exit_sim(m, k_in, E, S, R, c_pts, k_tr, a_be):
    i = int(np.searchsorted(m["flat_idx"], k_in))
    k_end = int(m["flat_idx"][i]) if i < len(m["flat_idx"]) else len(m["C"]) - 1
    H, L, O = m["H"][k_in:k_end + 1], m["L"][k_in:k_end + 1], m["O"][k_in:k_end + 1]
    hmax_prev = np.r_[E, np.maximum.accumulate(H)[:-1]]
    be = E + c_pts
    armed = hmax_prev >= E + a_be * R
    stop = np.where(armed, np.maximum(be, hmax_prev - k_tr * R), S)
    hit = L <= stop
    if hit.any():
        j = int(np.argmax(hit))
        px = min(stop[j], O[j]) - SLIP if j > 0 else stop[j] - SLIP
        return k_in + j, px, ("stop" if not armed[j] else "trail")
    return k_end, m["C"][k_end] - SLIP, "flat"


def candidates(m, T, e_off):
    """每個急殺事件的進場候選（不管是否重疊）。"""
    b, bpd = AS.bars(m, T)
    n = len(b["C"])
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z = np.full(n, np.nan)
    z[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    ev = VR.events(z, 2.0, 4)
    ev = ev[(ev >= 5) & (ev + 9 < n) & (b["tend"][ev] >= np.datetime64("2018-01-01"))]
    flat_set = set(m["flat_idx"].tolist())
    out = []
    for t in ev:
        k_ev = b["i1"][t]
        hi = max(b["C"][t - 4], b["H"][t - 3:t + 1].max())
        Ls = b["L"][t - 3:t + 1].min()
        D = hi - Ls
        if D <= 0:
            continue
        k_arm = b["i1"][min(t + 8, n - 1)]
        for k in range(k_ev + 1, k_arm + 1):
            if m["L"][k] < Ls:
                Ls = m["L"][k]
            if m["C"][k] >= Ls + e_off * D:
                if k in flat_set or k + 2 >= len(m["C"]):
                    break
                out.append((k_ev, k + 1, Ls - D / 16))
                break
    return out


def run_cfg(m, cands, f, k_tr, a_be, above):
    trades, busy = [], -1
    for k_ev, k_in, S in cands:
        if k_ev <= busy:
            continue
        hh = m["hhmm"][k_in]
        if f == "above200" and above[k_in] != 1:
            continue
        if f == "below200" and above[k_in] != 0:
            continue
        if f == "skip_open" and m["sess"][k_in] == 0 and 846 <= hh <= 1000:
            continue
        rat = m["ratio"][k_in]
        E = m["O"][k_in] + SLIP * rat
        R = E - S
        fee = AS.fee(E / rat, E / rat)
        if R <= 0 or R / rat + SLIP + fee > CAP:
            busy = k_in
            continue
        kx, X, why = exit_sim(m, k_in, E, S, R, (fee + 2 * SLIP) * rat, k_tr, a_be)
        trades.append((str(m["ts"][k_in]), int(k_in), float((X - E) / rat - fee), float(R / rat), why))
        busy = kx
    return pd.DataFrame(trades, columns=["entry_time", "k_in", "pnl", "R_raw", "reason"])


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None


def summ(d):
    if not len(d):
        return {"n": 0, "mean": None, "t": None}
    w = d[d.pnl > 0]
    return {"n": int(len(d)), "mean": float(d.pnl.mean()), "t": tstat(d.pnl), "win": float((d.pnl > 0).mean()),
            "avg_win": float(w.pnl.mean()) if len(w) else None, "avg_loss": float(d[d.pnl <= 0].pnl.mean()) if (d.pnl <= 0).any() else None,
            "worst": float(d.pnl.min()), "best": float(d.pnl.max()), "n_big": int((d.pnl < -BIG).sum()),
            "reasons": d.reason.value_counts().to_dict(), "mdd": float((d.pnl.cumsum().cummax() - d.pnl.cumsum()).max())}


def random_ctrl(m, tr, k_tr, a_be, rng):
    yrs = m["ts"].astype("datetime64[Y]").astype(int) + 1970
    bucket = (m["hhmm"] // 100) * 100 + (m["hhmm"] % 100 >= 30) * 30
    n = len(m["C"])
    nf = np.ones(n, bool)
    nf[m["flat_idx"]] = False
    pools, keys = {}, []
    for k in tr.k_in.values:
        key = (int(yrs[k]), int(bucket[k]), int(m["sess"][k]))
        keys.append(key)
        if key not in pools:
            pools[key] = np.flatnonzero((yrs == key[0]) & (bucket == key[1]) & (m["sess"] == key[2]) & nf & (np.arange(n) < n - 2))
    means = np.empty(N_RAND)
    Rr = tr.R_raw.values
    for rep in range(N_RAND):
        pn = np.empty(len(tr))
        for i, key in enumerate(keys):
            k_in = int(rng.choice(pools[key])) + 1
            rat = m["ratio"][k_in]
            E = m["O"][k_in] + SLIP * rat
            R = Rr[i] * rat
            fee = AS.fee(E / rat, E / rat)
            _, X, _ = exit_sim(m, k_in, E, E - R, R, (fee + 2 * SLIP) * rat, k_tr, a_be)
            pn[i] = (X - E) / rat - fee
        means[rep] = pn.mean()
    return means


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "asymopt_out"
    m = AS.load(src)
    above = daily_above200(m)
    rng = np.random.default_rng(SEED)
    res = {"lock_sha256": sha, "tfs": {}}
    for T in TFS:
        cands = {ie: candidates(m, T, e) for ie, e in enumerate(E_OFF)}
        grid = {}
        for fi, f in enumerate(FILT):
            for ie, ik, ia in itertools.product(range(3), range(3), range(2)):
                d = run_cfg(m, cands[ie], f, K_TR[ik], A_BE[ia], above)
                isd, oos = d[d.entry_time <= IS_END], d[d.entry_time >= OOS0]
                grid[(fi, ie, ik, ia)] = {"f": f, "e": E_OFF[ie], "k": K_TR[ik], "a": A_BE[ia], "IS": summ(isd), "OOS": summ(oos), "d": d}
        for key, g in grid.items():
            fi, ie, ik, ia = key
            nb = [grid[(fi, x, y, w)]["IS"]["t"] for x in range(max(0, ie - 1), min(3, ie + 2)) for y in range(max(0, ik - 1), min(3, ik + 2))
                  for w in range(max(0, ia - 1), min(2, ia + 2))]
            nb = [v for v in nb if v is not None]
            g["score"] = float(np.median(nb)) if nb else -99
        best = max(grid, key=lambda k_: grid[k_]["score"])
        g = grid[best]
        d = g["d"]
        oos = d[d.entry_time >= OOS0]
        rnd = random_ctrl(m, oos, g["k"], g["a"], rng) if len(oos) else np.array([0.0])
        st10 = float((oos.pnl - 2 * (10 - SLIP)).mean()) if len(oos) else None
        S_is, S_oos = g["IS"], g["OOS"]
        chk = {"1 樣本內每筆 > 0": bool(S_is["mean"] is not None and S_is["mean"] > 0),
               "2 樣本外每筆 > 0、t ≥ 1.96": bool(S_oos["mean"] is not None and S_oos["mean"] > 0 and (S_oos["t"] or 0) >= T_REQ),
               "3 樣本外沒有虧損 > 300 點": bool(S_oos["n"] and S_oos["n_big"] == 0),
               "4 樣本外勝過 95% 隨機": bool(S_oos["mean"] is not None and S_oos["mean"] > np.percentile(rnd, 95)),
               "5 滑價 10 點每筆仍 > 0": bool(st10 is not None and st10 > 0)}
        observe = S_oos["n"] < 30
        d.to_csv(out / f"trades_selected_{T}.csv", index=False, encoding="utf-8-sig")
        res["tfs"][str(T)] = {"selected": {"f": g["f"], "e": g["e"], "k": g["k"], "a": g["a"]}, "score": g["score"], "IS": S_is, "OOS": S_oos,
                              "rand": {"median": float(np.median(rnd)), "p95": float(np.percentile(rnd, 95)), "pct_rank": float((rnd < (S_oos["mean"] or -9e9)).mean())},
                              "stress10": st10, "checks": chk, "observe": bool(observe), "pass": bool(all(chk.values()) and not observe),
                              "grid": [{"f": v["f"], "e": v["e"], "k": v["k"], "a": v["a"], "score": v["score"], "IS_n": v["IS"]["n"], "IS_mean": v["IS"]["mean"],
                                        "IS_t": v["IS"]["t"], "OOS_n": v["OOS"]["n"], "OOS_mean": v["OOS"]["mean"], "OOS_t": v["OOS"]["t"]} for v in grid.values()]}
        gi = pd.DataFrame(res["tfs"][str(T)]["grid"])
        print(T, "selected", res["tfs"][str(T)]["selected"], "score", round(g["score"], 2))
        print("  IS", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in S_is.items()})
        print("  OOS", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in S_oos.items()}, "rand", res["tfs"][str(T)]["rand"], "st10", st10)
        print("  checks", chk, "pass", res["tfs"][str(T)]["pass"])
        print("  IS 每筆 > 0 的組數", int((gi.IS_mean > 0).sum()), "/", len(gi), "；IS t ≥ 2 的組數", int((gi.IS_t >= 2).sum()))
        print("  by filter IS mean", gi.groupby("f").IS_mean.median().round(1).to_dict())
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
