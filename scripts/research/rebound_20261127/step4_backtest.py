"""第 4 步回測：T1（機制 B：ETF 收盤再平衡的劑量迴歸）＋性質檢查。

紀律：
  * 通過標準寫在 STEP4_criteria_LOCKED_*.md；程式啟動時核對它的 SHA-256 和 criteria_lock.json，
    標準檔被改過就拒跑（看結果前寫死）。
  * 讀資料的區間由 --start/--end 控制：樣本內只跑到 2023-12-31，樣本外的 K 棒一根都不讀。
  * 每個條件都只用「當下已知」的資料：ETF 規模取 t−1 日以前最近一筆清單；σ、V 只用 t 日以前 20 天。

時間點（K 棒時間＝結束時間）：
  訊號：t 日 13:43 收盤；進場：13:44 收盤；出場：當晚 21:00 收盤（美股開盤前）
  當日報酬 r_t = P(13:43) / 前一交易日 13:45 收盤 − 1
  劑量 D_t = −sign(r_t) × σ_t × P_t × sqrt(Q_t / V_t)，Q_t = 2 × A_{t−1} × |r_t| / (P_t × 200)
  迴歸 R_t = a + b·D_t + e_t（Newey–West，lag 5）

排除（事先寫死）：結算日（每月第 3 個星期三，遇休市順延）、當晚沒有夜盤的日子、缺 ETF 規模或缺 20 日回看的日子。

執行（樣本內）：
  python -I -X utf8 scripts/research/rebound_20261127/step4_backtest.py ^
      --minute .cache/quotes_merged/TXF1_1min_merged_20261125.txt ^
      --data docs/research/rebound_20261127/data ^
      --criteria docs/research/rebound_20261127/STEP4_criteria_LOCKED_<時間戳>.md ^
      --lock docs/research/rebound_20261127/step4_out/criteria_lock.json ^
      --start 2018-01-01 --end 2023-12-31 --tag IS --out docs/research/rebound_20261127/step4_out
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import sys
from bisect import bisect_right
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.costs.fees import round_trip_cost  # noqa: E402
from txfcore.costs.slippage import DEFAULT_TICKS  # noqa: E402
from txfcore.instruments.spec import MXF, TMF, TXF  # noqa: E402

PRODUCTS = {"TXF": TXF, "MXF": MXF, "TMF": TMF}
SEED = 20261127
NW_LAG = 5
LOOKBACK = 20
EXIT_TIMES = [1505, 1530, 1600, 1700, 1800, 1900, 2000, 2100]   # 局部投影用；主考題 2100


# ------------------------------------------------------------------ 工具
def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_lock(criteria: Path, lock: Path):
    info = json.loads(lock.read_text(encoding="utf-8"))
    got = sha256(criteria)
    if got != info["sha256"] or criteria.name != info["file"]:
        raise SystemExit(f"拒跑：通過標準檔和寫死時不同（{criteria.name} {got[:12]} vs {info['file']} {info['sha256'][:12]}）")
    return info


def third_wednesday(y: int, m: int) -> dt.date:
    d = dt.date(y, m, 1)
    first_wed = d + dt.timedelta(days=(2 - d.weekday()) % 7)
    return first_wed + dt.timedelta(days=14)


def settlement_days(trading_days: list[dt.date]) -> set[dt.date]:
    """每月第 3 個星期三；當天不是交易日就順延到下一個交易日。"""
    tds = sorted(trading_days)
    out = set()
    months = sorted({(d.year, d.month) for d in tds})
    for y, m in months:
        w = third_wednesday(y, m)
        i = bisect_right(tds, w - dt.timedelta(days=1))
        if i < len(tds) and tds[i].month == m:
            out.add(tds[i])
    return out


def ols_nw(y: np.ndarray, X: np.ndarray, lag: int = NW_LAG):
    """OLS 加 Newey–West 標準誤（Bartlett 權重）。回傳 beta、se、t。"""
    n, k = X.shape
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    u = y - X @ beta
    Xu = X * u[:, None]
    S = Xu.T @ Xu
    for l in range(1, lag + 1):
        w = 1 - l / (lag + 1)
        G = Xu[l:].T @ Xu[:-l]
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    se = np.sqrt(np.diag(V))
    return beta, se, beta / se


def asof_value(dates: list, values: list, d, strict_before: bool = True):
    """回傳 dates 中 < d（strict_before）或 ≤ d 的最後一筆值；沒有就 None。dates 須排序。"""
    i = bisect_right(dates, d - dt.timedelta(days=1) if strict_before else d)
    return values[i - 1] if i > 0 else None


# ------------------------------------------------------------------ 讀資料
def load_minutes(path: Path, start: dt.date, end: dt.date):
    """讀 1 分 K，只保留 [start−90 天, end] 的日期；回傳 {日期: {'day': [...], 'night': [...]}}。
    日盤：08:46–13:45；夜盤：同一日曆日 15:01–23:59（午夜後屬於前一交易日夜盤，這裡用不到）。"""
    lo = start - dt.timedelta(days=90)
    days: dict[dt.date, dict] = {}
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
            t = p[1].strip()
            hhmm = int(t[0:2]) * 100 + int(t[3:5])
            rec = days.setdefault(d, {"day": [], "night": []})
            bar = (hhmm, float(p[2]), float(p[3]), float(p[4]), float(p[5]), float(p[8]))
            if 846 <= hhmm <= 1345:
                rec["day"].append(bar)
            elif hhmm >= 1501:
                rec["night"].append(bar)
    return {d: r for d, r in days.items() if r["day"]}


def price_le(bars, hhmm):
    """hhmm（含）以前最後一根的收盤；沒有就 None。"""
    last = None
    for b in bars:
        if b[0] <= hhmm:
            last = b[4]
        else:
            break
    return last


def load_etf(data: Path):
    rows = list(csv.DictReader((data / "processed" / "etf_pcf.csv").open(encoding="utf-8-sig")))
    per = {}
    for r in rows:
        d = dt.datetime.strptime(r["tran_date"], "%Y%m%d").date()
        per.setdefault(r["ticker"], []).append((d, float(r["fund_size_ntd"])))
    out = {}
    for t, lst in per.items():
        lst.sort()
        out[t] = ([x[0] for x in lst], [x[1] for x in lst])
    return out


def load_margin(data: Path):
    rows = list(csv.DictReader((data / "processed" / "tx_margin_history.csv").open(encoding="utf-8-sig")))
    lst = []
    for r in rows:
        if r["effective"].startswith("?"):
            continue
        e = dt.date.fromisoformat(r["effective"])
        if r["init_after"]:
            lst.append((e, (int(r["init_after"]), int(r["maint_after"]))))
        elif r["temporary_until"]:
            lst.append((e, None))          # 暫時調高但金額待確認：這段期間 T6 排除
    lst.sort(key=lambda x: x[0])
    return [x[0] for x in lst], [x[1] for x in lst]


# ------------------------------------------------------------------ 建表
def build(days: dict, etf: dict, margin, start: dt.date, end: dt.date):
    tds = sorted(days)
    settle = settlement_days(tds)
    mdates, mvals = margin
    recs = []
    closes = {d: days[d]["day"][-1][4] for d in tds}
    vols = {d: sum(b[5] for b in days[d]["day"]) for d in tds}
    for i, d in enumerate(tds):
        if d < start or i < LOOKBACK + 1:
            continue
        prev = tds[i - 1]
        dayb, night = days[d]["day"], days[d]["night"]
        pc = closes[prev]
        p1343, p1344, p1330 = price_le(dayb, 1343), price_le(dayb, 1344), price_le(dayb, 1330)
        rets = [closes[tds[j]] / closes[tds[j - 1]] - 1 for j in range(i - LOOKBACK, i)]
        sigma = float(np.std(rets, ddof=1))
        V = float(np.mean([vols[tds[j]] for j in range(i - LOOKBACK, i)]))
        A = 0.0
        have = []
        for t, (dl, vl) in etf.items():
            a = asof_value(dl, vl, d, strict_before=True)
            if a is not None:
                A += a
                have.append(t)
        r = p1343 / pc - 1 if (p1343 and pc) else float("nan")
        Q = 2 * A * abs(r) / (p1343 * 200) if p1343 else float("nan")
        D = -math.copysign(1, r) * sigma * p1343 * math.sqrt(Q / V) if (V > 0 and Q == Q and A > 0) else float("nan")
        exits = {h: price_le(night, h) for h in EXIT_TIMES} if night else {}
        # 機制 A：隔天開盤用（這裡記 t 日本身的開盤資訊）
        o845 = dayb[0][1]
        p0900, p0930 = price_le(dayb, 900), price_le(dayb, 930)
        hi5 = max(closes[tds[j]] for j in range(i - 5, i))
        mg = asof_value(mdates, mvals, d, strict_before=True)   # 生效日當晚起適用 → t 日用 < t 的最後一次
        rec = {"date": d.isoformat(), "year": d.year, "settle": d in settle, "has_night": bool(night),
               "prev_close": pc, "p1330": p1330, "p1343": p1343, "p1344": p1344, "r": r, "sigma": sigma,
               "V": V, "A": A, "etf_tickers": "|".join(have), "Q": Q, "D": D,
               "open": o845, "p0900": p0900, "p0930": p0930, "hi5": hi5,
               "margin_init": mg[0] if mg else None, "margin_maint": mg[1] if mg else None}
        for h in EXIT_TIMES:
            rec[f"exit_{h}"] = exits.get(h)
        recs.append(rec)
    return recs


def cost_pts(product: str, entry: float, exit_: float) -> float:
    inst = PRODUCTS[product]
    return round_trip_cost(inst, entry, exit_, 1) / inst.big_point_value + 2 * DEFAULT_TICKS


# ------------------------------------------------------------------ 檢定
def t1_sample(recs, exit_h=2100):
    rows = [r for r in recs if not r["settle"] and r["has_night"] and r.get(f"exit_{exit_h}")
            and r["p1344"] and r["D"] == r["D"] and r["A"] > 0]
    y = np.array([r[f"exit_{exit_h}"] - r["p1344"] for r in rows])
    x = np.array([r["D"] for r in rows])
    return rows, y, x


def regress(y, x):
    X = np.column_stack([np.ones_like(x), x])
    b, se, t = ols_nw(y, X)
    return {"n": int(len(y)), "a": float(b[0]), "b": float(b[1]), "se_b": float(se[1]), "t_b": float(t[1])}


def placebo(rows, y, reps=1000, seed=SEED):
    """同年度內把 r_t 隨機重排，重算 D，再迴歸，得到 b 的虛無分布。"""
    rng = np.random.default_rng(seed)
    years = np.array([r["year"] for r in rows])
    rr = np.array([r["r"] for r in rows])
    sig = np.array([r["sigma"] for r in rows])
    P = np.array([r["p1343"] for r in rows])
    V = np.array([r["V"] for r in rows])
    A = np.array([r["A"] for r in rows])
    out = []
    for _ in range(reps):
        perm = rr.copy()
        for yv in np.unique(years):
            idx = np.flatnonzero(years == yv)
            perm[idx] = rr[rng.permutation(idx)]
        Q = 2 * A * np.abs(perm) / (P * 200)
        D = -np.sign(perm) * sig * P * np.sqrt(Q / V)
        X = np.column_stack([np.ones_like(D), D])
        out.append(float(np.linalg.lstsq(X, y, rcond=None)[0][1]))
    return np.array(out)


def episodes(dates, gap_days=10):
    """交易日索引相隔 ≤ gap 的併成一段，回傳每筆所屬段號。"""
    seg, out, last = -1, [], None
    for i in dates:
        if last is None or i - last > gap_days:
            seg += 1
        out.append(seg)
        last = i
    return out


def cluster_bootstrap_mean(x, clusters, reps=2000, seed=SEED):
    rng = np.random.default_rng(seed)
    x = np.asarray(x)
    cl = np.asarray(clusters)
    ids = np.unique(cl)
    groups = [x[cl == c] for c in ids]
    means = []
    for _ in range(reps):
        pick = rng.integers(0, len(groups), len(groups))
        s = np.concatenate([groups[k] for k in pick])
        means.append(s.mean())
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)


def trading_rule(rows, y, b_hat, product="TXF"):
    """b̂·D_t ≥ 當日來回成本 → 買進（寫死標準第 5 條原文）；每筆淨點數。"""
    trades = []
    for r, ret in zip(rows, y):
        c = cost_pts(product, r["p1344"], r["exit_2100"])
        if b_hat * r["D"] >= c:                       # 照寫死標準第 5 條原文（獨立審查指出原本多了 D>0，已改回）
            trades.append({"date": r["date"], "year": r["year"], "gross": float(ret), "cost": c,
                           "net": float(ret - c), "D": r["D"]})
    return trades


def summarize_trades(trades, all_dates):
    if not trades:
        return {"n": 0}
    net = np.array([t["net"] for t in trades])
    pos = {d: i for i, d in enumerate(all_dates)}
    cl = episodes([pos[t["date"]] for t in trades])
    k = int((net > 0).sum())
    lo, hi = cluster_bootstrap_mean(net, cl)
    srt = np.sort(net)
    trimmed = srt[5:-5].mean() if len(srt) > 12 else float("nan")
    wins, losses = net[net > 0], net[net <= 0]
    by_year = {}
    for t in trades:
        by_year.setdefault(t["year"], []).append(t["net"])
    return {"n": len(net), "episodes": int(max(cl) + 1), "mean": float(net.mean()), "median": float(np.median(net)),
            "trimmed5_mean": float(trimmed), "t": float(net.mean() / (net.std(ddof=1) / math.sqrt(len(net)))) if len(net) > 1 else None,
            "win": k / len(net), "win_ci95": wilson(k, len(net)),
            "payoff": float(wins.mean() / -losses.mean()) if len(wins) and len(losses) and losses.mean() < 0 else None,
            "boot95": [lo, hi], "sum": float(net.sum()),
            "by_year": {y: {"n": len(v), "mean": float(np.mean(v)), "sum": float(np.sum(v))} for y, v in sorted(by_year.items())}}


def local_projection(recs):
    out = {}
    for h in EXIT_TIMES:
        rows, y, x = t1_sample(recs, exit_h=h)
        if len(y) > 30:
            out[h] = regress(y, x)
    return out


def t4_close_window(recs):
    rows = [r for r in recs if not r["settle"] and r["p1330"] and r["p1343"] and r["A"] > 0]
    y = np.array([r["p1343"] / r["p1330"] - 1 for r in rows])
    pre = np.array([r["p1330"] / r["prev_close"] - 1 for r in rows])
    intensity = np.array([r["A"] / (r["p1343"] * 200 * r["V"]) for r in rows])   # ETF 曝險 ÷ 日成交量（口）
    z = (intensity - intensity.mean()) / intensity.std()
    X = np.column_stack([np.ones_like(pre), pre, pre * z])
    b, se, t = ols_nw(y, X)
    return {"n": len(y), "slope_pre": float(b[1]), "t_pre": float(t[1]),
            "slope_pre_x_intensity": float(b[2]), "t_interaction": float(t[2])}


def t6_mechanism_a(recs):
    rows = [r for r in recs if r["p0900"] and r["p0930"] and r["margin_init"]]
    y = np.array([r["p0930"] - r["p0900"] for r in rows])
    dd = np.array([r["open"] / r["hi5"] - 1 for r in rows])                     # 開盤相對前 5 日最高收盤
    pv = np.array([r["prev_close"] * 200 for r in rows])
    d_call = np.array([(r["margin_init"] - r["margin_maint"]) for r in rows]) / pv
    d_liq = np.array([0.75 * r["margin_init"] for r in rows]) / pv
    k1 = np.maximum(0, -dd - d_call)
    k2 = np.maximum(0, -dd - d_liq)
    X = np.column_stack([np.ones_like(dd), -dd, k1, k2])
    b, se, t = ols_nw(y, X)
    n_call = int((k1 > 0).sum())
    n_liq = int((k2 > 0).sum())
    ev = [i for i in range(len(rows)) if k2[i] > 0]
    return {"n": len(y), "n_beyond_call": n_call, "n_beyond_liq": n_liq,
            "coef_drawdown": float(b[1]), "t_drawdown": float(t[1]),
            "coef_kink_call": float(b[2]), "t_kink_call": float(t[2]),
            "coef_kink_liq": float(b[3]), "t_kink_liq": float(t[3]),
            "event_days_beyond_liq": [rows[i]["date"] for i in ev][:50]}


# ------------------------------------------------------------------ T7–T10（寫死標準後、看結果前補上的實作細節，報告中揭露）
EXTREME_Z = 6.13        # 前置研究 2000–2017 的 1 分 K 極端門檻（99.5% 分位，step3_calc.json P3）
HALF_LIFE_MIN = 16      # 前置研究 Hawkes 衰減半衰期（分鐘）→ 2 個半衰期 = 32 分鐘
SEASON_DAYS = 60


def minute_matrix(days: dict, dates: list):
    """每天日盤 1 分 K：價格（收盤）、|報酬|、成交量，排成 (天數, 301) 陣列；欄位＝分鐘索引 1..300。"""
    n = len(dates)
    P = np.full((n, 301), np.nan)
    V = np.zeros((n, 301))
    for i, d in enumerate(dates):
        for b in days[d]["day"]:
            h, m = divmod(b[0], 100)
            mi = h * 60 + m - 525
            if 1 <= mi <= 300:
                P[i, mi] = b[4]
                V[i, mi] = b[5]
    # 向前補值（缺分鐘沿用上一根）
    for i in range(n):
        last = np.nan
        for mi in range(1, 301):
            if np.isnan(P[i, mi]):
                P[i, mi] = last
            else:
                last = P[i, mi]
    R = np.full((n, 301), np.nan)
    R[:, 2:] = np.abs(P[:, 2:] / P[:, 1:-1] - 1)
    return P, R, V


def t7_variance_ratio(days: dict, dates: list, start: dt.date):
    """日盤 5 分 K 的變異數比（同一天內配對，Lo–MacKinlay 異質變異穩健 z），只用 start 以後的日子。"""
    r5, d5 = [], []
    for k, d in enumerate(dates):
        if d < start:
            continue
        bars = days[d]["day"]
        px = [price_le(bars, (8 * 60 + 45 + m) // 60 * 100 + (8 * 60 + 45 + m) % 60) for m in range(5, 301, 5)]
        if any(p is None for p in px):
            continue
        px = np.array(px)
        rr = px[1:] / px[:-1] - 1
        r5.extend(rr.tolist())
        d5.extend([k] * len(rr))
    x, day = np.array(r5), np.array(d5)
    dev = x - x.mean()
    n, s2 = len(x), (dev ** 2).sum()
    out = {}
    for q in (3, 48):
        vr, th = 1.0, 0.0
        for k in range(1, q):
            idx = np.arange(k, n)
            ok = day[idx] == day[idx - k]
            i, j = idx[ok], idx[ok] - k
            nk = len(i)
            rho = (np.sum(dev[i] * dev[j]) / nk) / (s2 / n)
            delta = (n / nk) ** 2 * np.sum(dev[i] ** 2 * dev[j] ** 2) / s2 ** 2
            vr += 2 * (1 - k / q) * rho
            th += (2 * (1 - k / q)) ** 2 * delta
        out[f"VR_{q * 5}min"] = {"VR": float(vr), "z": float((vr - 1) / math.sqrt(th))}
    out["supported"] = out["VR_15min"]["VR"] < 1 and out["VR_240min"]["VR"] > 1
    out["n_5m_returns"] = int(n)
    return out


def t8_t9_entries(recs, days: dict, dates: list):
    """A 事件日（開盤累積跌幅超過追繳門檻）：
    T8：從 09:00 起，等到前 32 分鐘內沒有極端 1 分 K 才進場，持有 30 分鐘；對照 09:00 進場持有 30 分鐘。
    T9：從 09:00 起，等到滾動 15 分鐘 Amihud（Σ|r|/Σ量）回到前 20 日中位數以下才進場，持有 30 分鐘；對照同上。
    極端 1 分 K：|r| ÷（前 60 日同分鐘平均 |r| × 前一日整體倍數）≥ 6.13。"""
    P, R, V = minute_matrix(days, dates)
    pos = {d.isoformat(): i for i, d in enumerate(dates)}
    amihud_day_median = np.full(len(dates), np.nan)
    roll_amihud = np.full_like(R, np.nan)
    for i in range(len(dates)):
        cr = np.nancumsum(np.nan_to_num(R[i]))
        cv = np.cumsum(V[i])
        for mi in range(16, 301):
            dv = cv[mi] - cv[mi - 15]
            if dv > 0:
                roll_amihud[i, mi] = (cr[mi] - cr[mi - 15]) / dv
        amihud_day_median[i] = np.nanmedian(roll_amihud[i, 16:301]) if np.isfinite(roll_amihud[i, 16:301]).any() else np.nan
    res8, res9 = [], []
    for r in recs:
        if not (r["p0900"] and r["margin_init"]):
            continue
        dd = r["open"] / r["hi5"] - 1
        d_call = (r["margin_init"] - r["margin_maint"]) / (r["prev_close"] * 200)
        if -dd <= d_call:
            continue
        i = pos[r["date"]]
        if i < SEASON_DAYS + 1:
            continue
        seas = np.nanmean(R[i - SEASON_DAYS:i], axis=0)
        prev_scale = np.nanmean(R[i - 1, 2:] / seas[2:])
        z = R[i] / (seas * prev_scale)
        ext = np.nan_to_num(z) >= EXTREME_Z
        base = P[i, 45] - P[i, 15]                       # 09:00 → 09:30
        tau8 = next((m for m in range(15, 256) if not ext[max(2, m - 2 * HALF_LIFE_MIN + 1):m + 1].any()), None)
        if tau8 is not None:
            res8.append({"date": r["date"], "entry_min": tau8, "ret": float(P[i, tau8 + 30] - P[i, tau8]), "base": float(base)})
        ref = np.nanmedian(amihud_day_median[i - LOOKBACK:i])
        tau9 = next((m for m in range(max(15, 16), 256) if roll_amihud[i, m] <= ref), None)
        if tau9 is not None:
            res9.append({"date": r["date"], "entry_min": tau9, "ret": float(P[i, tau9 + 30] - P[i, tau9]), "base": float(base)})

    def comp(lst):
        if len(lst) < 3:
            return {"n": len(lst)}
        a = np.array([x["ret"] for x in lst])
        b = np.array([x["base"] for x in lst])
        d = a - b
        return {"n": len(lst), "mean_rule": float(a.mean()), "mean_fixed_0900": float(b.mean()),
                "mean_diff": float(d.mean()), "t_diff": float(d.mean() / (d.std(ddof=1) / math.sqrt(len(d)))) if d.std() > 0 else None,
                "median_entry_min": float(np.median([x["entry_min"] for x in lst])),
                "supported": bool(d.mean() > 0)}
    return {"T8": comp(res8), "T9": comp(res9)}


def t10_time_stop(lp: dict, rows, b_hat):
    """由局部投影估半衰期：b_h 第一次 ≥ 0.5 × b_2100 的出場時點；時間停損＝進場後 2 個半衰期（以時鐘分鐘算），
    取不早於它的最近一個出場時點。比較交易規則的每筆淨點數夏普：時間停損 vs 21:00。"""
    if 2100 not in lp or lp[2100]["b"] <= 0:
        return {"note": "b_2100 不為正，無法估半衰期"}
    target = 0.5 * lp[2100]["b"]
    h_half = next((h for h in EXIT_TIMES if h in lp and lp[h]["b"] >= target), 2100)

    def clock_min(hhmm):
        return (hhmm // 100) * 60 + hhmm % 100
    half_min = clock_min(h_half) - clock_min(1344)
    stop_at = clock_min(1344) + 2 * half_min
    h_stop = next((h for h in EXIT_TIMES if clock_min(h) >= stop_at), 2100)

    def sharpe(exit_h):
        net = []
        for r in rows:
            c = cost_pts("TXF", r["p1344"], r["exit_2100"])
            if b_hat * r["D"] >= c and r.get(f"exit_{exit_h}"):
                net.append(r[f"exit_{exit_h}"] - r["p1344"] - cost_pts("TXF", r["p1344"], r[f"exit_{exit_h}"]))
        net = np.array(net)
        return {"n": len(net), "mean": float(net.mean()) if len(net) else None,
                "sharpe_per_trade": float(net.mean() / net.std(ddof=1)) if len(net) > 1 and net.std() > 0 else None}
    a, b = sharpe(h_stop), sharpe(2100)
    return {"half_life_exit": h_half, "time_stop_exit": h_stop, "time_stop": a, "fixed_2100": b,
            "supported": (a["sharpe_per_trade"] or -9) > (b["sharpe_per_trade"] or -9)}


# ------------------------------------------------------------------ 主程式
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minute", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--criteria", required=True)
    ap.add_argument("--lock", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--b-hat", type=float, default=None, help="樣本外用：樣本內估出的 b̂")
    a = ap.parse_args()
    lock = check_lock(Path(a.criteria), Path(a.lock))
    start, end = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    days = load_minutes(Path(a.minute), start, end)
    etf = load_etf(Path(a.data))
    margin = load_margin(Path(a.data))
    recs = build(days, etf, margin, start, end)
    rows, y, x = t1_sample(recs)
    res = {"tag": a.tag, "criteria_lock": lock, "start": a.start, "end": a.end,
           "read_last_date": max(days).isoformat(), "n_days": len(recs),
           "excluded": {"settle": sum(r["settle"] for r in recs), "no_night": sum(not r["has_night"] for r in recs),
                        "no_etf": sum(r["A"] <= 0 for r in recs)}}
    res["T1"] = regress(y, x)
    pb = placebo(rows, y)
    res["T1"]["placebo_share_below"] = float((pb < res["T1"]["b"]).mean())
    res["T1"]["placebo_p95"] = float(np.percentile(pb, 95))
    res["T1_by_year"] = {}
    for yr in sorted({r["year"] for r in rows}):
        idx = [i for i, r in enumerate(rows) if r["year"] == yr]
        if len(idx) > 20:
            res["T1_by_year"][yr] = regress(y[idx], x[idx])
    # T3：ETF 規模真的有作用嗎？把 A 換成樣本期間平均（等於假設規模不變），比較解釋力
    A_bar = float(np.mean([r["A"] for r in rows]))
    x_fix = np.array([-math.copysign(1, r["r"]) * r["sigma"] * r["p1343"]
                      * math.sqrt(2 * A_bar * abs(r["r"]) / (r["p1343"] * 200) / r["V"]) for r in rows])

    def r2(yv, xv):
        X = np.column_stack([np.ones_like(xv), xv])
        bb = np.linalg.lstsq(X, yv, rcond=None)[0]
        u = yv - X @ bb
        return float(1 - (u @ u) / ((yv - yv.mean()) @ (yv - yv.mean())))
    res["T3"] = {"r2_actual_A": r2(y, x), "r2_fixed_A": r2(y, x_fix), "A_bar": A_bar,
                 "supported": r2(y, x) > r2(y, x_fix)}
    res["T4"] = t4_close_window(recs)
    up = [i for i, r in enumerate(rows) if r["r"] > 0]
    res["T5_up_days"] = regress(y[up], x[up])
    res["T6"] = t6_mechanism_a(recs)
    res["T10_local_projection"] = local_projection(recs)
    b_hat = a.b_hat if a.b_hat is not None else res["T1"]["b"]
    all_dates = [r["date"] for r in recs]
    res["trading_rule"] = {"b_hat_used": b_hat}
    for p in PRODUCTS:
        res["trading_rule"][p] = summarize_trades(trading_rule(rows, y, b_hat, p), all_dates)
    # 性質檢查 T2、T7–T10
    res["T2"] = {"b": res["T1"]["b"], "in_range_0.17_1.5": 0.17 <= res["T1"]["b"] <= 1.5}
    tds = sorted(days)
    res["T7"] = t7_variance_ratio(days, tds, start)
    res.update(t8_t9_entries(recs, days, tds))
    res["T10"] = t10_time_stop(res["T10_local_projection"], rows, b_hat)
    res["note_secondary"] = ("T7–T10 的實作細節（A 事件日＝開盤累積跌幅超過追繳門檻、極端門檻 6.13、"
                             "Amihud 15 分鐘滾動、半衰期由局部投影 0.5 倍估）在寫死標準後、看任何結果前補定")
    # 通過判定（只判定本次執行能判定的條款）
    t1 = res["T1"]
    if a.b_hat is None:   # 樣本內
        yrs = res["T1_by_year"]
        res["verdict_is"] = {
            "c1_b_pos_t3": t1["b"] > 0 and t1["t_b"] >= 3.0,
            "c2_placebo_95": t1["placebo_share_below"] >= 0.95,
            "c3_years_pos_ge4": sum(1 for v in yrs.values() if v["b"] > 0) >= 4,
            "years_pos": sum(1 for v in yrs.values() if v["b"] > 0), "years_total": len(yrs)}
        res["verdict_is"]["all_pass"] = all(res["verdict_is"][k] for k in ("c1_b_pos_t3", "c2_placebo_95", "c3_years_pos_ge4"))
    else:                 # 樣本外
        tr = res["trading_rule"]["TXF"]
        yrs_pos = sum(1 for v in (tr.get("by_year") or {}).values() if v["mean"] > 0)
        res["verdict_oos"] = {"c4_b_pos_t165": t1["b"] > 0 and t1["t_b"] >= 1.65,
                              "c5_rule_mean_pos": (tr.get("mean") or -1) > 0,
                              "c5_years_pos_ge2": yrs_pos >= 2, "years_pos": yrs_pos}
        res["verdict_oos"]["all_pass"] = all(res["verdict_oos"][k] for k in ("c4_b_pos_t165", "c5_rule_mean_pos", "c5_years_pos_ge2"))
    (out / f"step4_{a.tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    with (out / f"step4_{a.tag}_days.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(recs[0].keys()))
        w.writeheader()
        w.writerows(recs)
    print(json.dumps({k: res[k] for k in ("tag", "read_last_date", "n_days", "T1")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
