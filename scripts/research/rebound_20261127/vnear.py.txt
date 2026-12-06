"""近底進場版：急殺用各週期偵測，進場在 1 分 K 上「從最低點反彈 B 就買」，停損放在最低點下方。

Willy 11/27：「我不希望我的搶反彈策略變成，上漲500點以上才來搶反彈。我要的就是今天搶反彈，離底部可能不到100點。」

偵測（每個週期 T＝3、5、10、15、30、60 分，定義按根數對應，同 vmulti.py）：
  最近 4 根跌 ≥ k × σ_T × √4（k＝2、3），而且最近 95 根最高價出現在 8 根內（從高點直接殺）
  偵測到之後「待命」8 根 T 分 K
待命時（1 分 K）：
  L* ＝ 從高點到現在的最低價（隨新低更新）
  B ＝ m × σ60 × 價格（m＝0.3、0.6；2026 年約 50、100 點），σ60 是前 20 日 60 分 K 標準差
  觸價買單掛在 L* ＋ B：這一分鐘沒有創新低、而且最高價 ≥ L* ＋ B → 成交在 max(L* ＋ B, 開盤)
  停損：L* − 0.5 × B（每口風險約 1.5 × B）；停利：進場 ＋ R × 風險（R＝1.5、2、3，限價）
  停損後如果還在待命、次數 < 2，等下一次「從新低反彈 B」再進一次
  不追價：開盤已經比 L* 高出 2B 以上就不進，等拉回
  保險出場：57 根 T 分 K 都沒碰到 → 收盤出場
成本：手續費＋稅＋滑價 5 點（進場、停損、保險出場）；停利限價不計滑價
模式：
  diag：2018–2026，量「收紅確認」進場（上一版）離最低點幾點（換成現在 37,854 點）
  pre ：2000–2017 日盤，各週期 12 組（第 3 步性質檢查）
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vnear.py diag .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vnear_out
  python -I -X utf8 scripts/research/rebound_20261127/vnear.py pre  .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vnear_out
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vmulti as VM  # noqa: E402
import vregime as VR  # noqa: E402
from step4_backtest import cost_pts  # noqa: E402

TFS = (3, 5, 10, 15, 30, 60)
GRID = {"k": [2.0, 3.0], "m": [0.3, 0.6], "R": [1.5, 2.0, 3.0]}
ARM_BARS, MAX_TRIES, STOP_FRAC = 8, 2, 0.5
P_NOW = 37854.0


def sigma60_per_min(m):
    """每一分鐘對應的 60 分 K σ（前 20 日，不含當根）。"""
    core = VM.tf_core(m, 60)
    b, sig = core[0], core[1]
    bar_of_min = np.repeat(np.arange(len(b["i0"])), b["i1"] - b["i0"] + 1)
    return sig[bar_of_min]


def bracket(m, e, entry, stop, tgt, cap):
    O, H, L, C = m["O"], m["H"], m["L"], m["C"]
    a, zz = e + 1, min(e + 1 + cap, len(C))
    if a >= zz:
        return None
    hs = L[a:zz] <= stop
    ht = H[a:zz] >= tgt
    js = int(np.argmax(hs)) if hs.any() else 10 ** 9
    jt = int(np.argmax(ht)) if ht.any() else 10 ** 9
    # 進場那一分鐘本身：收盤低於停損（同一分鐘內又跌回）→ 算停損
    if C[e] <= stop:
        return e, min(stop, C[e]), "stop"
    if js == 10 ** 9 and jt == 10 ** 9:
        return zz - 1, C[zz - 1], "time"
    if js <= jt:
        j = a + js
        return j, min(stop, O[j]), "stop"
    j = a + jt
    return j, max(tgt, O[j]), "target"


def run(m, T, k, mm, R, core, s60, period=None):
    b, sig, z, T_hi, bpd = core
    ev = VR.events(z, k)
    ev = ev[np.isfinite(T_hi[ev]) & (T_hi[ev] <= VM.F_HI)]
    O, H, L, C = m["O"], m["H"], m["L"], m["C"]
    cap = VM.CAP_BARS * T
    nb, n = len(b["C"]), len(C)
    out, busy = [], -1
    for t in ev:
        arm_end = b["i1"][min(t + ARM_BARS, nb - 1)]
        start = b["i1"][t] + 1
        if start <= busy or start >= n:
            continue
        if not np.isfinite(s60[start]):
            continue
        hi_bar = t - int(T_hi[t])
        Lstar = float(L[b["i0"][hi_bar]:start].min())        # 從高點那根到現在的最低價
        tries = 0
        j = start
        while j <= arm_end and j < n - 1 and tries < MAX_TRIES:
            B = mm * s60[j] * C[j]
            if L[j] < Lstar:                                   # 這一分鐘創新低：更新 L*，這一分鐘不進場
                Lstar = float(L[j])
                j += 1
                continue
            trig = Lstar + B
            if O[j] > trig and O[j] - Lstar > 2 * B:            # 已經離低點超過 2B：不追，等拉回
                j += 1
                continue
            if H[j] >= trig:
                e = j
                entry = max(trig, O[j])
                if period is not None and not period[e]:
                    break
                stop = Lstar - STOP_FRAC * B
                risk = entry - stop
                tgt = entry + R * risk
                r_ = bracket(m, e, entry, stop, tgt, cap)
                if r_ is None:
                    break
                x, px, kind = r_
                rolls = int(m["csr"][x] - m["csr"][e])
                if m["mode"] == "pre" and rolls:
                    busy = x
                    break
                Praw = m["Craw"][e]
                scale = Praw / C[e]                            # 調整後價格 → 原始點數
                gross = (px - entry) * scale
                xraw = Praw + gross
                cost = (cost_pts("TXF", Praw, xraw) - (5.0 if kind == "target" else 0.0)) * (1 + rolls)
                nets = {}
                for sl in (10.0, 20.0):
                    nets[sl] = gross - (cost_pts("TXF", Praw, xraw) - 10.0 + sl + (0.0 if kind == "target" else sl)) * (1 + rolls)
                for prod in ("MXF", "TMF"):
                    nets[prod] = gross - (cost_pts(prod, Praw, xraw) - 10.0 + 5.0 + (0.0 if kind == "target" else 5.0)) * (1 + rolls)
                gap = max(0.0, (stop - px) * scale) if kind == "stop" else 0.0
                out.append({"year": int(m["years"][e]), "kind": kind, "net": float(gross - cost),
                            "net_pct": float((gross - cost) / Praw * 100), "risk_pts": float(risk * scale),
                            "risk_today": float(risk / entry * P_NOW), "B_today": float(B / C[j] * P_NOW),
                            "entry_above_low_today": float((entry - Lstar) / entry * P_NOW), "cost": float(cost), "R": R,
                            "try": tries + 1, "hold_min": int(x - e), "entry_time": str(m["ts"][e]), "sess": int(m["sess"][e]),
                            "exit_time": str(m["ts"][x]), "gap_pts": float(gap), "net_slip10": float(nets[10.0]),
                            "net_slip20": float(nets[20.0]), "net_MXF": float(nets["MXF"]), "net_TMF": float(nets["TMF"]),
                            "entry_min": int(e), "hour": int((m["ts"][e] - m["ts"][e].astype("datetime64[D]")).astype(int) // 60),
                            "B_frac": float(B / C[j]), "m": mm})
                busy = x
                tries += 1
                if kind != "stop":
                    break
                j = x + 1
                Lstar = float(min(Lstar, L[e:x + 1].min()))
                continue
            j += 1
    return out


def stats(tr):
    if len(tr) < 2:
        return {"n": len(tr)}
    r = np.array([t["net_pct"] for t in tr])
    pts = np.array([t["net"] for t in tr])
    R = tr[0]["R"]
    nt = sum(t["kind"] == "target" for t in tr)
    ns = sum(t["kind"] == "stop" for t in tr)
    p0 = 1 / (1 + R)
    pr = nt / (nt + ns) if nt + ns else float("nan")
    wins, loss = pts[pts > 0], pts[pts <= 0]
    risk = np.array([t["risk_pts"] for t in tr])
    c = np.array([t["cost"] for t in tr])
    return {"n": int(len(r)), "mean_pct": float(r.mean()), "t": float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))) if r.std() > 0 else None,
            "mean_pts_today": float(r.mean() / 100 * P_NOW), "win": float((pts > 0).mean()),
            "breakeven_win": float(np.mean((1 + c / risk) / (1 + R))),
            "payoff": float(wins.mean() / -loss.mean()) if len(wins) and len(loss) and loss.mean() < 0 else None,
            "timing_edge": float(pr - p0), "timing_z": float((pr - p0) / math.sqrt(p0 * (1 - p0) / (nt + ns))) if nt + ns else None,
            "time_share": float(np.mean([t["kind"] == "time" for t in tr])),
            "median_entry_above_low_today": float(np.median([t["entry_above_low_today"] for t in tr])),
            "p90_entry_above_low_today": float(np.percentile([t["entry_above_low_today"] for t in tr], 90)),
            "median_risk_today": float(np.median([t["risk_today"] for t in tr])), "cost_over_risk": float(np.median(c / risk)),
            "share_second_try": float(np.mean([t["try"] == 2 for t in tr]))}


def run_pre(src: Path, out: Path):
    m = VM.load_min(src, "pre")
    if m["years"][-1] >= 2018:
        raise SystemExit("讀到 2018 年資料")
    s60 = sigma60_per_min(m)
    res = {}
    for T in TFS:
        core = VM.tf_core(m, T)
        for k in GRID["k"]:
            for mm in GRID["m"]:
                for R in GRID["R"]:
                    res[f"T{T}_k{k:g}_m{mm:g}_R{R:g}"] = stats(run(m, T, k, mm, R, core, s60))
        print("T", T, "done", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "pre.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for key, s in res.items():
        if s.get("n", 0) >= 2:
            print(key, "n", s["n"], "mean%% %.3f t %.2f win %.2f be %.2f edge %+.2f z %.2f time %.2f above_low %.0f risk %.0f c/r %.2f try2 %.2f" % (
                s["mean_pct"], s["t"] or 0, s["win"], s["breakeven_win"], s["timing_edge"], s["timing_z"] or 0, s["time_share"],
                s["median_entry_above_low_today"], s["median_risk_today"], s["cost_over_risk"], s["share_second_try"]))


def run_diag(src: Path, out: Path):
    """上一版「收紅確認」進場離最低點幾點（不算報酬）。"""
    m = VM.load_min(src, "test")
    res = {}
    for T in TFS:
        b, sig, z, T_hi, bpd = VM.tf_core(m, T)
        ev = VR.events(z, 2.0)
        ev = ev[np.isfinite(T_hi[ev]) & (T_hi[ev] <= VM.F_HI) & (b["ts"][ev] >= np.datetime64("2018-01-01"))]
        d = []
        for t in ev:
            ups = [u for u in range(t + 1, min(t + 5, len(b["C"]))) if b["C"][u] > b["O"][u]]
            if not ups:
                continue
            e = b["i1"][ups[0]] + 1
            if e >= len(m["C"]):
                continue
            hi_bar = t - int(T_hi[t])
            low = m["L"][b["i0"][hi_bar]:e].min()
            d.append((m["C"][e] - low) / m["C"][e] * P_NOW)
        d = np.array(d)
        res[T] = {"n": int(len(d)), "median": float(np.median(d)), "p25": float(np.percentile(d, 25)), "p75": float(np.percentile(d, 75)),
                  "share_over_100": float(np.mean(d > 100)), "share_over_300": float(np.mean(d > 300)), "share_over_500": float(np.mean(d > 500))}
        print(T, res[T], flush=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "diag.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


ACCOUNT, BUDGET, TMF_PV = 150_000.0, 0.15, 10.0
SEED = 20261127


def stats_full(tr):
    st_ = stats(tr)
    if st_.get("n", 0) < 2:
        return st_
    pts = np.array([t["net"] for t in tr])
    cur = mx = 0
    for v in pts:
        cur = cur + 1 if v <= 0 else 0
        mx = max(mx, cur)
    by_year = {}
    for t in tr:
        by_year.setdefault(t["year"], []).append(t["net_pct"])
    risk90 = float(np.percentile([t["risk_pts"] for t in tr], 90))
    gapmax = float(max(t["gap_pts"] for t in tr))
    st_.update({"mean_pts": float(pts.mean()), "median_pts": float(np.median(pts)), "worst_pts": float(pts.min()),
                "worst_gap_pts": gapmax, "max_losing_streak": mx,
                "avg_win_pts": float(pts[pts > 0].mean()) if (pts > 0).any() else None,
                "avg_loss_pts": float(pts[pts <= 0].mean()) if (pts <= 0).any() else None,
                "mean_pts_slip10": float(np.mean([t["net_slip10"] for t in tr])), "mean_pts_slip20": float(np.mean([t["net_slip20"] for t in tr])),
                "mean_pts_MXF": float(np.mean([t["net_MXF"] for t in tr])), "mean_pts_TMF": float(np.mean([t["net_TMF"] for t in tr])),
                "risk_p90_pts": risk90, "tmf_contracts": int((ACCOUNT * BUDGET) // ((risk90 + gapmax) * TMF_PV)),
                "kinds": {k_: float(np.mean([t["kind"] == k_ for t in tr])) for k_ in ("target", "stop", "time")},
                "by_year": {y: {"n": len(v), "mean_pct": float(np.mean(v))} for y, v in sorted(by_year.items())},
                "by_session": {"day": {"n": sum(t["sess"] == 0 for t in tr), "mean_pts": float(np.mean([t["net"] for t in tr if t["sess"] == 0])) if any(t["sess"] == 0 for t in tr) else None},
                               "night": {"n": sum(t["sess"] == 1 for t in tr), "mean_pts": float(np.mean([t["net"] for t in tr if t["sess"] == 1])) if any(t["sess"] == 1 for t in tr) else None}}})
    return st_


def placebo_near(m, tr, s60, T, reps=2000):
    """同年度、同一小時、同時段隨機一分鐘收盤買；停損 1.5B、停利 R×1.5B（B 用那一分鐘的 σ60 與價格）；成本相同。"""
    if len(tr) < 2:
        return None
    rng = np.random.default_rng(SEED)
    n = len(m["C"])
    hour = ((m["ts"] - m["ts"].astype("datetime64[D]")).astype(int) // 60)
    cap = VM.CAP_BARS * T
    groups = {}
    draws = np.full((reps, len(tr)), np.nan)
    for jj, t in enumerate(tr):
        key = (t["year"], t["hour"], t["sess"])
        if key not in groups:
            groups[key] = np.flatnonzero((m["years"] == key[0]) & (hour == key[1]) & (m["sess"] == key[2]) & np.isfinite(s60) & (np.arange(n) < n - 2))
        g = groups[key]
        if not len(g):
            continue
        for i, e in enumerate(g[rng.integers(0, len(g), size=reps)]):
            e = int(e)
            P = m["C"][e]
            B = t["m"] * s60[e] * P
            stop, tgt = P - 1.5 * B, P + t["R"] * 1.5 * B
            r_ = bracket(m, e, P, stop, tgt, cap)
            if r_ is None:
                continue
            x, px, kind = r_
            Praw = m["Craw"][e]
            scale = Praw / P
            gross = (px - P) * scale
            rolls = int(m["csr"][x] - m["csr"][e])
            cost = (cost_pts("TXF", Praw, Praw + gross) - (5.0 if kind == "target" else 0.0)) * (1 + rolls)
            draws[i, jj] = (gross - cost) / Praw * 100
    pm = np.nanmean(draws, axis=1)
    mu = float(np.mean([t["net_pct"] for t in tr]))
    return {"share_below": float(np.mean(pm < mu)), "placebo_mean_pct": float(np.mean(pm)), "placebo_p95_pct": float(np.percentile(pm, 95))}


def verdict_near(st_, pl, is_is):
    if st_.get("n", 0) < 2:
        return {"result": "不通過" if is_is else "僅列觀察", "n": st_.get("n", 0)}
    yrs = st_.get("by_year", {})
    pos = sum(1 for v in yrs.values() if v["mean_pct"] > 0)
    share = pl["share_below"] if pl else 0.0
    pay = st_.get("payoff") or 0.0
    near = st_["median_entry_above_low_today"] <= 100.0
    if is_is:
        c = {"筆數 ≥ 30": st_["n"] >= 30, "平均 > 0": st_["mean_pct"] > 0, "t ≥ 3.0": (st_.get("t") or 0) >= 3.0,
             "比隨機進場 95% 好": share >= 0.95, "至少 4 年為正": pos >= 4, "實際盈虧比 ≥ 1.5": pay >= 1.5, "離最低點中位數 ≤ 100 點": near}
    else:
        if st_["n"] < 15:
            return {"result": "僅列觀察", "n": st_["n"]}
        c = {"平均 > 0": st_["mean_pct"] > 0, "t ≥ 1.65": (st_.get("t") or 0) >= 1.65, "比隨機進場 90% 好": share >= 0.90,
             "至少 2 年為正": pos >= 2, "實際盈虧比 ≥ 1.5": pay >= 1.5, "離最低點中位數 ≤ 100 點": near}
    out = dict(c)
    out["result"] = "通過" if all(c.values()) else "不通過"
    out["years_pos"] = pos
    if not is_is:
        out["參考：t ≥ 2.39"] = (st_.get("t") or 0) >= 2.39
    return out


def run_test(src: Path, out: Path, criteria: Path, lock: Path):
    from plunge_backtest import plateau_pick, check_lock
    lock_info = check_lock(criteria, lock)
    m = VM.load_min(src, "test")
    s60 = sigma60_per_min(m)
    day = m["ts"].astype("datetime64[D]")
    pin = {"IS": (day >= np.datetime64("2018-01-01")) & (day <= np.datetime64("2023-12-31")),
           "OOS": (day >= np.datetime64("2024-01-01")) & (day <= np.datetime64("2026-11-25"))}
    res = {"lock": lock_info, "data": {"first": str(m["ts"][0]), "last": str(m["ts"][-1]), "n_min": int(len(m["C"]))}, "tf": {}}
    out.mkdir(parents=True, exist_ok=True)
    sel_all = []
    for T in TFS:
        core = VM.tf_core(m, T)
        cells, grid = {}, {}
        for k in GRID["k"]:
            for mm in GRID["m"]:
                for R in GRID["R"]:
                    st_ = stats(run(m, T, k, mm, R, core, s60, period=pin["IS"]))
                    cells[(k, mm, R)] = {"n": st_.get("n", 0), "t": st_.get("t") if st_.get("t") is not None else float("nan")}
                    grid[f"k{k:g}_m{mm:g}_R{R:g}"] = {kk: st_.get(kk) for kk in ("n", "mean_pct", "t", "mean_pts_today", "win", "breakeven_win", "payoff", "timing_edge", "median_entry_above_low_today")}
        best, score = plateau_pick(cells, GRID)
        k, mm, R = best
        r_tf = {"selected": {"k": k, "m": mm, "R": R}, "grid_IS": grid,
                "plateau_score": {f"k{c[0]:g}_m{c[1]:g}_R{c[2]:g}": v for c, v in score.items()}}
        for per in ("IS", "OOS"):
            tr = run(m, T, k, mm, R, core, s60, period=pin[per])
            st_ = stats_full(tr)
            pl = placebo_near(m, tr, s60, T)
            st_["placebo"] = pl
            st_["verdict"] = verdict_near(st_, pl, per == "IS")
            r_tf[per] = st_
            for t in tr:
                t["tf"], t["period"] = T, per
            sel_all += tr
            import pandas as _pd
            _pd.DataFrame(tr).to_csv(out / f"trades_T{T}_{per}.csv", index=False, encoding="utf-8-sig")
        res["tf"][T] = r_tf
        s1, s2 = r_tf["IS"], r_tf["OOS"]
        print(f"T{T} sel {r_tf['selected']} | IS n {s1.get('n')} mean% {s1.get('mean_pct', float('nan')):.3f} t {s1.get('t') or 0:.2f} pay {s1.get('payoff')} near {s1.get('median_entry_above_low_today', float('nan')):.0f} pl {s1.get('placebo')} -> {s1['verdict']['result']}"
              f" || OOS n {s2.get('n')} mean% {s2.get('mean_pct', float('nan')):.3f} t {s2.get('t') or 0:.2f} pay {s2.get('payoff')} near {s2.get('median_entry_above_low_today', float('nan')):.0f} pl {s2.get('placebo')} -> {s2['verdict']['result']}", flush=True)
    res["overlap"] = {}
    for name, csvp in (("L3", Path("reports/L3_trades.csv")), ("L2", Path("reports/L2_trades.csv"))):
        res["overlap"][name] = {str(T): VR.l3_overlap([t for t in sel_all if t["tf"] == T], csvp) for T in TFS}
    (out / "test.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("overlap", json.dumps(res["overlap"], ensure_ascii=False, default=str)[:1500])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["diag", "pre", "test"])
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--criteria")
    ap.add_argument("--lock")
    a = ap.parse_args()
    if a.mode == "test":
        if not a.criteria or not a.lock:
            raise SystemExit("test 模式要 --criteria 和 --lock")
        run_test(Path(a.src), Path(a.out), Path(a.criteria), Path(a.lock))
    else:
        (run_diag if a.mode == "diag" else run_pre)(Path(a.src), Path(a.out))


if __name__ == "__main__":
    main()
