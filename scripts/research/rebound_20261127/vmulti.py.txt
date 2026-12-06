"""多週期版：3K、5K、10K、15K、30K、60K 各測一次；所有定義用「根數」對應到各週期。

每個週期 T（分鐘）都一樣的定義（根數固定，時間跟著 T 縮放）：
  K 棒：日盤、夜盤各自切 T 分鐘，不跨時段
  σ_T：前 20 個交易日的 T 分 K 對數報酬標準差（不含當根）
  急殺：最近 4 根跌 ≥ k × σ_T × √4（k ＝ 2、3）；事件間隔 ≥ 4 根
  從高點直接殺：最近 95 根的最高價出現在 8 根以內
  進場（反轉確認，和 L2 順勢放空相反）：急殺後 4 根內第一根收紅的 K 棒收完，下一分鐘收盤買
  停損（先控制虧損）：急殺最低點（急殺 4 根到確認那根的最低價）再往下 b × Y（Y＝急殺門檻幅度，b ＝ 0.1、0.25、0.5）
  停利：進場 ＋ R × 停損距離（R ＝ 1.5、2、3），限價
  保險出場：57 根 T 分 K（60K＝3 個交易日）都沒碰到 → 收盤出場
  1 分 K 判斷先碰哪一個；同一分鐘都碰到算停損；跳空用開盤價
模式：
  diag：2017-05 起的診斷（只描述，不算策略報酬）
        (1) 各週期急殺門檻換成 % 與點數；(2) 60K 延遲：低點是不是在急殺那根就出現、進場前已經彈了多少；
        (3) 和 L2 暴跌腿（60 分 K：距 20 根高點跌 ≥ 3%、長黑 ≥ 1 ATR、ATR ≥ 0.6%）的重疊
  pre ：2000–2017 日盤，各週期 18 組（第 3 步性質檢查）
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vmulti.py diag .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vmulti_out
  python -I -X utf8 scripts/research/rebound_20261127/vmulti.py pre  .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vmulti_out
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
from step4_backtest import cost_pts  # noqa: E402

TFS = (3, 5, 10, 15, 30, 60)
GRID = {"k": [2.0, 3.0], "b": [0.1, 0.25, 0.5], "R": [1.5, 2.0, 3.0]}
N_PL, M_HI, F_HI, CAP_BARS, CONF_BARS = 4, 95, 8, 57, 4
MIN_HI_WIN = 24                    # 前置資料：同一合約內至少 24 根才定義高點
P_NOW = 37854.0


def bars_T(ts64, O, H, L, C, Craw, sess, sidx, T):
    sh = np.where(sess == 1, ts64 - np.timedelta64(6, "h"), ts64)
    day = sh.astype("datetime64[D]").astype(np.int64)
    nday = -(-300 // T)
    slot = np.where(sess == 0, (sidx - 1) // T, nday + (sidx - 1) // T)
    key = day * 10000 + slot
    if np.any(np.diff(key) < 0):
        raise SystemExit("K 棒順序錯誤")
    st = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    en = np.r_[st[1:] - 1, len(key) - 1]
    return {"i0": st, "i1": en, "O": O[st], "H": np.maximum.reduceat(H, st), "L": np.minimum.reduceat(L, st), "C": C[en],
            "Craw": Craw[en], "sess": sess[st], "day": day[st], "ts": ts64[st]}


def load_min(src, mode):
    if mode == "pre":
        ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2000, 1, 1), dt.date(2017, 12, 31), day_only=True)
        Craw = C.copy()
    else:
        ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
        Craw = C.copy()
        O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    ts64 = np.array(ts, dtype="datetime64[m]")
    days_day = sorted({t.date() for t, s in zip(ts, sess) if s == 0})
    from step4_backtest import settlement_days
    settle = settlement_days(days_day)
    roll = np.zeros(len(C), int)
    dayint = np.where(sess == 1, ts64 - np.timedelta64(6, "h"), ts64).astype("datetime64[D]").astype(np.int64)
    for s in settle:
        di = np.datetime64(s, "D").astype(np.int64)
        idx = np.flatnonzero((dayint == di) & (sess == 1)) if mode == "test" else np.flatnonzero((dayint > di) & (sess == 0))
        if len(idx):
            roll[idx[0]] = 1
    return {"ts": ts64, "O": O, "H": H, "L": L, "C": C, "Craw": Craw, "sess": sess, "sidx": sidx, "csr": np.cumsum(roll),
            "years": ts64.astype("datetime64[Y]").astype(int) + 1970, "mode": mode}


def tf_core(m, T):
    b = bars_T(m["ts"], m["O"], m["H"], m["L"], m["C"], m["Craw"], m["sess"], m["sidx"], T)
    bpd = -(-300 // T) + (0 if m["mode"] == "pre" else -(-840 // T))
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    csr_b = m["csr"][b["i1"]]
    if m["mode"] == "pre":
        r[np.r_[False, np.diff(csr_b) > 0]] = np.nan          # 換月那根的報酬不算
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z = np.full(len(lc), np.nan)
    z[N_PL:] = (lc[N_PL:] - lc[:-N_PL]) / (sig[N_PL:] * math.sqrt(N_PL))
    if m["mode"] == "pre":
        # 前置資料沒有調整換月：急殺的 4 根跨換月就不算；高點只在同一個合約內比（合約開頭不足 24 根不算）
        bad4 = np.zeros(len(lc), bool)
        bad4[N_PL:] = csr_b[N_PL:] != csr_b[:-N_PL]
        z[bad4] = np.nan
        T_hi = np.full(len(lc), np.nan)
        for t in np.flatnonzero(np.nan_to_num(z, nan=0.0) <= -min(GRID["k"])):
            c0 = int(np.searchsorted(csr_b, csr_b[t], side="left"))
            s0 = max(t - M_HI + 1, c0)
            if t - s0 + 1 < MIN_HI_WIN:
                continue
            T_hi[t] = float(np.argmax(b["H"][s0:t + 1][::-1]))
    else:
        T_hi = VR.bars_since_high(b["H"], M_HI)
    return b, sig, z, T_hi, bpd


def bracket_min(m, e, stop, tgt, cap):
    O, H, L, C = m["O"], m["H"], m["L"], m["C"]
    a, zz = e + 1, min(e + 1 + cap, len(C))
    if a >= zz:
        return None
    hs = L[a:zz] <= stop
    ht = H[a:zz] >= tgt
    js = int(np.argmax(hs)) if hs.any() else 10 ** 9
    jt = int(np.argmax(ht)) if ht.any() else 10 ** 9
    if js == 10 ** 9 and jt == 10 ** 9:
        return zz - 1, C[zz - 1], "time"
    if js <= jt:
        j = a + js
        return j, min(stop, O[j]), "stop"
    j = a + jt
    return j, max(tgt, O[j]), "target"


def run_tf(m, T, k, bb, R, core=None, period=None):
    b, sig, z, T_hi, bpd = core
    ev = VR.events(z, k)
    ev = ev[np.isfinite(T_hi[ev]) & (T_hi[ev] <= F_HI)]
    cap = CAP_BARS * T
    out, busy = [], -1
    nb = len(b["C"])
    for t in ev:
        ups = [u for u in range(t + 1, min(t + 1 + CONF_BARS, nb)) if b["C"][u] > b["O"][u]]
        if not ups:
            continue
        u = ups[0]
        e = b["i1"][u] + 1
        if e <= busy or e >= len(m["C"]):
            continue
        if period is not None and not period[e]:
            continue
        Y = 1 - math.exp(-k * sig[t] * math.sqrt(N_PL))
        low = b["L"][max(0, t - N_PL + 1):u + 1].min()
        P = m["C"][e]
        stop = low * (1 - bb * Y)
        S = 1 - stop / P
        if S <= 0:
            continue
        tgt = P * (1 + R * S)
        r_ = bracket_min(m, e, stop, tgt, cap)
        if r_ is None:
            continue
        x, px, kind = r_
        rolls = int(m["csr"][x] - m["csr"][e])
        if m["mode"] == "pre" and rolls:
            busy = x
            continue
        Praw = m["Craw"][e]
        ret = px / P - 1
        xraw = Praw * (1 + ret)
        cost = cost_pts("TXF", Praw, xraw) - (5.0 if kind == "target" else 0.0)      # 停利限價單出場不計滑價
        cost *= (1 + rolls)
        gross = ret * Praw
        out.append({"year": int(m["years"][e]), "kind": kind, "net": float(gross - cost), "net_pct": float((gross - cost) / Praw * 100),
                    "S_pts": float(S * Praw), "cost": float(cost), "R": R, "hold_min": int(x - e), "entry_time": str(m["ts"][e]),
                    "exit_time": str(m["ts"][x]), "sess": int(m["sess"][e])})
        busy = x
    return out


def tstats(tr):
    if len(tr) < 2:
        return {"n": len(tr)}
    r = np.array([t["net_pct"] for t in tr])
    pts = np.array([t["net"] for t in tr])
    S = np.array([t["S_pts"] for t in tr])
    c = np.array([t["cost"] for t in tr])
    R = tr[0]["R"]
    nt = sum(t["kind"] == "target" for t in tr)
    ns = sum(t["kind"] == "stop" for t in tr)
    p0 = 1 / (1 + R)
    pr = nt / (nt + ns) if nt + ns else float("nan")
    wins, loss = pts[pts > 0], pts[pts <= 0]
    return {"n": int(len(r)), "mean_pct": float(r.mean()), "t": float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))) if r.std() > 0 else None,
            "mean_pts_today": float(r.mean() / 100 * P_NOW), "win": float((pts > 0).mean()),
            "breakeven_win": float(np.mean((1 + c / S) / (1 + R))),
            "payoff": float(wins.mean() / -loss.mean()) if len(wins) and len(loss) and loss.mean() < 0 else None,
            "p_target_first": float(pr), "p_rw": float(p0), "timing_edge": float(pr - p0),
            "timing_z": float((pr - p0) / math.sqrt(p0 * (1 - p0) / (nt + ns))) if nt + ns else None,
            "time_share": float(np.mean([t["kind"] == "time" for t in tr])), "median_S_pts": float(np.median(S)),
            "cost_over_S": float(np.median(c / S)), "median_hold_min": float(np.median([t["hold_min"] for t in tr]))}


def run_pre(src: Path, out: Path):
    m = load_min(src, "pre")
    if m["years"][-1] >= 2018:
        raise SystemExit("讀到 2018 年資料")
    res = {}
    for T in TFS:
        core = tf_core(m, T)
        for k in GRID["k"]:
            for bb in GRID["b"]:
                for R in GRID["R"]:
                    res[f"T{T}_k{k:g}_b{bb:g}_R{R:g}"] = tstats(run_tf(m, T, k, bb, R, core=core))
        print("T", T, "done")
    out.mkdir(parents=True, exist_ok=True)
    (out / "pre.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for key, s in res.items():
        if s.get("n", 0) >= 2:
            print(key, "n", s["n"], "mean%% %.3f t %.2f win %.2f be %.2f edge %+.2f (z %.2f) time %.2f S %.0f c/S %.2f" % (
                s["mean_pct"], s["t"] or 0, s["win"], s["breakeven_win"], s["timing_edge"], s["timing_z"] or 0, s["time_share"],
                s["median_S_pts"], s["cost_over_S"]))


def l2_crash_cond(b):
    """L2 暴跌腿（不含週線條件，所以是上限）：ATR21 ÷ 收盤 ≥ 0.6%、距 20 根最高價跌 ≥ 3%、開 − 收 ≥ 1 × ATR21。"""
    H, L, C, O = b["H"], b["L"], b["C"], b["O"]
    pc = np.r_[np.nan, C[:-1]]
    tr = np.nanmax(np.c_[H - L, np.abs(H - pc), np.abs(L - pc)], axis=1)
    atr = pd.Series(tr).rolling(21, min_periods=21).mean().values
    hh = pd.Series(H).rolling(20, min_periods=20).max().values
    return (atr / C * 100 >= 0.6) & ((1 - C / hh) * 100 >= 3.0) & ((O - C) >= atr)


def run_diag(src: Path, out: Path):
    m = load_min(src, "test")
    res = {"thresholds": {}, "latency_60K": {}, "l2_overlap_60K": {}}
    years = m["years"]
    for T in (1,) + TFS:
        b = bars_T(m["ts"], m["O"], m["H"], m["L"], m["C"], m["Craw"], m["sess"], m["sidx"], T)
        bpd = -(-300 // T) + -(-840 // T)
        lc = np.log(b["C"])
        r = np.r_[np.nan, np.diff(lc)]
        sig = pd.Series(r).rolling(20 * bpd, min_periods=10 * bpd).std().shift(1).values
        by = b["ts"].astype("datetime64[Y]").astype(int) + 1970
        row = {}
        for lab, (a, z) in {"2018_2023": (2018, 2023), "2024_2026": (2024, 2026), "2026": (2026, 2026)}.items():
            sel = (by >= a) & (by <= z) & np.isfinite(sig)
            s_med = float(np.median(sig[sel]))
            px = float(np.median(b["Craw"][sel]))
            row[lab] = {"sigma_pct": s_med * 100, "price_median": px,
                        "k2_pct": (1 - math.exp(-2 * s_med * 2)) * 100, "k3_pct": (1 - math.exp(-3 * s_med * 2)) * 100,
                        "k2_pts_then": (1 - math.exp(-2 * s_med * 2)) * px, "k3_pts_then": (1 - math.exp(-3 * s_med * 2)) * px,
                        "k2_pts_today": (1 - math.exp(-2 * s_med * 2)) * P_NOW, "bar_move_pts_today": s_med * P_NOW,
                        "cost_share_of_bar_today": 11.834 / (s_med * P_NOW)}
        res["thresholds"][T] = row
    # 60K 延遲與 L2 重疊
    core = tf_core(m, 60)
    b, sig, z, T_hi, bpd = core
    ev = VR.events(z, 2.0)
    ev = ev[np.isfinite(T_hi[ev]) & (T_hi[ev] <= F_HI) & (b["ts"][ev] >= np.datetime64("2018-01-01"))]
    nb = len(b["C"])
    rows = []
    for t in ev:
        if t + 9 >= nb:
            continue
        i0, i1 = b["i0"][t], b["i1"][t]
        seg = m["L"][i0:i1 + 1]
        jlow = int(np.argmin(seg))
        low_bar = float(seg[jlow])
        later_low = float(b["L"][t + 1:t + 9].min())
        e0 = b["i1"][t] + 1
        ups = [u for u in range(t + 1, min(t + 5, nb)) if b["C"][u] > b["O"][u]]
        e1 = b["i1"][ups[0]] + 1 if ups else None
        drop = float(b["H"][max(0, t - 3):t + 1].max() - low_bar)
        rows.append({"low_minute_in_bar": jlow, "bottom_in_event_bar": later_low > low_bar,
                     "rebound_before_E0_pct_of_drop": (m["C"][e0] - low_bar) / drop if drop > 0 else np.nan,
                     "rebound_before_E1_pct_of_drop": (m["C"][e1] - low_bar) / drop if (e1 is not None and drop > 0) else np.nan,
                     "rebound_before_E0_pts": (m["C"][e0] / low_bar - 1) * m["Craw"][e0]})
    df = pd.DataFrame(rows)
    res["latency_60K"] = {"n_events": int(len(df)), "share_bottom_in_event_bar": float(df.bottom_in_event_bar.mean()),
                          "share_low_in_first_15min": float((df.low_minute_in_bar < 15).mean()),
                          "median_low_minute": float(df.low_minute_in_bar.median()),
                          "median_rebound_before_E0_pct_of_drop": float(df.rebound_before_E0_pct_of_drop.median()),
                          "median_rebound_before_E1_pct_of_drop": float(df.rebound_before_E1_pct_of_drop.median()),
                          "median_rebound_before_E0_pts": float(df.rebound_before_E0_pts.median())}
    l2 = l2_crash_cond(b)
    near = np.array([l2[max(0, t - 3):t + 1].any() for t in ev])
    l2_idx = np.flatnonzero(l2 & (b["ts"] >= np.datetime64("2018-01-01")))
    ours = set()
    for t in ev:
        ours.update(range(t - 3, t + 1))
    res["l2_overlap_60K"] = {"our_fresh_events": int(len(ev)), "share_with_L2_crash_cond_in_window": float(near.mean()) if len(ev) else None,
                             "l2_crash_bars": int(len(l2_idx)), "share_L2_crash_bars_in_our_windows": float(np.mean([i in ours for i in l2_idx])) if len(l2_idx) else None}
    out.mkdir(parents=True, exist_ok=True)
    (out / "diag.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for T, row in res["thresholds"].items():
        print("T", T, {lab: {kk: round(v, 3) for kk, v in x.items()} for lab, x in row.items()})
    print("latency", res["latency_60K"])
    print("L2", res["l2_overlap_60K"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["diag", "pre"])
    ap.add_argument("src")
    ap.add_argument("out")
    a = ap.parse_args()
    if a.mode == "diag":
        run_diag(Path(a.src), Path(a.out))
    else:
        run_pre(Path(a.src), Path(a.out))


if __name__ == "__main__":
    main()
