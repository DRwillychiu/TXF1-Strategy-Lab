"""停損優先＋盈虧比：從高點直接急殺之後，用「停損 S、停利 R×S」出場（1 分 K 判斷先碰哪一個）。

事件（Willy 的寫法：X 分鐘內跌 Y%）：
  在 1 分 K 的第 t 分鐘：
    H_X ＝ 最近 X 個交易分鐘的最高價；H_5d ＝ 最近 5 個交易日的最高價
    從高點直接殺：H_X ＝ H_5d（5 日最高點就在最近 X 分鐘內）
    跌幅：1 − 收盤 ÷ H_X ≥ Y，Y ＝ 1 − exp(−k × σ60 × √(X/60))（σ60：前 20 日 60 分 K 標準差；現在等於幾 % 另列）
    條件「由否轉是」的那一分鐘觸發；持倉中不觸發
進場：觸發的下一分鐘收盤買 1 口
出場（只有三種）：
  停損：價格 ≤ 進場 ×（1 − S），S ＝ α × Y            → 先控制虧損
  停利：價格 ≥ 進場 ×（1 ＋ R × S）                   → 盈虧比 R
  保險：3 個交易日都沒碰到 → 收盤出場（報告占比）
  同一分鐘兩個都碰到 → 算停損（保守）；開盤跳過停損／停利 → 用開盤價成交
成本：大台每口來回 ＝ 手續費 32 元 × 2 ＋ 期交稅 十萬分之二 × 2 ＋ 滑價 5 點 × 2（逐筆用當時價格）；另做滑價 10、20 點壓力測試
格點：X ∈ {60, 120, 240} 分；k ∈ {2, 3}；α ∈ {1/3, 1/2, 3/4}；R ∈ {1.5, 2, 3}（54 組）
模式：
  pre ：2000–2017 日盤（第 3 步性質檢查；換月不調整，持有期間或 5 日視窗跨換月的不算）
  test：2018–2026（第 4 步；要先核對寫死的標準）
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vbracket.py pre .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vbracket_out
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vregime as VR  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402
from step4_backtest import settlement_days, cost_pts  # noqa: E402
from plunge_backtest import plateau_pick, check_lock  # noqa: E402

GRID = {"X": [60, 120, 240], "k": [2.0, 3.0], "alpha": [1 / 3, 1 / 2, 3 / 4], "R": [1.5, 2.0, 3.0]}
SEED = 20261127
P_NOW = 37854.0


def setup(src: Path, mode: str):
    if mode == "pre":
        ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2000, 1, 1), dt.date(2017, 12, 31), day_only=True)
        Craw = C.copy()
        bpd, mpd = 5, 300
    else:
        ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
        Craw = C.copy()
        O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
        bpd, mpd = 19, 1140
    b = VR.bars60(ts, O, H, L, C, Craw, V, sess, sidx)
    days_day = sorted({t.date() for t, s in zip(ts, sess) if s == 0})
    b["roll"] = VR.roll_bars(b, days_day, mode)
    lc, sig, z4, csr = VR.core(b, mode, bpd)
    n = len(C)
    bar_of_min = np.repeat(np.arange(len(b["i0"])), b["i1"] - b["i0"] + 1)
    sig_min = sig[bar_of_min]                                   # 當根以前的 σ（不含當根）
    roll_min = np.zeros(n, int)
    roll_min[b["i0"][b["roll"] == 1]] = 1                       # 換月那根的第一分鐘
    t64 = np.array(ts, dtype="datetime64[m]")
    return {"ts": t64, "O": O, "H": H, "L": L, "C": C, "Craw": Craw, "sess": sess, "sig": sig_min,
            "csr": np.cumsum(roll_min), "years": t64.astype("datetime64[Y]").astype(int) + 1970,
            "hour": (t64 - t64.astype("datetime64[D]")).astype(int) // 60, "mpd": mpd, "mode": mode}


def triggers(d, X, k):
    H, C = d["H"], d["C"]
    hX = pd.Series(H).rolling(X, min_periods=X).max().values
    h5 = pd.Series(H).rolling(5 * d["mpd"], min_periods=5 * d["mpd"]).max().values
    Y = 1 - np.exp(-k * d["sig"] * math.sqrt(X / 60.0))
    cond = (hX == h5) & np.isfinite(Y) & ((1 - C / hX) >= Y)
    if d["mode"] == "pre":                                      # 5 日視窗跨換月（未調整價格）的不算
        w = 5 * d["mpd"]
        span = np.zeros(len(C), bool)
        span[w - 1:] = (d["csr"][w - 1:] - d["csr"][:len(C) - (w - 1)]) > 0
        cond &= ~span
    prev = np.r_[False, cond[:-1]]
    return np.flatnonzero(cond & ~prev), Y


def bracket(d, e, S, R, cap, slip=5.0):
    """從第 e 分鐘收盤進場；回傳 (出場分鐘, 出場價(調整後), 類型)。"""
    O, H, L, C = d["O"], d["H"], d["L"], d["C"]
    P = C[e]
    stop, tgt = P * (1 - S), P * (1 + R * S)
    a, z = e + 1, min(e + 1 + cap, len(C))
    if a >= z:
        return None
    hs = L[a:z] <= stop
    ht = H[a:z] >= tgt
    js = int(np.argmax(hs)) if hs.any() else 10 ** 9
    jt = int(np.argmax(ht)) if ht.any() else 10 ** 9
    if js == 10 ** 9 and jt == 10 ** 9:
        return z - 1, C[z - 1], "time"
    if js <= jt:
        j = a + js
        return j, min(stop, O[j]), "stop"
    j = a + jt
    return j, max(tgt, O[j]), "target"


def run_cell(d, trig, Y, alpha, R, period_mask, slips=(5.0,)):
    cap = 3 * d["mpd"]
    out, busy = [], -1
    for t in trig:
        e = t + 1
        if e <= busy or e >= len(d["C"]) or not period_mask[e]:
            continue
        S = alpha * Y[t]
        r = bracket(d, e, S, R, cap)
        if r is None:
            continue
        x, px, kind = r
        rolls = int(d["csr"][x] - d["csr"][e])
        if d["mode"] == "pre" and rolls:
            busy = x
            continue
        Praw = d["Craw"][e]
        gross = (px / d["C"][e] - 1) * Praw
        xraw = Praw * px / d["C"][e]
        base_cost = cost_pts("TXF", Praw, xraw)
        nets = {s: gross - (base_cost - 10.0 + 2 * s) * (1 + rolls) for s in slips}
        out.append({"t": int(t), "entry_min": int(e), "exit_min": int(x), "year": int(d["years"][e]), "kind": kind,
                    "S_pct": float(S * 100), "S_pts": float(S * Praw), "R": R, "gross": float(gross), "net": float(nets[5.0]),
                    "net_by_slip": {str(s): float(v) for s, v in nets.items()}, "hold_min": int(x - e), "rolls": rolls,
                    "entry_time": str(d["ts"][e]), "Y_pct": float(Y[t] * 100)})
        busy = x
    return out


def stats(tr):
    if not tr:
        return {"n": 0}
    net = np.array([t["net"] for t in tr])
    wins, loss = net[net > 0], net[net <= 0]
    S = np.array([t["S_pts"] for t in tr])
    c = np.array([t["gross"] - t["net"] for t in tr])
    R = tr[0]["R"]
    p_star = float(np.mean((1 + c / S) / (1 + R)))
    kinds = {k_: float(np.mean([t["kind"] == k_ for t in tr])) for k_ in ("target", "stop", "time")}
    by_year = {}
    for t in tr:
        by_year.setdefault(t["year"], []).append(t["net"])
    cur = mx = 0
    for v in net:
        cur = cur + 1 if v <= 0 else 0
        mx = max(mx, cur)
    p = float((net > 0).mean())
    payoff = float(wins.mean() / -loss.mean()) if len(wins) and len(loss) and loss.mean() < 0 else None
    # 時機優勢（和成本無關）：有分出勝負的交易裡，先碰停利的比例 vs 隨機漫步的 1/(1+R)
    nt = sum(t["kind"] == "target" for t in tr)
    ns = sum(t["kind"] == "stop" for t in tr)
    p0 = 1 / (1 + R)
    pr = nt / (nt + ns) if nt + ns else float("nan")
    z = (pr - p0) / math.sqrt(p0 * (1 - p0) / (nt + ns)) if nt + ns else float("nan")
    return {"n": int(len(net)), "mean": float(net.mean()), "t": float(net.mean() / (net.std(ddof=1) / math.sqrt(len(net)))) if len(net) > 1 else None,
            "win": p, "breakeven_win": p_star, "payoff": payoff, "avg_win": float(wins.mean()) if len(wins) else None,
            "avg_loss": float(loss.mean()) if len(loss) else None, "kinds": kinds, "worst": float(net.min()),
            "max_losing_streak": mx, "median_S_pts": float(np.median(S)), "median_hold_min": float(np.median([t["hold_min"] for t in tr])),
            "kelly": float(p - (1 - p) / payoff) if payoff else None,
            "p_target_first": float(pr), "p_random_walk": float(p0), "timing_edge": float(pr - p0), "timing_z": float(z),
            "by_year": {y: {"n": len(v), "mean": float(np.mean(v))} for y, v in sorted(by_year.items())}}


def run_pre(src: Path, out: Path):
    d = setup(src, "pre")
    if d["years"][-1] >= 2018:
        raise SystemExit("讀到 2018 年資料")
    allm = np.ones(len(d["C"]), bool)
    res = {"grid": {}}
    for X in GRID["X"]:
        for k in GRID["k"]:
            trig, Y = triggers(d, X, k)
            res.setdefault("n_triggers", {})[f"X{X}_k{k:g}"] = int(len(trig))
            res.setdefault("Y_pct_median", {})[f"X{X}_k{k:g}"] = float(np.median(Y[trig]) * 100) if len(trig) else None
            for a in GRID["alpha"]:
                for R in GRID["R"]:
                    tr = run_cell(d, trig, Y, a, R, allm)
                    res["grid"][f"X{X}_k{k:g}_a{a:.2f}_R{R:g}"] = stats(tr)
    out.mkdir(parents=True, exist_ok=True)
    (out / "pre.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("triggers", res["n_triggers"], "Y% median", {k_: round(v, 2) for k_, v in res["Y_pct_median"].items() if v})
    for key, s in res["grid"].items():
        if s["n"]:
            print(key, "n", s["n"], "mean %.1f t %.2f win %.2f breakeven %.2f | target-first %.2f vs RW %.2f z %.2f | time %.2f S %.0f" % (
                s["mean"], s["t"] or 0, s["win"], s["breakeven_win"], s["p_target_first"], s["p_random_walk"], s["timing_z"],
                s["kinds"]["time"], s["median_S_pts"]))


ACCOUNT, BUDGET, TMF_PV = 150_000.0, 0.15, 10.0


def trade_cost(Praw, xraw, kind, slip, product="TXF"):
    """手續費＋稅用 cost_pts（內含 2×5 點滑價，先扣掉）；滑價：進場 slip；出場停利（限價）0、其他 slip。"""
    base = cost_pts(product, Praw, xraw) - 10.0
    return base + slip + (0.0 if kind == "target" else slip)


def run_cell_test(d, trig, Y, alpha, R, period_mask, slips=(5.0, 10.0, 20.0)):
    cap = 3 * d["mpd"]
    out, busy = [], -1
    for t in trig:
        e = t + 1
        if e <= busy or e >= len(d["C"]) or not period_mask[e]:
            continue
        S = alpha * Y[t]
        r = bracket(d, e, S, R, cap)
        if r is None:
            continue
        x, px, kind = r
        rolls = int(d["csr"][x] - d["csr"][e])
        Praw = d["Craw"][e]
        ret = px / d["C"][e] - 1
        xraw = Praw * (1 + ret)
        gross = ret * Praw
        nets = {s_: gross - trade_cost(Praw, xraw, kind, s_) - (cost_pts("TXF", Praw, xraw) if rolls else 0.0) for s_ in slips}
        gap = 0.0
        if kind == "stop":
            gap = max(0.0, (d["C"][e] * (1 - S) - px) / d["C"][e] * Praw)      # 跳空穿過停損多賠的點數
        out.append({"t": int(t), "entry_min": int(e), "exit_min": int(x), "year": int(d["years"][e]), "kind": kind,
                    "entry_time": str(d["ts"][e]), "exit_time": str(d["ts"][x]), "session": int(d["sess"][e]),
                    "hour": int(d["hour"][e]), "S_frac": float(S), "S_pts": float(S * Praw), "R": R, "gross": float(gross),
                    "net": float(nets[5.0]), "net_pct": float(nets[5.0] / Praw * 100), "net_slip10": float(nets[10.0]),
                    "net_slip20": float(nets[20.0]), "gap_pts": float(gap), "rolls": rolls, "entry_raw": float(Praw),
                    "exit_raw": float(xraw), "hold_min": int(x - e), "Y_pct": float(Y[t] * 100)})
        busy = x
    return out


def stats_test(tr):
    if not tr:
        return {"n": 0}
    r = np.array([t["net_pct"] for t in tr])
    pts = np.array([t["net"] for t in tr])
    wins, loss = pts[pts > 0], pts[pts <= 0]
    S = np.array([t["S_pts"] for t in tr])
    c = np.array([t["gross"] - t["net"] for t in tr])
    R = tr[0]["R"]
    nt = sum(t["kind"] == "target" for t in tr)
    ns = sum(t["kind"] == "stop" for t in tr)
    p0 = 1 / (1 + R)
    pr = nt / (nt + ns) if nt + ns else float("nan")
    by_year = {}
    for t in tr:
        by_year.setdefault(t["year"], []).append(t["net_pct"])
    cur = mx = 0
    for v in pts:
        cur = cur + 1 if v <= 0 else 0
        mx = max(mx, cur)
    p = float((pts > 0).mean())
    payoff = float(wins.mean() / -loss.mean()) if len(wins) and len(loss) and loss.mean() < 0 else None
    worst = float(pts.min())
    gapmax = float(max(t["gap_pts"] for t in tr))
    return {"n": int(len(r)), "mean_pct": float(r.mean()),
            "t": float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))) if len(r) > 1 and r.std() > 0 else None,
            "mean_pts": float(pts.mean()), "mean_pts_today": float(r.mean() / 100 * P_NOW), "median_pts": float(np.median(pts)),
            "win": p, "breakeven_win": float(np.mean((1 + c / S) / (1 + R))), "payoff": payoff,
            "avg_win_pts": float(wins.mean()) if len(wins) else None, "avg_loss_pts": float(loss.mean()) if len(loss) else None,
            "kinds": {k_: float(np.mean([t["kind"] == k_ for t in tr])) for k_ in ("target", "stop", "time")},
            "p_target_first": float(pr), "p_random_walk": float(p0), "timing_edge": float(pr - p0),
            "timing_z": float((pr - p0) / math.sqrt(p0 * (1 - p0) / (nt + ns))) if nt + ns else None,
            "worst_pts": worst, "worst_gap_pts": gapmax, "max_losing_streak": mx,
            "median_S_pts": float(np.median(S)), "p90_S_pts": float(np.percentile(S, 90)),
            "median_hold_min": float(np.median([t["hold_min"] for t in tr])),
            "mean_pts_slip10": float(np.mean([t["net_slip10"] for t in tr])), "mean_pts_slip20": float(np.mean([t["net_slip20"] for t in tr])),
            "tmf_by_worst": int((ACCOUNT * BUDGET) // max(1.0, -worst * TMF_PV)) if worst < 0 else None,
            "tmf_by_p90_stop_plus_gap": int((ACCOUNT * BUDGET) // ((np.percentile(S, 90) + gapmax) * TMF_PV)),
            "by_year": {y: {"n": len(v), "mean_pct": float(np.mean(v))} for y, v in sorted(by_year.items())},
            "by_session": {"day_mean_pts": float(np.mean([t["net"] for t in tr if t["session"] == 0])) if any(t["session"] == 0 for t in tr) else None,
                           "night_mean_pts": float(np.mean([t["net"] for t in tr if t["session"] == 1])) if any(t["session"] == 1 for t in tr) else None,
                           "n_day": sum(t["session"] == 0 for t in tr), "n_night": sum(t["session"] == 1 for t in tr)}}


def placebo_test(d, tr, reps=2000):
    if not tr:
        return None
    rng = np.random.default_rng(SEED)
    cap = 3 * d["mpd"]
    n = len(d["C"])
    groups = {}
    draws = np.full((reps, len(tr)), np.nan)
    for j, t in enumerate(tr):
        key = (t["year"], t["hour"], t["session"])
        if key not in groups:
            groups[key] = np.flatnonzero((d["years"] == key[0]) & (d["hour"] == key[1]) & (d["sess"] == key[2]) &
                                         (np.arange(n) < n - 2))
        g = groups[key]
        picks = g[rng.integers(0, len(g), size=reps)]
        for i, e in enumerate(picks):
            r_ = bracket(d, int(e), t["S_frac"], t["R"], cap)
            if r_ is None:
                continue
            x, px, kind = r_
            Praw = d["Craw"][e]
            ret = px / d["C"][e] - 1
            xraw = Praw * (1 + ret)
            rolls = int(d["csr"][x] - d["csr"][e])
            net = ret * Praw - trade_cost(Praw, xraw, kind, 5.0) - (cost_pts("TXF", Praw, xraw) if rolls else 0.0)
            draws[i, j] = net / Praw * 100
    pm = np.nanmean(draws, axis=1)
    m = float(np.mean([t["net_pct"] for t in tr]))
    return {"share_below": float(np.mean(pm < m)), "placebo_mean_pct": float(np.mean(pm)), "placebo_p95_pct": float(np.percentile(pm, 95))}


def verdict_test(st_, pl, is_is):
    yrs = st_.get("by_year", {})
    pos = sum(1 for v in yrs.values() if v["mean_pct"] > 0)
    share = pl["share_below"] if pl else 0.0
    pay = st_.get("payoff") or 0.0
    if is_is:
        c = {"筆數 ≥ 30": st_["n"] >= 30, "平均 > 0": st_.get("mean_pct", -1) > 0, "t ≥ 3.0": (st_.get("t") or 0) >= 3.0,
             "比隨機進場 95% 好": share >= 0.95, "6 年至少 4 年為正": pos >= 4, "實際盈虧比 ≥ 1.5": pay >= 1.5}
    else:
        if st_["n"] < 15:
            return {"result": "僅列觀察", "n": st_["n"]}
        c = {"平均 > 0": st_["mean_pct"] > 0, "t ≥ 1.65": (st_.get("t") or 0) >= 1.65, "比隨機進場 90% 好": share >= 0.90,
             "3 年至少 2 年為正": pos >= 2, "實際盈虧比 ≥ 1.5": pay >= 1.5}
    c["result"] = "通過" if all(c.values()) else "不通過"
    c["years_pos"] = pos
    return c


def run_test(src: Path, out: Path, criteria: Path, lock: Path, l3_csv: Path):
    lock_info = check_lock(criteria, lock)
    d = setup(src, "test")
    day = d["ts"].astype("datetime64[D]")
    pin = {"IS": (day >= np.datetime64("2018-01-01")) & (day <= np.datetime64("2023-12-31")),
           "OOS": (day >= np.datetime64("2024-01-01")) & (day <= np.datetime64("2026-11-25"))}
    res = {"lock": lock_info, "data": {"first": str(d["ts"][0]), "last": str(d["ts"][-1]), "n_min": int(len(d["C"]))}, "grid_IS": {}}
    cells, trig_cache = {}, {}
    for X in GRID["X"]:
        for k in GRID["k"]:
            trig_cache[(X, k)] = triggers(d, X, k)
            for a in GRID["alpha"]:
                for R in GRID["R"]:
                    st_ = stats_test(run_cell_test(d, *trig_cache[(X, k)], a, R, pin["IS"]))
                    cells[(X, k, a, R)] = {"n": st_["n"], "t": st_.get("t") if st_.get("t") is not None else float("nan")}
                    res["grid_IS"][f"X{X}_k{k:g}_a{a:.2f}_R{R:g}"] = {kk: st_.get(kk) for kk in ("n", "mean_pct", "t", "mean_pts_today", "win", "breakeven_win", "payoff", "timing_edge")}
    best, score = plateau_pick(cells, GRID)
    res["plateau_score"] = {f"X{c[0]}_k{c[1]:g}_a{c[2]:.2f}_R{c[3]:g}": v for c, v in score.items()}
    X, k, a, R = best
    res["selected"] = {"X": X, "k": k, "alpha": a, "R": R}
    out.mkdir(parents=True, exist_ok=True)
    all_tr = []
    for p in ("IS", "OOS"):
        tr = run_cell_test(d, *trig_cache[(X, k)], a, R, pin[p])
        st_ = stats_test(tr)
        pl = placebo_test(d, tr)
        st_["placebo"] = pl
        st_["verdict"] = verdict_test(st_, pl, p == "IS") if st_["n"] else {"result": "僅列觀察", "n": 0}
        for prod in ("MXF", "TMF"):
            st_[f"mean_pts_{prod}"] = float(np.mean([t["gross"] - (cost_pts(prod, t["entry_raw"], t["exit_raw"]) - 10.0 + 5.0 + (0.0 if t["kind"] == "target" else 5.0)) * (1 + t["rolls"]) for t in tr])) if tr else None
        res[f"selected_{p}"] = st_
        all_tr += tr
        pd.DataFrame(tr).to_csv(out / f"trades_{p}.csv", index=False, encoding="utf-8-sig")
    res["l3_overlap"] = VR.l3_overlap(all_tr, l3_csv)
    (out / "test.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("selected", res["selected"])
    for p in ("IS", "OOS"):
        s_ = res[f"selected_{p}"]
        print(p, {kk: s_.get(kk) for kk in ("n", "mean_pct", "t", "mean_pts", "mean_pts_today", "win", "breakeven_win", "payoff", "timing_edge", "worst_pts", "worst_gap_pts", "max_losing_streak", "median_S_pts", "mean_pts_slip10", "mean_pts_slip20", "tmf_by_p90_stop_plus_gap")})
        print("   kinds", s_.get("kinds"), "placebo", s_.get("placebo"), "verdict", s_.get("verdict"))
        print("   by_year", s_.get("by_year"), "session", s_.get("by_session"))
    print("L3", res["l3_overlap"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pre", "test"])
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--criteria")
    ap.add_argument("--lock")
    ap.add_argument("--l3", default="reports/L3_trades.csv")
    a = ap.parse_args()
    if a.mode == "pre":
        run_pre(Path(a.src), Path(a.out))
    else:
        if not a.criteria or not a.lock:
            raise SystemExit("test 模式要 --criteria 和 --lock")
        run_test(Path(a.src), Path(a.out), Path(a.criteria), Path(a.lock), Path(a.l3))


if __name__ == "__main__":
    main()
