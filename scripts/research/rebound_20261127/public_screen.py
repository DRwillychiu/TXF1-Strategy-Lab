"""網路公開策略第一階段回測：照 PUBLIC_SCREEN_STEP4_criteria_LOCKED_20261128_1259.md（啟動核對 SHA）。

P1 RSI(2)：收盤 > SMA200 且 Wilder RSI(2) < 10 → 下一根開盤買；收盤 > SMA5 → 下一根開盤賣；無停損
P2 Double 7s：收盤 > SMA200 且收盤＝7 日最低收盤 → 買；收盤＝7 日最高收盤 → 賣；無停損
P3 IBS：（收−低）÷（高−低）< 0.2 → 下一根開盤買，持有 1 天（下一根開盤賣；若當天收盤又 < 0.2 就續抱）
P4 開盤大跌反轉：日盤 08:46–09:15 報酬 ≤ −2σ（前 60 天同時段）→ 09:16 開盤買，13:44 開盤賣（結算日 12:30 起出場）；無停損
日 K＝期交所一個交易日（前一晚夜盤＋日盤），收盤 13:45；下一根開盤＝夜盤 15:00 第一分鐘開盤。
成本：微台手續費＋期交稅；市價單每邊滑價 5 點（含在成交價）。

寫死檔沒寫、程式採用的細節（報告揭露）：
  (1) 損益換回「原始點數」：調整後價格差 ÷（進場那一分鐘 調整後 ÷ 原始），避免換月比例把早年點數放大
  (2) 日 K 策略持倉跨結算日：每跨一次加一次換倉成本（手續費＋稅＋兩邊滑價），判定用含換倉成本；另列不含
  (3) P3 連續訊號續抱，不重複進出
  (4) 隨機對照：同年、同日夜盤、同持有根數；日 K 在隨機交易日的下一根開盤進場；P4 在同年隨機交易日 09:16 進、13:44 出
執行：
  python -I -X utf8 scripts/research/rebound_20261127/public_screen.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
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
from step4_backtest import cost_pts, settlement_days  # noqa: E402

LOCK = "PUBLIC_SCREEN_STEP4_criteria_LOCKED_20261128_1259.md"
SLIP, T_REQ, N_RAND, SEED = 5.0, 2.24, 1000, 20261128
START, MAIN0, RECENT0 = dt.date(2016, 6, 1), "2018-01-01", "2025-01-01"


def check_lock(base):
    info = json.loads((base / "public_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if info["file"] != LOCK or sha != info["sha256"]:
        raise SystemExit(f"寫死檔 SHA 不符，拒跑：{sha}")
    return sha


def fee(a, b):
    return cost_pts("TMF", a, b) - 2 * SLIP


def load(src):
    ts, O, H, L, C, V, sess, sidx = VR.load(src, START, dt.date(2026, 11, 25), day_only=False)
    Craw = C.copy()
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    t64 = np.array(ts, dtype="datetime64[m]")
    sess = np.asarray(sess)
    sh = np.where(sess == 1, t64 - np.timedelta64(6, "h"), t64)
    day = sh.astype("datetime64[D]")
    ddays = np.unique(day[sess == 0])
    j = np.searchsorted(ddays, day, side="left")
    j = np.where(sess == 1, np.searchsorted(ddays, day, side="right"), j)
    j = np.minimum(j, len(ddays) - 1)
    tdate = ddays[j]
    settle = sorted(settlement_days([pd.Timestamp(x).date() for x in ddays]))
    hhmm = (t64 - t64.astype("datetime64[D]")).astype(int)
    hhmm = (hhmm // 60) * 100 + hhmm % 60
    return {"ts": t64, "O": O, "H": H, "L": L, "C": C, "Craw": Craw, "sess": sess, "tdate": tdate, "hhmm": hhmm,
            "settle": np.array([np.datetime64(s) for s in settle], dtype="datetime64[D]")}


def daily(m):
    key = m["tdate"].astype(np.int64)
    st = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    en = np.r_[st[1:] - 1, len(key) - 1]
    return {"i0": st, "i1": en, "date": m["tdate"][st], "O": m["O"][st], "H": np.maximum.reduceat(m["H"], st),
            "L": np.minimum.reduceat(m["L"], st), "C": m["C"][en]}


def rsi_wilder(c, n=2):
    d = np.diff(c, prepend=np.nan)
    up, dn = np.where(d > 0, d, 0.0), np.where(d < 0, -d, 0.0)
    au = pd.Series(up).ewm(alpha=1 / n, adjust=False).mean().values
    ad = pd.Series(dn).ewm(alpha=1 / n, adjust=False).mean().values
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = au / ad
    r = 100 - 100 / (1 + rs)
    r[ad == 0] = 100.0
    return r


def raw_ratio(m, k):
    return m["C"][k] / m["Craw"][k]


def make_trade(m, name, k_in, k_out, n_settle):
    E = m["O"][k_in] + SLIP
    X = m["O"][k_out] - SLIP
    ratio = raw_ratio(m, k_in)
    Er, Xr = E / ratio, X / ratio
    f = fee(Er, Xr)
    roll = n_settle * (fee(Er, Er) + 2 * SLIP)
    gross = (X - E) / ratio
    return {"strategy": name, "entry_time": str(pd.Timestamp(m["ts"][k_in])), "exit_time": str(pd.Timestamp(m["ts"][k_out])),
            "year": int(str(m["tdate"][k_in])[:4]), "k_in": int(k_in), "k_out": int(k_out), "entry_raw": float(Er), "exit_raw": float(Xr),
            "gross": float(gross), "fee": float(f), "roll_cost": float(roll), "n_settle": int(n_settle),
            "pnl_noroll": float(gross - f), "pnl": float(gross - f - roll),
            "days_gap_max": float(np.diff(m["ts"][k_in:k_out + 1]).astype(int).max() / 1440) if k_out > k_in else 0.0}


def n_settle_between(m, k_in, k_out):
    d0, d1 = m["tdate"][k_in], m["tdate"][k_out]
    return int(((m["settle"] >= d0) & (m["settle"] < d1)).sum())


def run_daily(m, b, name):
    C, H, L = b["C"], b["H"], b["L"]
    n = len(C)
    sma200 = pd.Series(C).rolling(200).mean().values
    sma5 = pd.Series(C).rolling(5).mean().values
    if name == "P1":
        rsi = rsi_wilder(C, 2)
        ent = (C > sma200) & (rsi < 10)
        ex = C > sma5
    elif name == "P2":
        mn7 = pd.Series(C).rolling(7).min().values
        mx7 = pd.Series(C).rolling(7).max().values
        ent = (C > sma200) & (C <= mn7)
        ex = C >= mx7
    else:
        rng = H - L
        ibs = np.where(rng > 0, (C - L) / np.where(rng > 0, rng, 1), 0.5)
        ent = ibs < 0.2
        ex = ~ent
    start = np.searchsorted(b["date"], np.datetime64(MAIN0))
    trades, pos, j_in = [], False, None
    for t in range(max(start - 1, 200), n - 1):
        if not pos and ent[t] and b["date"][t + 1] >= np.datetime64(MAIN0):
            pos, j_in = True, t + 1
            continue
        if pos and ex[t] and t + 1 > j_in:
            k_in, k_out = b["i0"][j_in], b["i0"][t + 1]
            trades.append(make_trade(m, name, k_in, k_out, n_settle_between(m, k_in, k_out)) | {"hold_bars": int(t + 1 - j_in)})
            pos = False
    return pd.DataFrame(trades)


def run_p4(m, b):
    rows, sig = [], []
    # 每個交易日日盤 08:46（開盤分鐘）與 09:15 收盤
    for j in range(len(b["i0"])):
        i0, i1 = b["i0"][j], b["i1"][j]
        hh = m["hhmm"][i0:i1 + 1]
        dsess = np.flatnonzero((m["sess"][i0:i1 + 1] == 0))
        if not len(dsess):
            sig.append(np.nan); rows.append(None); continue
        a = i0 + dsess[0]
        k915 = np.flatnonzero((hh == 915) & (m["sess"][i0:i1 + 1] == 0))
        k916 = np.flatnonzero((hh == 916) & (m["sess"][i0:i1 + 1] == 0))
        if m["hhmm"][a] != 846 or not len(k915) or not len(k916):
            sig.append(np.nan); rows.append(None); continue
        r = math.log(m["C"][i0 + k915[0]] / m["O"][a])
        is_set = np.isin(b["date"][j], m["settle"])
        tgt = 1230 if is_set else 1344
        kx = np.flatnonzero((hh >= tgt) & (m["sess"][i0:i1 + 1] == 0))
        sig.append(r)
        rows.append((i0 + k916[0], i0 + kx[0] if len(kx) else None))
    sig = np.array(sig, float)
    sd = pd.Series(sig).rolling(60, min_periods=40).std().shift(1).values
    trades = []
    for j in range(len(sig)):
        if b["date"][j] < np.datetime64(MAIN0) or rows[j] is None or rows[j][1] is None or not np.isfinite(sd[j]):
            continue
        if sig[j] <= -2 * sd[j]:
            k_in, k_out = rows[j]
            trades.append(make_trade(m, "P4", k_in, k_out, 0) | {"hold_bars": 0, "z": float(sig[j] / sd[j])})
    return pd.DataFrame(trades), rows


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None


def wilson_lo(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    return float((p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n))


def random_daily(m, b, tr, rng):
    yrs = pd.to_datetime(b["date"]).year.values
    means = np.empty(N_RAND)
    for rep in range(N_RAND):
        pn = []
        for _, r in tr.iterrows():
            h = max(int(r.hold_bars), 1)
            pool = np.flatnonzero((yrs == r.year) & (np.arange(len(yrs)) + h < len(yrs)))
            j = int(rng.choice(pool))
            k_in, k_out = b["i0"][j], b["i0"][j + h]
            pn.append(make_trade(m, "R", k_in, k_out, n_settle_between(m, k_in, k_out))["pnl"])
        means[rep] = np.mean(pn)
    return means


def random_p4(m, b, rows, tr, rng):
    yrs = pd.to_datetime(b["date"]).year.values
    ok = np.array([r is not None and r[1] is not None for r in rows])
    means = np.empty(N_RAND)
    cache = {}
    for rep in range(N_RAND):
        pn = []
        for _, r in tr.iterrows():
            pool = np.flatnonzero(ok & (yrs == r.year))
            j = int(rng.choice(pool))
            if j not in cache:
                cache[j] = make_trade(m, "R", rows[j][0], rows[j][1], 0)["pnl"]
            pn.append(cache[j])
        means[rep] = np.mean(pn)
    return means


def summarise(tr, rnd):
    s = {"n": int(len(tr))}
    if not len(tr):
        return s
    rec = tr[tr.entry_time >= RECENT0]
    w = tr.pnl > 0
    aw, al = tr.pnl[w].mean(), -tr.pnl[~w].mean()
    s.update({"mean": float(tr.pnl.mean()), "t": tstat(tr.pnl), "mean_noroll": float(tr.pnl_noroll.mean()), "t_noroll": tstat(tr.pnl_noroll),
              "recent": {"n": int(len(rec)), "mean": float(rec.pnl.mean()) if len(rec) else None, "t": tstat(rec.pnl) if len(rec) > 2 else None},
              "win": float(w.mean()), "win_lo95": wilson_lo(int(w.sum()), len(tr)), "avg_win": float(aw), "avg_loss": float(al),
              "breakeven_win": float(al / (aw + al)) if aw + al > 0 else None,
              "worst": float(tr.pnl.min()), "best": float(tr.pnl.max()),
              "by_year": {int(y): {"n": int(len(g)), "mean": float(g.pnl.mean()), "sum": float(g.pnl.sum())} for y, g in tr.groupby("year")},
              "c2020_03": float(tr[tr.entry_time.str.startswith("2020-03")].pnl.sum()),
              "c2025_04": float(tr[tr.entry_time.str.startswith("2025-04")].pnl.sum()),
              "holiday_cross": int((tr.days_gap_max > 3).sum()),
              "stress10": {"mean": float((tr.pnl - 2 * (10 - SLIP) * (1 + tr.n_settle)).mean())},
              "rand": {"p95": float(np.percentile(rnd, 95)), "median": float(np.median(rnd)), "pct_rank": float((rnd < tr.pnl.mean()).mean())}})
    eq = tr.pnl.cumsum()
    s["mdd"] = float((eq.cummax() - eq).max())
    obs = len(tr) < 30
    checks = [(s["mean"] > 0 and (s["t"] or 0) >= T_REQ, f"每筆 > 0 且 t ≥ {T_REQ}"),
              ((s["recent"]["mean"] or -1) > 0, "2025–26 每筆 > 0"),
              (s["mean"] > s["rand"]["p95"], "勝過 95% 隨機"),
              (s["stress10"]["mean"] > 0, "滑價 10 點仍 > 0")]
    s["verdict"] = {"pass": bool(all(c for c, _ in checks) and not obs), "observe": bool(obs),
                    "why": [("✔ " if c else "✘ ") + nm for c, nm in checks]}
    return s


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "public_out"
    m = load(src)
    b = daily(m)
    rng = np.random.default_rng(SEED)
    res = {"lock_sha256": sha, "strategies": {}}
    for name in ("P1", "P2", "P3"):
        tr = run_daily(m, b, name)
        tr.to_csv(out / f"trades_{name}.csv", index=False, encoding="utf-8-sig")
        s = summarise(tr, random_daily(m, b, tr, rng))
        res["strategies"][name] = s
        print(name, s["n"], round(s.get("mean", 0), 1), s.get("t"), s.get("recent"), s.get("verdict"), flush=True)
    tr, rows = run_p4(m, b)
    tr.to_csv(out / "trades_P4.csv", index=False, encoding="utf-8-sig")
    s = summarise(tr, random_p4(m, b, rows, tr, rng))
    res["strategies"]["P4"] = s
    print("P4", s["n"], round(s.get("mean", 0), 1), s.get("t"), s.get("recent"), s.get("verdict"), flush=True)
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
