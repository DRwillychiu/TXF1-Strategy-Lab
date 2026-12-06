"""「下殺快、又很會反彈」的盤面（V 盤）：60 分 K 急殺事件 ＋ 兩個即時燈號。

定義（全部只用當下已經知道的資料）：
  60 分 K：日盤 08:46–13:45 切 5 根、夜盤 15:01–05:00 切 14 根，不跨時段
  σ：前 20 個交易日的 60 分 K 對數報酬標準差（不含當根）
  急殺：最近 4 根的對數報酬 ÷（σ × 2）≤ −k；事件之間至少隔 4 根
  結果：事件那根收盤之後第 8 根收盤的對數報酬 ÷（σ × √8）（1 ＝ 一個正常 8 小時的波動）
  主規則「從高點直接殺下來」：事件那根距離過去 5 個交易日最高點 ≤ 8 根（pre：25 根視窗；test：95 根視窗）
  很會反彈燈（次要）：最近 20 次 k＝2 急殺（結果已經揭曉的）平均結果 > 0 → 亮
  下殺快燈（只在 test 模式）：最近 7 段 3% 下殺（低點已確認的）花的時間中位數
                              < 到當下為止全部 3% 下殺花的時間中位數 → 亮（至少要有 14 段）
模式：
  pre ：第 3 步性質檢查。只讀 2000–2017 的日盤（讀到第一筆 2018 年資料就停）；
        換月不調整，所以回看 4 根或往後 h 根跨過換月的事件都不算
  test：第 4 步。先核對寫死的通過標準（SHA-256），再跑樣本內 2018–2023（挑參數）、樣本外 2024–2026
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vregime.py pre .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vregime_out
  python -I -X utf8 scripts/research/rebound_20261127/vregime.py test .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vregime_out ^
      --criteria docs/research/rebound_20261127/VREGIME_STEP4_criteria_LOCKED_<時間>.md --lock docs/research/rebound_20261127/vregime_out/criteria_lock.json
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step4_backtest import settlement_days, cost_pts  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402
from plunge_backtest import plateau_pick, summary, verdict, check_lock  # noqa: E402

P_NOW = 37854.0
SEED = 20261127
N_LIGHT, K_LIGHT, H_LIGHT = 20, 2.0, 8
SPEED_THETA, SPEED_LAST, SPEED_MIN = 0.03, 7, 14
FRESH_BARS = 8                     # 事件距離 5 天最高點 ≤ 8 根 ＝ 從高點直接殺下來（整段下殺快）
GRID = {"k": [2.0, 2.5, 3.0], "entry": ["E0", "E1"], "h": [4, 8]}
PERIODS = {"IS": (dt.date(2018, 1, 1), dt.date(2023, 12, 31)), "OOS": (dt.date(2024, 1, 1), dt.date(2026, 11, 25))}


# ------------------------------------------------------------------ 資料
def load(path: Path, start: dt.date, end: dt.date, day_only: bool):
    ts, O, H, L, C, V, sess, sidx = [], [], [], [], [], [], [], []
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            y, m, d_ = (int(x) for x in p[0].split("/"))
            d = dt.date(y, m, d_)
            if d < start:
                continue
            if d > end:
                break
            hh, mm = int(p[1][0:2]), int(p[1][3:5])
            hhmm = hh * 100 + mm
            if 846 <= hhmm <= 1345:
                s, k = 0, hh * 60 + mm - 525
            elif hhmm >= 1501:
                s, k = 1, hh * 60 + mm - 900
            elif hhmm <= 500:
                s, k = 1, 540 + hh * 60 + mm
            else:
                continue
            if day_only and s == 1:
                continue
            ts.append(dt.datetime(y, m, d_, hh, mm))
            O.append(float(p[2])); H.append(float(p[3])); L.append(float(p[4])); C.append(float(p[5]))
            V.append(float(p[8])); sess.append(s); sidx.append(k)
    a = lambda x: np.asarray(x, float)
    return ts, a(O), a(H), a(L), a(C), a(V), np.asarray(sess), np.asarray(sidx)


def bars60(ts, O, H, L, C, Craw, V, sess, sidx):
    t64 = np.array(ts, dtype="datetime64[m]")
    sh = np.where(sess == 1, t64 - np.timedelta64(6, "h"), t64)
    day = sh.astype("datetime64[D]").astype(np.int64)
    slot = np.where(sess == 0, (sidx - 1) // 60, 5 + (sidx - 1) // 60)
    key = day * 100 + slot
    if np.any(np.diff(key) < 0):
        raise SystemExit("K 棒順序錯誤")
    st = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    en = np.r_[st[1:] - 1, len(key) - 1]
    return {"i0": st, "i1": en, "ts": t64[st], "tend": t64[en], "O": O[st], "H": np.maximum.reduceat(H, st),
            "L": np.minimum.reduceat(L, st), "C": C[en], "C1": C[st], "Craw": Craw[en], "C1raw": Craw[st],
            "V": np.add.reduceat(V, st), "sess": sess[st], "slot": slot[st], "day": day[st]}


def roll_bars(b, ts_dates_day, mode):
    """換月那根：test＝結算日夜盤第一根；pre＝結算日的下一個交易日日盤第一根。"""
    settle = settlement_days(ts_dates_day)
    flag = np.zeros(len(b["C"]), int)
    for s in settle:
        di = np.datetime64(s, "D").astype(np.int64)
        if mode == "test":
            idx = np.flatnonzero((b["day"] == di) & (b["sess"] == 1))
        else:
            idx = np.flatnonzero((b["day"] > di) & (b["sess"] == 0))
        if len(idx):
            flag[idx[0]] = 1
    return flag


# ------------------------------------------------------------------ 指標
def core(b, mode, bars_per_day):
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    cs_roll = np.cumsum(b["roll"])
    if mode == "pre":
        r[b["roll"] == 1] = np.nan
    W = 20 * bars_per_day
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    n = len(lc)
    z4 = np.full(n, np.nan)
    z4[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    if mode == "pre":
        bad = np.zeros(n, bool)
        bad[4:] = (cs_roll[4:] - cs_roll[:-4]) > 0
        z4[bad] = np.nan
    return lc, sig, z4, cs_roll


def fwd(lc, cs_roll, mode, e, h):
    e = np.asarray(e, int)
    out = np.full(len(e), np.nan)
    ok = e + h < len(lc)
    out[ok] = lc[e[ok] + h] - lc[e[ok]]
    if mode == "pre":
        span = np.zeros(len(e), bool)
        span[ok] = (cs_roll[e[ok] + h] - cs_roll[e[ok]]) > 0
        out[span] = np.nan
    return out


def events(z4, k, gap=4):
    ev, last = [], -10 ** 9
    for t in np.flatnonzero(np.nan_to_num(z4, nan=0.0) <= -k):
        if t - last >= gap:
            ev.append(t)
            last = t
    return np.array(ev, int)


def light_series(n, E, yn, N=N_LIGHT, H=H_LIGHT):
    ok = np.isfinite(yn)
    E, yn = E[ok], yn[ok]
    known = E + H
    cs = np.r_[0.0, np.cumsum(yn)]
    j = np.searchsorted(known, np.arange(n), side="right")
    m = np.full(n, np.nan)
    g = j >= N
    m[g] = (cs[j[g]] - cs[j[g] - N]) / N
    return m


def speed_light(b, H1, L1):
    """下殺快燈：zigzag 3%（1 分 K、換月已調整），低點在價格從低點漲 3% 的那一分鐘才算確認。"""
    piv = PH.zigzag(H1, L1, SPEED_THETA)
    legs = []
    for a in range(1, len(piv)):
        (iH, pH, tH), (iL, pL, tL) = piv[a - 1], piv[a]
        if tH != "H" or tL != "L":
            continue
        thr = pL * (1 + SPEED_THETA)
        hit = np.flatnonzero(H1[iL + 1:] >= thr)
        if not len(hit):
            continue
        legs.append((iL + 1 + hit[0], (iL - iH) / 60.0))
    conf = np.array([x[0] for x in legs], int)
    dur = np.array([x[1] for x in legs], float)
    cnt = np.searchsorted(conf, b["i1"], side="right")
    state = np.full(len(cnt), np.nan)
    cache = {}
    for i, c in enumerate(cnt):
        if c < SPEED_MIN:
            continue
        if c not in cache:
            cache[c] = float(np.median(dur[c - SPEED_LAST:c]) < np.median(dur[:c]))
        state[i] = cache[c]
    return state, {"n_legs": len(legs), "median_hours_all": float(np.median(dur)) if len(dur) else None}


# ------------------------------------------------------------------ 統計
def nw_slope(y, x, lag):
    X = np.c_[np.ones(len(x)), x]
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ beta
    n = len(y)
    Xe = X * e[:, None]
    S = Xe.T @ Xe / n
    for L in range(1, lag + 1):
        G = Xe[L:].T @ Xe[:-L] / n
        S += (1 - L / (lag + 1)) * (G + G.T)
    Q = np.linalg.inv(X.T @ X / n)
    se = np.sqrt(np.diag(Q @ S @ Q / n))
    return {"slope": float(beta[1]), "se": float(se[1]), "t": float(beta[1] / se[1]), "n": int(n)}


def mstat(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return {"n": int(len(x))}
    return {"n": int(len(x)), "mean": float(x.mean()), "t": float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))}


def welch(a, b_):
    a, b_ = np.asarray(a, float), np.asarray(b_, float)
    a, b_ = a[np.isfinite(a)], b_[np.isfinite(b_)]
    if len(a) < 2 or len(b_) < 2:
        return None
    d = a.mean() - b_.mean()
    return {"diff": float(d), "t": float(d / math.sqrt(a.var(ddof=1) / len(a) + b_.var(ddof=1) / len(b_)))}


def light_property(E, yn, m, sel):
    """E：k＝2 事件；yn：結果（標準化）；m：燈號值；sel：事件是否在這段期間。"""
    ok = sel & np.isfinite(yn) & np.isfinite(m[E])
    y, x = yn[ok], m[E][ok]
    out = {"n_events": int(ok.sum())}
    if ok.sum() < 30:
        return out
    out["reg_next_on_last20"] = nw_slope(y, x, 20)
    out["on"] = mstat(y[x > 0])
    out["off"] = mstat(y[x <= 0])
    out["on_minus_off"] = welch(y[x > 0], y[x <= 0])
    out["lag1_autocorr"] = float(np.corrcoef(y[1:], y[:-1])[0, 1])
    out["share_on"] = float(np.mean(x > 0))
    v_m, v_y = float(np.var(x)), float(np.var(y))
    out["signal_var_est"] = v_m - v_y / N_LIGHT
    out["noise_sd"] = math.sqrt(v_y)
    return out


# ------------------------------------------------------------------ pre 模式（第 3 步）
def run_pre(src: Path, out: Path):
    ts, O, H, L, C, V, sess, sidx = load(src, dt.date(2000, 1, 1), dt.date(2017, 12, 31), day_only=True)
    if ts[-1].year >= 2018:
        raise SystemExit("讀到 2018 年資料")
    b = bars60(ts, O, H, L, C, C, V, sess, sidx)
    b["roll"] = roll_bars(b, sorted({t.date() for t in ts}), "pre")
    lc, sig, z4, csr = core(b, "pre", 5)
    n = len(lc)
    years = b["ts"].astype("datetime64[Y]").astype(int) + 1970
    E2 = events(z4, K_LIGHT)
    y8n2 = fwd(lc, csr, "pre", E2, H_LIGHT) / (sig[E2] * math.sqrt(H_LIGHT))
    m = light_series(n, E2, y8n2)
    res = {"data": {"first": str(ts[0]), "last": str(ts[-1]), "n_bars60": n, "n_roll_bars": int(b["roll"].sum())}}
    allb = np.arange(n)
    for pname, (a, z) in {"2000_2017": (2000, 2017), "2000_2008": (2000, 2008), "2009_2017": (2009, 2017)}.items():
        selE2 = (years[E2] >= a) & (years[E2] <= z)
        res[f"light_{pname}"] = light_property(E2, y8n2, m, selE2)
        rows = {}
        for k in GRID["k"]:
            Ek = events(z4, k)
            Ek = Ek[(years[Ek] >= a) & (years[Ek] <= z)]
            for h in (1, 2, 4, 8):
                yk = fwd(lc, csr, "pre", Ek, h)
                ykn = yk / (sig[Ek] * math.sqrt(h))
                base_sel = allb[(years >= a) & (years <= z) & np.isfinite(sig)]
                yb = fwd(lc, csr, "pre", base_sel, h) / (sig[base_sel] * math.sqrt(h))
                base = float(np.nanmean(yb))
                lit = m[Ek]
                rows[f"k{k:g}_h{h}"] = {"all": mstat(ykn - base), "on": mstat((ykn - base)[lit > 0]),
                                        "off": mstat((ykn - base)[lit <= 0]),
                                        "pct_mean_all": float(np.nanmean(yk) * 100),
                                        "pts_today_all": float(np.nanmean(yk) * P_NOW),
                                        "pts_today_on": float(np.nanmean(yk[lit > 0]) * P_NOW) if np.any(lit > 0) else None,
                                        "pts_today_off": float(np.nanmean(yk[lit <= 0]) * P_NOW) if np.any(lit <= 0) else None}
        res[f"by_k_h_{pname}"] = rows
    # 下殺快（整段）：事件那根距離過去 5 天（25 根）最高點不超過 8 根 ＝「從高點直接殺下來」
    T_hi = bars_since_high(b["H"], 25)
    span_hi = np.zeros(n, bool)                            # 審查修正：25 根高點窗口跨換月（未調整價格）的事件不算
    span_hi[24:] = (csr[24:] - csr[:-24]) > 0
    res["n_events_k2_excluded_high_window_roll"] = int(span_hi[E2].sum())
    fr = {}
    for pname, (a, z) in {"2000_2017": (2000, 2017), "2000_2008": (2000, 2008), "2009_2017": (2009, 2017)}.items():
        for k in GRID["k"]:
            Ek = events(z4, k)
            Ek = Ek[(years[Ek] >= a) & (years[Ek] <= z)]
            for h in (4, 8):
                ykn = fwd(lc, csr, "pre", Ek, h) / (sig[Ek] * math.sqrt(h))
                ok_ = np.isfinite(T_hi[Ek]) & ~span_hi[Ek]
                f_ = ok_ & (T_hi[Ek] <= FRESH_BARS)
                o_ = ok_ & (T_hi[Ek] > FRESH_BARS)
                fr[f"{pname}_k{k:g}_h{h}"] = {"fresh": mstat(ykn[f_]), "older": mstat(ykn[o_]),
                                              "fresh_minus_older": welch(ykn[f_], ykn[o_])}
    res["fresh_split"] = fr
    ylit = years[np.isfinite(m)]
    res["light_share_on_by_year"] = {int(y): float(np.mean(m[(years == y) & np.isfinite(m)] > 0))
                                     for y in sorted(set(ylit.tolist()))}
    out.mkdir(parents=True, exist_ok=True)
    (out / "pre.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for pname in ("2000_2017", "2000_2008", "2009_2017"):
        lp = res[f"light_{pname}"]
        print(pname, "events", lp["n_events"], "reg", {k: round(v, 3) for k, v in lp.get("reg_next_on_last20", {}).items()},
              "on", lp.get("on"), "off", lp.get("off"), "diff", lp.get("on_minus_off"), "ac1", round(lp.get("lag1_autocorr", float("nan")), 3),
              "sigvar", round(lp.get("signal_var_est", float("nan")), 4))
        for key, v in res[f"by_k_h_{pname}"].items():
            print("  ", key, "all", v["all"], "on", v["on"], "off", v["off"], "pts_on/off", v["pts_today_on"], v["pts_today_off"])
    print("share on by year", {y: round(v, 2) for y, v in res["light_share_on_by_year"].items()})
    for key, v in res["fresh_split"].items():
        print("fresh", key, v)


def bars_since_high(H, w):
    """每根 K 棒：過去 w 根（含當根）最高點距今幾根。"""
    n = len(H)
    out = np.full(n, np.nan)
    if n >= w:
        win = np.lib.stride_tricks.sliding_window_view(H, w)
        out[w - 1:] = np.argmax(win[:, ::-1], axis=1)          # 反過來找第一個最大值＝最近一次的最高點
    return out


# ------------------------------------------------------------------ test 模式（第 4 步）
def simulate(b, ev, cond, entry, h, product="TXF", allow=None):
    C, O, C1, C1raw, Craw, Lb, Hb = b["C"], b["O"], b["C1"], b["C1raw"], b["Craw"], b["L"], b["H"]
    n = len(C)
    csr = np.cumsum(b["roll"])
    trades, busy = [], -1
    for t in ev:
        if not cond[t] or t < busy:                         # 持倉中的事件不做
            continue
        if entry == "E0":
            bi = t + 1
        else:
            ups = [u for u in range(t + 1, min(t + 5, n)) if C[u] > O[u]]
            if not ups:
                continue
            bi = ups[0] + 1
        x = bi + h - 1
        if x >= n or bi <= busy:
            continue
        if allow is not None and not allow(bi):
            continue
        rolls = int(csr[x] - csr[bi])
        gross = (C[x] / C1[bi] - 1) * C1raw[bi]
        cost = cost_pts(product, C1raw[bi], Craw[x]) * (1 + rolls)
        mae = (Lb[bi:x + 1].min() / C1[bi] - 1) * C1raw[bi]
        mfe = (Hb[bi:x + 1].max() / C1[bi] - 1) * C1raw[bi]
        tt = pd.Timestamp(b["ts"][bi]).to_pydatetime()
        trades.append({"event_bar": int(t), "entry_bar": int(bi), "exit_bar": int(x), "entry_time": tt.isoformat(),
                       "exit_time": pd.Timestamp(b["tend"][x]).to_pydatetime().isoformat(), "year": tt.year,
                       "slot": int(b["slot"][t]), "entry_raw": float(C1raw[bi]), "exit_raw": float(Craw[x]),
                       "gross": float(gross), "cost": float(cost), "rolls": rolls, "net": float(gross - cost),
                       "mae": float(mae), "mfe": float(mfe)})
        busy = x
    return trades


def in_period(b, name):
    a, z = PERIODS[name]
    d = b["ts"].astype("datetime64[D]")
    return (d >= np.datetime64(a)) & (d <= np.datetime64(z))


def placebo_share(b, trades, h, reps=2000, product="TXF"):
    if not trades:
        return None
    rng = np.random.default_rng(SEED)
    C, C1, C1raw, Craw = b["C"], b["C1"], b["C1raw"], b["Craw"]
    n = len(C)
    csr = np.cumsum(b["roll"])
    years = b["ts"].astype("datetime64[Y]").astype(int) + 1970
    cand_net = np.full(n, np.nan)
    idx = np.arange(n - h)
    x = idx + h - 1
    gross = (C[x] / C1[idx] - 1) * C1raw[idx]
    rolls = csr[x] - csr[idx]
    cost = np.array([cost_pts(product, e_, x_) for e_, x_ in zip(C1raw[idx], Craw[x])]) * (1 + rolls)
    cand_net[idx] = gross - cost
    groups = {}
    for tr in trades:
        key = (years[tr["entry_bar"]], b["slot"][tr["entry_bar"]])
        if key not in groups:
            g = np.flatnonzero((years == key[0]) & (b["slot"] == key[1]) & np.isfinite(cand_net))
            groups[key] = g
    draws = np.zeros((reps, len(trades)))
    for j, tr in enumerate(trades):
        g = groups[(years[tr["entry_bar"]], b["slot"][tr["entry_bar"]])]
        draws[:, j] = cand_net[g[rng.integers(0, len(g), size=reps)]]
    pm = draws.mean(axis=1)
    mean_ = float(np.mean([t["net"] for t in trades]))
    return {"share_below": float(np.mean(pm < mean_)), "placebo_mean": float(pm.mean()),
            "placebo_p95": float(np.percentile(pm, 95))}


def l3_overlap(trades, l3_csv: Path):
    if not l3_csv.exists() or not trades:
        return None
    iv = []
    with l3_csv.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            a = dt.datetime.strptime(r["進場日期"] + r["進場時間"], "%Y-%m-%d%H%M")
            z = dt.datetime.strptime(r["出場日期"] + r["出場時間"], "%Y-%m-%d%H%M")
            iv.append((a, z, float(r["點數"])))
    lo, hi = min(x[0] for x in iv), max(x[1] for x in iv)
    tr = [t for t in trades if lo <= dt.datetime.fromisoformat(t["entry_time"]) <= hi]
    ov = 0
    for t in tr:
        a, z = dt.datetime.fromisoformat(t["entry_time"]), dt.datetime.fromisoformat(t["exit_time"])
        if any(x[0] < z and a < x[1] for x in iv):
            ov += 1
    dv = {}
    for t in tr:
        d = t["exit_time"][:10]
        dv.setdefault(d, [0.0, 0.0])[0] += t["net"]
    for a, z, p in iv:
        d = z.date().isoformat()
        dv.setdefault(d, [0.0, 0.0])[1] += p
    arr = np.array(list(dv.values()))
    both = (arr[:, 0] != 0) & (arr[:, 1] != 0)
    return {"window": [lo.isoformat(), hi.isoformat()], "n_trades_in_window": len(tr), "n_overlap_with_L3_position": ov,
            "share_overlap": ov / len(tr) if tr else None, "n_days_both_active": int(both.sum()),
            "daily_pnl_corr_on_days_both_active": float(np.corrcoef(arr[both, 0], arr[both, 1])[0, 1]) if both.sum() > 5 else None}


def run_test(src: Path, out: Path, criteria: Path, lock: Path, l3_csv: Path):
    lock_info = check_lock(criteria, lock)
    ts, O, H, L, C, V, sess, sidx = load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    Craw = C.copy()
    Oa, Ha, La, Ca, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    b = bars60(ts, Oa, Ha, La, Ca, Craw, V, sess, sidx)
    b["roll"] = roll_bars(b, sorted({t.date() for t, s in zip(ts, sess) if s == 0}), "test")
    lc, sig, z4, csr = core(b, "test", 19)
    n = len(lc)
    E2 = events(z4, K_LIGHT)
    y8n2 = fwd(lc, csr, "test", E2, H_LIGHT) / (sig[E2] * math.sqrt(H_LIGHT))
    m = light_series(n, E2, y8n2)
    spd, spd_info = speed_light(b, Ha, La)
    res = {"lock": lock_info, "data": {"first": str(ts[0]), "last": str(ts[-1]), "n_bars60": n,
                                       "n_roll_bars": int(b["roll"].sum())}, "speed_light": spd_info}
    pin = {p: in_period(b, p) for p in PERIODS}
    pin["ALL"] = pin["IS"] | pin["OOS"]
    # 燈號性質（事件層級，沒有持倉限制）
    for p, sel in pin.items():
        res[f"light_property_{p}"] = light_property(E2, y8n2, m, sel[E2])
        okE = sel[E2] & np.isfinite(y8n2) & np.isfinite(spd[E2])
        res[f"speed_property_{p}"] = {"on": mstat(y8n2[okE & (spd[E2] == 1)]), "off": mstat(y8n2[okE & (spd[E2] == 0)]),
                                      "on_minus_off": welch(y8n2[okE & (spd[E2] == 1)], y8n2[okE & (spd[E2] == 0)])}
    years = b["ts"].astype("datetime64[Y]").astype(int) + 1970
    res["light_share_on_by_year"] = {int(y): float(np.mean(m[(years == y) & np.isfinite(m)] > 0)) for y in range(2018, 2027)}
    res["speed_share_on_by_year"] = {int(y): float(np.nanmean(spd[(years == y) & np.isfinite(spd)])) if np.any((years == y) & np.isfinite(spd)) else None
                                     for y in range(2018, 2027)}
    on = np.isfinite(m) & (m > 0)
    off = np.isfinite(m) & (m <= 0)
    T_hi = bars_since_high(b["H"], 95)                     # 過去 5 個交易日（95 根）最高點距今幾根
    fresh = np.isfinite(T_hi) & (T_hi <= FRESH_BARS)       # 主規則：從高點直接殺下來
    older = np.isfinite(T_hi) & (T_hi > FRESH_BARS)
    for p, sel in pin.items():                             # 事件層級：從高點直接殺 vs 跌勢中的急殺
        okE = sel[E2] & np.isfinite(y8n2)
        res[f"fresh_property_{p}"] = {"fresh": mstat(y8n2[okE & fresh[E2]]), "older": mstat(y8n2[okE & older[E2]]),
                                      "fresh_minus_older": welch(y8n2[okE & fresh[E2]], y8n2[okE & older[E2]])}
    allc = np.ones(n, bool)
    cells, cells_all, cells_off, trades_by = {}, {}, {}, {}
    for k in GRID["k"]:
        Ek = events(z4, k)
        for ent in GRID["entry"]:
            for h in GRID["h"]:
                c = (k, ent, h)
                for name, cond, store in (("fresh", fresh, cells), ("all", allc, cells_all), ("older", older, cells_off)):
                    tr = simulate(b, Ek, cond, ent, h, allow=lambda bi: pin["IS"][bi])
                    store[c] = summary(tr)
                    if name == "fresh":
                        trades_by[("IS",) + c] = tr
    best, score = plateau_pick(cells, GRID)
    res["grid_IS_fresh"] = {str(c): v for c, v in cells.items()}
    res["grid_IS_all"] = {str(c): {kk: v.get(kk) for kk in ("n", "mean", "t", "win")} for c, v in cells_all.items()}
    res["grid_IS_older"] = {str(c): {kk: v.get(kk) for kk in ("n", "mean", "t", "win")} for c, v in cells_off.items()}
    res["plateau_score"] = {str(c): v for c, v in score.items()}
    res["selected"] = {"k": best[0], "entry": best[1], "h": best[2]}
    k, ent, h = best
    Ek = events(z4, k)
    out.mkdir(parents=True, exist_ok=True)
    for p in ("IS", "OOS"):
        tr = simulate(b, Ek, fresh, ent, h, allow=lambda bi, p=p: pin[p][bi])
        st_ = summary(tr)
        pl = placebo_share(b, tr, h)
        st_["placebo"] = pl
        st_["verdict"] = verdict(st_, pl["share_below"] if pl else 0.0, p == "IS") if st_["n"] else {"result": "僅列觀察", "n": 0}
        for prod in ("MXF", "TMF"):
            v = [t["gross"] - cost_pts(prod, t["entry_raw"], t["exit_raw"]) * (1 + t["rolls"]) for t in tr]
            st_[f"mean_net_{prod}"] = float(np.mean(v)) if v else None
        wins = [t["net"] for t in tr if t["net"] > 0]
        st_["mae_median"] = float(np.median([t["mae"] for t in tr])) if tr else None
        st_["mae_p10"] = float(np.percentile([t["mae"] for t in tr], 10)) if tr else None
        st_["gross_mean"] = float(np.mean([t["gross"] for t in tr])) if tr else None
        # 時段
        sl = np.array([t["slot"] for t in tr])
        nets = np.array([t["net"] for t in tr])
        st_["by_session"] = {"night": mstat(nets[sl >= 5]), "day_open": mstat(nets[sl == 0]),
                             "day_other": mstat(nets[(sl >= 1) & (sl <= 4)])}
        sp = np.array([spd[t["event_bar"]] for t in tr]) if tr else np.array([])
        st_["by_speed_light"] = {"on": mstat(nets[sp == 1]), "off": mstat(nets[sp == 0]), "na": mstat(nets[~np.isfinite(sp)])} if tr else None
        lv = np.array([m[t["event_bar"]] for t in tr]) if tr else np.array([])
        st_["by_rebound_light"] = {"on": mstat(nets[lv > 0]), "off": mstat(nets[lv <= 0])} if tr else None
        res[f"selected_{p}"] = st_
        # 對照：同一組參數，不分（全部急殺）／跌勢中的急殺
        res[f"selected_{p}_nolight"] = summary(simulate(b, Ek, allc, ent, h, allow=lambda bi, p=p: pin[p][bi]))
        res[f"selected_{p}_off"] = summary(simulate(b, Ek, older, ent, h, allow=lambda bi, p=p: pin[p][bi]))
        with (out / f"trades_{p}.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            if tr:
                w = csv.DictWriter(fh, fieldnames=list(tr[0].keys()))
                w.writeheader()
                w.writerows(tr)
        if p == "OOS":
            res["l3_overlap"] = l3_overlap(trades_by.get(("IS",) + best, []) + tr, l3_csv)
    # 現在的燈號（最後一根）
    last = n - 1
    E2ok = E2[np.isfinite(y8n2) & (E2 + H_LIGHT <= last)]
    recent = [{"time": str(b["ts"][e]), "z4": float(z4[e]), "result_sd": float(y8n2[np.flatnonzero(E2 == e)[0]]),
               "pts_8bars": float((math.exp(lc[e + H_LIGHT] - lc[e]) - 1) * b["Craw"][e])} for e in E2ok[-N_LIGHT:]]
    res["now"] = {"last_bar": str(b["tend"][last]), "bars_since_5day_high": float(T_hi[last]),
                  "z4": float(z4[last]) if np.isfinite(z4[last]) else None,
                  "rebound_light_value": float(m[last]) if np.isfinite(m[last]) else None,
                  "rebound_light_on": bool(m[last] > 0) if np.isfinite(m[last]) else None,
                  "speed_light_on": bool(spd[last] == 1) if np.isfinite(spd[last]) else None, "last20_events": recent}
    # 每日燈號（給圖）
    with (out / "light_daily.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["bar_end", "close_raw", "rebound_light", "speed_light"])
        for i in range(n):
            if b["slot"][i] == 4 or i == last:
                w.writerow([str(b["tend"][i]), b["Craw"][i], "" if not np.isfinite(m[i]) else round(float(m[i]), 4),
                            "" if not np.isfinite(spd[i]) else int(spd[i])])
    (out / "test.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("selected", res["selected"])
    for p in ("IS", "OOS"):
        s = res[f"selected_{p}"]
        print(p, {kk: s.get(kk) for kk in ("n", "mean", "median", "t", "win", "payoff", "worst", "es95_pts", "max_tmf_for_budget")},
              "placebo", s["placebo"], "verdict", s["verdict"])
        print("   by_year", s.get("by_year"), "| nolight", {kk: res[f"selected_{p}_nolight"].get(kk) for kk in ("n", "mean", "t")},
              "| off", {kk: res[f"selected_{p}_off"].get(kk) for kk in ("n", "mean", "t")})
        print("   session", s["by_session"], "| speed", s["by_speed_light"], "| rebound light", s["by_rebound_light"],
              "| MXF/TMF", s["mean_net_MXF"], s["mean_net_TMF"])
    for p in ("IS", "OOS", "ALL"):
        print("fresh property", p, res[f"fresh_property_{p}"])
        print("light property", p, res[f"light_property_{p}"])
        print("speed property", p, res[f"speed_property_{p}"])
    print("share on by year", res["light_share_on_by_year"], "speed", res["speed_share_on_by_year"])
    print("now", {kk: v for kk, v in res["now"].items() if kk != "last20_events"})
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
