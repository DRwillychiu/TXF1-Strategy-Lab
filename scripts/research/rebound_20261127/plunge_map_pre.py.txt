"""下殺反彈的現象地圖（前置研究，只讀 2000–2017；讀到第一筆 2018 年資料就停）。

兩個尺度：
  A. 盤中急跌：日盤 1 分 K，過去 w 分鐘報酬 ≤ −k 個標準差（σ 用前 20 日 1 分 K 波動 × 前 60 日同分鐘的季節因子），
     下一分鐘收盤進場，看之後 h 分鐘報酬；和「隨機挑 20 個別的日子、同一分鐘進場」的安慰劑比。
     同一天同一組 (w,k) 的事件相隔至少 30 分鐘（去重）。
  B. 多日連跌：N 日收盤報酬 ≤ −k 個標準差（σ 用前 60 日日報酬），收盤進場，看之後 1、3、5 日；
     和全部日子比；另分「收盤在 60 日均線之上／之下」。

輸出：pre_plunge/plunge_map.json（全部數字）、2 張圖
執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_map_pre.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/pre_plunge
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

END_YEAR_EXCL = 2018
P_NOW = 37854.0
COST_PTS = 11.834          # 大台來回（cost_table.json，指數 37,854）
WS = (1, 5, 15, 30)
KS = (2.0, 3.0, 4.0, 5.0)
HS = (5, 15, 30, 60)
SEED = 20261127


def load(path: Path):
    dates, rows = [], []
    cur, buf = None, None
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            ds = p[0]
            if int(ds[:4]) >= END_YEAR_EXCL:
                break
            t = p[1]
            hh, mm = int(t[0:2]), int(t[3:5])
            hhmm = hh * 100 + mm
            if not (846 <= hhmm <= 1345):
                continue
            if ds != cur:
                if buf is not None:
                    rows.append(buf)
                    dates.append(cur)
                cur = ds
                buf = (np.full(301, np.nan), np.zeros(301))
            mi = hh * 60 + mm - 525
            buf[0][mi] = float(p[5])
            buf[1][mi] = float(p[8])
    if buf is not None:
        rows.append(buf)
        dates.append(cur)
    P = np.vstack([r[0] for r in rows])
    V = np.vstack([r[1] for r in rows])
    for i in range(P.shape[0]):                      # 缺分鐘沿用上一根
        last = np.nan
        for mi in range(1, 301):
            if np.isnan(P[i, mi]):
                P[i, mi] = last
            else:
                last = P[i, mi]
    return dates, P, V


def intraday_map(dates, P, V):
    n = P.shape[0]
    lp = np.log(P)
    r1 = np.full_like(P, np.nan)
    r1[:, 2:] = lp[:, 2:] - lp[:, 1:-1]
    a = np.abs(r1)
    rng = np.random.default_rng(SEED)
    years = np.array([int(d[:4]) for d in dates])
    res = {}
    # 每日的 σ1 與季節因子（只用前面的日子）
    sig1 = np.full(n, np.nan)
    seas = np.full((n, 301), np.nan)
    for i in range(60, n):
        sig1[i] = np.nanstd(r1[i - 20:i, 2:])
        m_by = np.nanmean(a[i - 60:i, :], axis=0)
        seas[i] = m_by / np.nanmean(a[i - 60:i, 2:])
    for w in WS:
        # 窗內季節變異加總
        f2 = seas ** 2
        csum = np.nancumsum(np.nan_to_num(f2), axis=1)
        for k in KS:
            ev = []
            for i in range(60, n):
                if not np.isfinite(sig1[i]) or sig1[i] <= 0:
                    continue
                last_ev = -999
                for mi in range(w + 2, 300):
                    var_w = csum[i, mi] - csum[i, mi - w]
                    if var_w <= 0:
                        continue
                    z = (lp[i, mi] - lp[i, mi - w]) / (sig1[i] * math.sqrt(var_w))
                    if z <= -k and mi - last_ev >= 30:
                        last_ev = mi
                        ev.append((i, mi, (P[i, mi] / P[i, mi - w] - 1) * 1e4,
                                   V[i, mi - w + 1:mi + 1].sum()))
            key = f"w{w}_k{k:g}"
            if len(ev) < 20:
                res[key] = {"n": len(ev)}
                continue
            out = {"n": len(ev), "days": len({e[0] for e in ev}),
                   "plunge_bp_mean": float(np.mean([e[2] for e in ev]))}
            for h in HS:
                fwd, exc = [], []
                tod = {"open": [], "mid": [], "late": []}
                for (i, mi, pl, vol) in ev:
                    ent = mi + 1
                    ex = min(ent + h, 300)
                    f_ = (P[i, ex] / P[i, ent] - 1) * 1e4
                    js = rng.choice(np.flatnonzero((years == years[i]) & (np.arange(n) != i) & (np.arange(n) >= 60)), 20)
                    pb = np.nanmean((P[js, ex] / P[js, ent] - 1) * 1e4)
                    fwd.append(f_)
                    exc.append(f_ - pb)
                    bucket = "open" if mi <= 30 else ("mid" if mi <= 195 else "late")
                    tod[bucket].append(f_ - pb)
                exc = np.array(exc)
                fwd = np.array(fwd)
                out[f"h{h}"] = {"fwd_bp": float(np.nanmean(fwd)), "excess_bp": float(np.nanmean(exc)),
                                "t_excess": float(np.nanmean(exc) / (np.nanstd(exc, ddof=1) / math.sqrt(np.isfinite(exc).sum()))),
                                "excess_pts_at_now": float(np.nanmean(exc) * P_NOW / 1e4),
                                "reversal_share": float(np.nanmean(fwd) / -out["plunge_bp_mean"]),
                                "by_time": {b: {"n": len(v), "excess_bp": float(np.nanmean(v)) if v else None} for b, v in tod.items()}}
            res[key] = out
    return res


def daily_map(dates, P):
    close = P[:, 300]
    n = len(close)
    r = np.full(n, np.nan)
    r[1:] = close[1:] / close[:-1] - 1
    out = {}
    base = {}
    for H in (1, 3, 5):
        f = np.full(n, np.nan)
        f[:-H] = close[H:] / close[:-H] - 1
        base[H] = f
    ma60 = np.full(n, np.nan)
    for i in range(60, n):
        ma60[i] = close[i - 60:i + 1].mean()
    for N in (1, 2, 3, 5):
        for k in (1.5, 2.0, 2.5, 3.0):
            ev_up, ev_dn = [], []
            for i in range(61, n - 5):
                sd = np.nanstd(r[i - 60:i], ddof=1)
                zN = (close[i] / close[i - N] - 1) / (sd * math.sqrt(N))
                if zN <= -k:
                    (ev_up if close[i] >= ma60[i] else ev_dn).append(i)
            key = f"N{N}_k{k:g}"
            o = {}
            for name, ev in (("all", ev_up + ev_dn), ("above_ma60", ev_up), ("below_ma60", ev_dn)):
                o[name] = {"n": len(ev)}
                for H in (1, 3, 5):
                    if len(ev) >= 10:
                        x = base[H][ev] * 1e4
                        allx = base[H][61:n - 5] * 1e4
                        o[name][f"H{H}_bp"] = float(np.nanmean(x))
                        o[name][f"H{H}_excess_bp"] = float(np.nanmean(x) - np.nanmean(allx))
                        o[name][f"H{H}_t"] = float((np.nanmean(x) - np.nanmean(allx)) / (np.nanstd(x, ddof=1) / math.sqrt(len(x))))
            out[key] = o
    return out


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    dates, P, V = load(src)
    res = {"data": {"first": dates[0], "last": dates[-1], "days": len(dates)},
           "intraday": intraday_map(dates, P, V), "daily": daily_map(dates, P)}
    (out / "plunge_map.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["data"]))
    for key, v in res["intraday"].items():
        if v.get("n", 0) >= 20:
            print(key, "n", v["n"], "plunge", round(v["plunge_bp_mean"], 1),
                  {h: (round(v[f"h{h}"]["excess_bp"], 2), round(v[f"h{h}"]["t_excess"], 2)) for h in HS})


if __name__ == "__main__":
    main()
