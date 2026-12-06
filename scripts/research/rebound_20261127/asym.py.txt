"""搶反彈「小賠、小賺、大賺，不准大賠」版：照 ASYM_PROTOCOL_20261128.md（啟動核對 SHA）。
週期 15、20、30、45、60 分 K；急殺後 L*+D/4 觸發進場；初始停損 L*−D/16；風險 > 150 點不做；
+1R 後保本、之後最高價 −1R 移動停損；夜盤收盤（之後停盤 > 2 小時）強制平倉。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/asym.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vregime as VR  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402
from step4_backtest import cost_pts  # noqa: E402

LOCK = "ASYM_PROTOCOL_20261128.md"
TFS = [15, 20, 30, 45, 60]
SLIP, CAP, BIG, T_REQ, N_RAND, SEED = 5.0, 150.0, 300.0, 2.33, 1000, 20261128


def check_lock(base):
    info = json.loads((base / "asym_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if sha != info["sha256"]:
        raise SystemExit(f"協定 SHA 不符，拒跑：{sha}")
    return sha


def fee(a, b):
    return cost_pts("TMF", a, b) - 2 * SLIP


def load(src):
    ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    Craw = C.copy()
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    t64 = np.array(ts, dtype="datetime64[m]")
    gap = np.r_[np.diff(t64).astype(np.int64), 10 ** 7]                  # 到下一分鐘
    flat = gap > 120                                                     # 這一分鐘之後停盤 > 2 小時 → 強制平倉
    flat_idx = np.flatnonzero(flat)
    hhmm = (t64 - t64.astype("datetime64[D]")).astype(int)
    hhmm = (hhmm // 60) * 100 + hhmm % 60
    return {"ts": t64, "O": O, "H": H, "L": L, "C": C, "Craw": Craw, "sess": np.asarray(sess), "sidx": np.asarray(sidx),
            "flat_idx": flat_idx, "hhmm": hhmm, "ratio": C / Craw}


def bars(m, T):
    sh = np.where(m["sess"] == 1, m["ts"] - np.timedelta64(6, "h"), m["ts"])
    day = sh.astype("datetime64[D]").astype(np.int64)
    nday = -(-300 // T)
    slot = np.where(m["sess"] == 0, (m["sidx"] - 1) // T, nday + (m["sidx"] - 1) // T)
    key = day * 10000 + slot
    st = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    en = np.r_[st[1:] - 1, len(key) - 1]
    return {"i0": st, "i1": en, "H": np.maximum.reduceat(m["H"], st), "L": np.minimum.reduceat(m["L"], st), "C": m["C"][en],
            "tend": m["ts"][en]}, nday + -(-840 // T)


def exit_sim(m, k_in, E, S, R, c_pts):
    """進場分鐘 k_in（成交價 E，調整後）；回傳 (出場分鐘, 出場價, 原因, 最大有利 R)。"""
    i = int(np.searchsorted(m["flat_idx"], k_in))
    k_end = int(m["flat_idx"][i]) if i < len(m["flat_idx"]) else len(m["C"]) - 1
    H, L, O = m["H"][k_in:k_end + 1], m["L"][k_in:k_end + 1], m["O"][k_in:k_end + 1]
    hmax_prev = np.r_[E, np.maximum.accumulate(H)[:-1]]                  # 到上一分鐘為止的最高（進場那分鐘用進場價）
    be = E + c_pts
    armed = hmax_prev >= E + R
    stop = np.where(armed, np.maximum(be, hmax_prev - R), S)
    hit = L <= stop
    if hit.any():
        j = int(np.argmax(hit))
        px = min(stop[j], O[j]) - SLIP if j > 0 else stop[j] - SLIP
        why = "stop" if not armed[j] else ("trail" if stop[j] > be + 1e-9 else "breakeven")
        return k_in + j, px, why, float((np.max(H[:j + 1]) - E) / R)
    return k_end, m["C"][k_end] - SLIP, "flat", float((np.max(H) - E) / R)


def run_tf(m, T):
    b, bpd = bars(m, T)
    n = len(b["C"])
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z = np.full(n, np.nan)
    z[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    ev = VR.events(z, 2.0, 4)
    ev = ev[(ev >= 5) & (ev + 9 < n) & (b["tend"][ev] >= np.datetime64("2018-01-01"))]
    trades, busy, skipped = [], -1, 0
    for t in ev:
        k_ev = b["i1"][t]
        if k_ev <= busy:
            continue
        hi = max(b["C"][t - 4], b["H"][t - 3:t + 1].max())
        Ls = b["L"][t - 3:t + 1].min()
        D = hi - Ls
        if D <= 0:
            continue
        k_arm = b["i1"][min(t + 8, n - 1)]
        k_tr = None
        for k in range(k_ev + 1, k_arm + 1):
            if m["L"][k] < Ls:
                Ls = m["L"][k]
            if m["C"][k] >= Ls + D / 4:
                k_tr = k
                break
        if k_tr is None or k_tr + 2 >= len(m["C"]):
            continue
        k_in = k_tr + 1
        if np.searchsorted(m["flat_idx"], k_tr) < len(m["flat_idx"]) and m["flat_idx"][np.searchsorted(m["flat_idx"], k_tr)] == k_tr:
            continue                                                     # 觸發在強制平倉那一分鐘
        rat = m["ratio"][k_in]
        E = m["O"][k_in] + SLIP * rat
        S = Ls - D / 16
        R = E - S
        f = fee(E / rat, E / rat)
        risk_raw = R / rat + SLIP + f
        if R <= 0 or risk_raw > CAP:
            skipped += 1
            busy = k_in
            continue
        kx, X, why, mfe = exit_sim(m, k_in, E, S, R, (f + 2 * SLIP) * rat)
        pnl = (X - E) / rat - f
        trades.append({"tf": T, "entry_time": str(pd.Timestamp(m["ts"][k_in])), "exit_time": str(pd.Timestamp(m["ts"][kx])),
                       "year": int(str(m["ts"][k_in])[:4]), "k_in": int(k_in), "k_out": int(kx), "D_raw": float(D / rat),
                       "R_raw": float(R / rat), "risk_raw": float(risk_raw), "reason": why, "pnl": float(pnl),
                       "R_mult": float(pnl / (R / rat)), "mfe_R": mfe, "fee": float(f)})
        busy = kx
    return pd.DataFrame(trades), skipped, len(ev)


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None


def random_ctrl(m, tr, rng):
    yrs = m["ts"].astype("datetime64[Y]").astype(int) + 1970
    bucket = (m["hhmm"] // 100) * 100 + (m["hhmm"] % 100 >= 30) * 30
    n = len(m["C"])
    notflat = np.ones(n, bool)
    notflat[m["flat_idx"]] = False
    pools, means = {}, np.empty(N_RAND)
    keys = []
    for _, r in tr.iterrows():
        k = int(r.k_in)
        key = (int(yrs[k]), int(bucket[k]), int(m["sess"][k]))
        keys.append(key)
        if key not in pools:
            pools[key] = np.flatnonzero((yrs == key[0]) & (bucket == key[1]) & (m["sess"] == key[2]) & notflat & (np.arange(n) < n - 2))
    R_raw = tr.R_raw.values
    for rep in range(N_RAND):
        pn = np.empty(len(tr))
        for i, key in enumerate(keys):
            k_in = int(rng.choice(pools[key])) + 1
            rat = m["ratio"][k_in]
            E = m["O"][k_in] + SLIP * rat
            R = R_raw[i] * rat
            f = fee(E / rat, E / rat)
            kx, X, _, _ = exit_sim(m, k_in, E, E - R, R, (f + 2 * SLIP) * rat)
            pn[i] = (X - E) / rat - f
        means[rep] = pn.mean()
    return means


def summ(d):
    if not len(d):
        return {"n": 0}
    w, l = d[d.pnl > 0], d[d.pnl <= 0]
    top = w.R_mult.sort_values(ascending=False).head(max(1, int(math.ceil(len(w) * 0.1)))) if len(w) else pd.Series(dtype=float)
    return {"n": int(len(d)), "mean": float(d.pnl.mean()), "t": tstat(d.pnl), "win": float((d.pnl > 0).mean()),
            "avg_win": float(w.pnl.mean()) if len(w) else None, "avg_loss": float(l.pnl.mean()) if len(l) else None,
            "worst": float(d.pnl.min()), "best": float(d.pnl.max()), "loss_p95": float(np.percentile(-l.pnl, 95)) if len(l) else None,
            "n_big_loss": int((d.pnl < -BIG).sum()), "top10_R": float(top.mean()) if len(top) else None,
            "reasons": d.reason.value_counts().to_dict(), "mdd": float((d.pnl.cumsum().cummax() - d.pnl.cumsum()).max()),
            "per_year": float(len(d) / 8.9)}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "asym_out"
    m = load(src)
    rng = np.random.default_rng(SEED)
    res = {"lock_sha256": sha, "tfs": {}}
    for T in TFS:
        tr, skipped, nev = run_tf(m, T)
        tr.to_csv(out / f"trades_{T}.csv", index=False, encoding="utf-8-sig")
        s_all, s_rec, s_is = summ(tr), summ(tr[tr.year >= 2025]), summ(tr[tr.year <= 2024])
        rnd = random_ctrl(m, tr, rng) if len(tr) else np.array([0.0])
        st10 = float((tr.pnl - 2 * (10 - SLIP)).mean()) if len(tr) else None
        chk = {"1 沒有任何一筆虧損 > 300 點": s_all.get("n_big_loss", 1) == 0,
               "2 95% 的虧損 ≤ 150 點": (s_all.get("loss_p95") or 999) <= CAP,
               "3 賺錢單前 10% 平均 ≥ 3R": (s_all.get("top10_R") or 0) >= 3,
               "4 每筆 > 0、t ≥ 2.33，2025–26 每筆 > 0": bool(s_all.get("n") and s_all["mean"] > 0 and (s_all["t"] or 0) >= T_REQ and s_rec.get("n") and s_rec["mean"] > 0),
               "5 勝過 95% 隨機進場（同出場）": bool(s_all.get("n") and s_all["mean"] > np.percentile(rnd, 95)),
               "6 滑價 10 點每筆仍 > 0": bool(st10 is not None and st10 > 0)}
        by_year = {int(y): {"n": int(len(g)), "mean": float(g.pnl.mean()), "sum": float(g.pnl.sum())} for y, g in tr.groupby("year")} if len(tr) else {}
        res["tfs"][str(T)] = {"events": int(nev), "skipped_risk_cap": int(skipped), "ALL": s_all, "2018-24": s_is, "2025-26": s_rec,
                              "rand": {"median": float(np.median(rnd)), "p95": float(np.percentile(rnd, 95)),
                                       "pct_rank": float((rnd < s_all.get("mean", -9e9)).mean())},
                              "stress10": st10, "by_year": by_year, "checks": {k: bool(v) for k, v in chk.items()}, "pass": bool(all(chk.values()))}
        g = res["tfs"][str(T)]
        print(T, "events", nev, "skip", skipped, "ALL", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s_all.items() if k != "reasons"},
              "reasons", s_all.get("reasons"), "25-26", (s_rec.get("n"), round(s_rec.get("mean", 0), 1)), "rand", g["rand"], "pass", g["pass"], flush=True)
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
