"""最後一輪 A：上帝視角上限檢查——把全部 K 棒＋日線資訊丟給模型，逐年往前推，看樣本外分不分得出「會彈／續殺」。
照 REBOUND_FINAL_PROTOCOL_20261128.md 第 2 節（啟動核對 SHA）。模型用 numpy 自己寫（L2 邏輯迴歸、決策樹樁提升）。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/final_a_model.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_screen as PS  # noqa: E402

LOCK = "REBOUND_FINAL_PROTOCOL_20261128.md"
TFS = [10, 15, 30, 60]
BASE = ["bars_from_high", "z4", "dd95", "last_bar_share", "clv", "lower_wick", "bear_body", "range_x", "vol_x", "trend", "vol_regime", "night",
        "fresh", "D_pct", "sigma_pct"]
DAILY = ["above200", "dist200", "rsi2", "atr_pct", "ret5d", "dist_hi20", "p1_window"]
EXTRA = ["min_open", "dow", "ev_prev96", "bars_since_prev"]
FEATS = BASE + DAILY + EXTRA
COST = 13.6
Z_REQ = 2.50


def check_lock(base):
    info = json.loads((base / "final_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if sha != info["sha256"]:
        raise SystemExit(f"協定 SHA 不符，拒跑：{sha}")
    return sha


def daily_feats(b):
    C, H, L = b["C"], b["H"], b["L"]
    sma200 = pd.Series(C).rolling(200).mean().values
    pc = np.r_[np.nan, C[:-1]]
    tr = np.nanmax(np.c_[H - L, np.abs(H - pc), np.abs(L - pc)], axis=1)
    atr = pd.Series(tr).rolling(20).mean().values
    rsi = PS.rsi_wilder(C, 2)
    hi20 = pd.Series(H).rolling(20).max().values
    p1 = (C > sma200) & (rsi < 10)
    p1w = pd.Series(p1.astype(float)).rolling(3, min_periods=1).max().values
    r5 = np.r_[np.full(5, np.nan), C[5:] / C[:-5] - 1]
    return {"above200": (C > sma200).astype(float), "dist200": C / sma200 - 1, "rsi2": rsi, "atr_pct": atr / C, "ret5d": r5,
            "dist_hi20": C / hi20 - 1, "p1_window": p1w}


def build(m, b, df, T):
    e = pd.read_csv(Path(sys.argv[2]) / "verify_out" / f"events_{T}.csv")
    t64 = pd.to_datetime(e.time).values.astype("datetime64[m]")
    k = np.searchsorted(m["ts"], t64)
    ok = (k < len(m["ts"])) & (m["ts"][np.minimum(k, len(m["ts"]) - 1)] == t64)
    e, k = e[ok].reset_index(drop=True), k[ok]
    j = np.searchsorted(b["date"], m["tdate"][k])
    for f in DAILY:
        e[f] = df[f][np.maximum(j - 1, 0)]
    hh = m["hhmm"][k]
    mins = (hh // 100) * 60 + hh % 100
    e["min_open"] = np.where(m["sess"][k] == 0, mins - 525, np.where(hh >= 1501, mins - 900, 540 + mins))
    e["dow"] = pd.to_datetime(m["tdate"][k]).dayofweek
    tt = e.t.values
    e["bars_since_prev"] = np.r_[np.nan, np.diff(tt)]
    e["ev_prev96"] = [int(((tt < x) & (tt >= x - 96)).sum()) for x in tt]
    e["fresh"] = e.fresh.astype(float)
    e["price_raw"] = m["Craw"][k]
    e["D_pts"] = e.D_pct / 100 * e.price_raw
    e = e[e.label.isin(["rebound", "continue"])].reset_index(drop=True)
    e["y"] = (e.label == "rebound").astype(int)
    return e


def auc_z(p, y):
    p, y = np.asarray(p, float), np.asarray(y, int)
    n1, n0 = int(y.sum()), int((1 - y).sum())
    if n1 < 8 or n0 < 8:
        return None, None
    rk = pd.Series(p).rank().values
    a = (rk[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
    return float(a), float((a - 0.5) / math.sqrt((n1 + n0 + 1) / (12 * n1 * n0)))


def wilson_lo(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    return float((p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n))


def fit_logit(X, y, lam=10.0, iters=30):
    n, d = X.shape
    Xb = np.c_[np.ones(n), X]
    w = np.zeros(d + 1)
    R = lam * np.eye(d + 1)
    R[0, 0] = 0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
        g = Xb.T @ (p - y) + R @ w
        Hm = (Xb * (p * (1 - p))[:, None]).T @ Xb + R
        w -= np.linalg.solve(Hm, g)
    return w


def fit_stumps(Xtr, y, rounds=300, lr=0.05, nbin=32):
    n, d = Xtr.shape
    edges = [np.unique(np.quantile(Xtr[:, j], np.linspace(0, 1, nbin + 1)[1:-1])) for j in range(d)]
    B = np.stack([np.searchsorted(edges[j], Xtr[:, j], side="right") for j in range(d)], axis=1)
    F = np.full(n, math.log(max(y.mean(), 1e-6) / max(1 - y.mean(), 1e-6)))
    f0, model = F[0], []
    for _ in range(rounds):
        p = 1 / (1 + np.exp(-F))
        g, h = y - p, p * (1 - p)
        best = None
        for j in range(d):
            nb = len(edges[j]) + 1
            G = np.bincount(B[:, j], weights=g, minlength=nb).cumsum()
            Hh = np.bincount(B[:, j], weights=h, minlength=nb).cumsum()
            cnt = np.bincount(B[:, j], minlength=nb).cumsum()
            GL, HL, cL = G[:-1], Hh[:-1], cnt[:-1]
            GR, HR, cR = G[-1] - GL, Hh[-1] - HL, n - cL
            okm = (cL >= 30) & (cR >= 30)
            if not okm.any():
                continue
            gain = np.where(okm, GL ** 2 / (HL + 1.0) + GR ** 2 / (HR + 1.0), -1)
            s = int(np.argmax(gain))
            if best is None or gain[s] > best[0]:
                best = (gain[s], j, s, GL[s] / (HL[s] + 1.0), GR[s] / (HR[s] + 1.0))
        if best is None:
            break
        _, j, s, vl, vr = best
        F += lr * np.where(B[:, j] <= s, vl, vr)
        model.append((j, s, lr * vl, lr * vr))
    return f0, edges, model


def pred_stumps(mod, X):
    f0, edges, model = mod
    F = np.full(len(X), f0)
    cache = {}
    for j, s, vl, vr in model:
        if j not in cache:
            cache[j] = np.searchsorted(edges[j], X[:, j], side="right")
        F += np.where(cache[j] <= s, vl, vr)
    return F


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "final_out"
    m = PS.load(src)
    b = PS.daily(m)
    df = daily_feats(b)
    res = {"lock_sha256": sha, "A": {}}
    for T in TFS:
        e = build(m, b, df, T)
        preds = {"logit": np.full(len(e), np.nan), "stumps": np.full(len(e), np.nan)}
        top = {"logit": np.zeros(len(e), bool), "stumps": np.zeros(len(e), bool)}
        for Y in range(2021, 2027):
            tr, te = (e.year < Y).values, (e.year == Y).values
            if te.sum() < 5 or tr.sum() < 200:
                continue
            Xtr, Xte = e.loc[tr, FEATS].values.astype(float), e.loc[te, FEATS].values.astype(float)
            med = np.nanmedian(Xtr, axis=0)
            Xtr = np.where(np.isfinite(Xtr), Xtr, med)
            Xte = np.where(np.isfinite(Xte), Xte, med)
            ytr = e.y.values[tr].astype(float)
            mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-12
            Ztr, Zte = np.clip((Xtr - mu) / sd, -5, 5), np.clip((Xte - mu) / sd, -5, 5)
            w = fit_logit(Ztr, ytr)
            ptr, pte = np.c_[np.ones(len(Ztr)), Ztr] @ w, np.c_[np.ones(len(Zte)), Zte] @ w
            preds["logit"][te] = pte
            top["logit"][te] = pte >= np.quantile(ptr, 2 / 3)
            mod = fit_stumps(Xtr, ytr)
            ptr, pte = pred_stumps(mod, Xtr), pred_stumps(mod, Xte)
            preds["stumps"][te] = pte
            top["stumps"][te] = pte >= np.quantile(ptr, 2 / 3)
        be = (1 + COST / (e.D_pts / 3)) / 2
        res["A"][str(T)] = {"n": int(len(e)), "base_rate": float(e.y.mean())}
        for mn in preds:
            g = {}
            for wn, (a, z) in {"2021-24": (2021, 2024), "2024-26": (2024, 2026), "2025-26": (2025, 2026)}.items():
                s = ((e.year >= a) & (e.year <= z) & np.isfinite(preds[mn])).values
                au, zz = auc_z(preds[mn][s], e.y.values[s])
                tp = s & top[mn]
                k_, n_ = int(e.y.values[tp].sum()), int(tp.sum())
                g[wn] = {"n": int(s.sum()), "auc": au, "z": zz, "base": float(e.y.values[s].mean()) if s.any() else None,
                         "top_n": n_, "top_rate": float(k_ / n_) if n_ else None, "top_lo95": wilson_lo(k_, n_),
                         "breakeven": float(be[tp].mean()) if n_ else None}
            a, c_ = g["2025-26"], g["2021-24"]
            g["pass"] = bool(a["auc"] is not None and a["auc"] >= 0.56 and a["z"] >= Z_REQ and c_["auc"] is not None and c_["auc"] > 0.53
                             and a["top_lo95"] is not None and a["top_lo95"] >= a["breakeven"])
            res["A"][str(T)][mn] = g
            print(T, mn, {k: (round(v["auc"], 3), round(v["z"], 2), v["top_n"], round(v["top_rate"] or 0, 3), round(v["top_lo95"] or 0, 3),
                             round(v["breakeven"] or 0, 3)) for k, v in g.items() if k != "pass"}, "pass", g["pass"], flush=True)
        # 描述：多頭＋日線超賣 vs 其他（不判定）
        d = {}
        for nm, mk in (("P1 窗口（多頭＋近 3 天 RSI2<10）", e.p1_window == 1), ("200 日線上、非 P1 窗口", (e.above200 == 1) & (e.p1_window != 1)),
                       ("200 日線下", e.above200 == 0)):
            for wn, yy in (("2018-24", e.year <= 2024), ("2025-26", e.year >= 2025)):
                s = e[mk & yy]
                d[f"{nm}｜{wn}"] = {"n": int(len(s)), "rebound": float(s.y.mean()) if len(s) else None, "lo95": wilson_lo(int(s.y.sum()), len(s))}
        res["A"][str(T)]["regime_table"] = d
        # 上帝視角：如果分辨力是 a，每筆期望值（1:1，±D/3）
        s = e[e.year >= 2025]
        d3 = (s.D_pts / 3).mean()
        res["A"][str(T)]["oracle"] = {"n_per_year": float(len(s) / 1.9), "D3_pts": float(d3),
                                      "ev_by_acc": {str(a): float((2 * a - 1) * d3 - COST) for a in (0.5, 0.55, 0.6, 0.65, 0.7, 1.0)}}
    res["A_pass_any"] = bool(any(res["A"][str(T)][mn]["pass"] for T in TFS for mn in ("logit", "stumps")))
    (out / "a_model.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print("A_pass_any", res["A_pass_any"])
    for T in TFS:
        print(T, "oracle", res["A"][str(T)]["oracle"])
        print(T, "regime", {k: (v["n"], None if v["rebound"] is None else round(v["rebound"], 3)) for k, v in res["A"][str(T)]["regime_table"].items()})


if __name__ == "__main__":
    main()
