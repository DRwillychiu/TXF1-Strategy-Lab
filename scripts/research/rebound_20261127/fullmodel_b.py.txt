"""1 分 K 全資料模型 B：急殺後的低點存活率、價位、日曆、波動環境（11/28 Willy：1 分線資料 100% 拿出來研究）。只描述。

資料：台指期 1 分 K 2017-05～2026-11（日盤＋夜盤）；事件與反彈確認來自 sequence.py（2018 起）。
M5 低點存活率：15K、45K 第一段急殺後，追蹤最新低點；當「低點已守住 τ 分鐘」且「已彈 b 個 D1」時，
   這個低點到 48 根結束都沒被跌破的機率。鏡像對照＝急漲事件（z ≥ +2）的最新高點，同一套算法。
M6 價位：反彈確認時，低點離「前一交易日低點、前一交易日收盤、本盤開盤價、本盤 VWAP、20 日低點、整數 100／500 點」多近
M7 日曆：星期、月結算日、週三、日盤開盤 30 分、日盤最後 30 分、夜盤 21:30–23:00、夜盤 01:00 後、連假前、月底 3 天
M8 波動環境：前一日波動在近 250 日的百分位、5 日／60 日波動比、當天開盤跳空大小
M6–M8 都看「成功率比隨機基準多幾個百分點」（成功＝先漲 D1/2，基準＝距離/(距離+D1/2)），
   該組 vs 其他；分 2018–24 與 2025–26；日期叢集標準誤
輸出：fm_out/model_b.json
執行：python -I -X utf8 scripts/research/rebound_20261127/fullmodel_b.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asym as AS  # noqa: E402
import vregime as VR  # noqa: E402
from step4_backtest import settlement_days  # noqa: E402

TFS = [5, 15, 30, 45, 60]
HB = 48
TAUS = [1, 3, 5, 10, 20, 30, 60]
BS = [0.25, 0.5, 0.75, 1.0]


def cl_diff(ex, g, day):
    """組內平均 − 組外平均，日期叢集標準誤（線性化）"""
    ex, g = np.asarray(ex, float), np.asarray(g, bool)
    if g.sum() < 30 or (~g).sum() < 30:
        return None
    _, inv = np.unique(day, return_inverse=True)
    m1, m0 = ex[g].mean(), ex[~g].mean()
    n1, n0 = g.sum(), (~g).sum()
    u = np.where(g, (ex - m1) / n1, -(ex - m0) / n0)
    s = np.bincount(inv, u)
    se = float(np.sqrt((s ** 2).sum()))
    return {"n": int(n1), "d": float(m1 - m0), "se": se, "z": float((m1 - m0) / se) if se > 0 else None, "g": float(m1)}


def survival(m, T, sign):
    """sign=+1 急殺（追最新低點）；−1 急漲鏡像（追最新高點，價格取負號）"""
    H0, L0, C0 = m["H"], m["L"], m["C"]
    if sign > 0:
        H, L, C = H0, L0, C0
    else:
        H, L, C = -L0, -H0, -C0
    b, bpd = AS.bars(m, T)
    nb = len(b["C"])
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z = np.full(nb, np.nan)
    z[4:] = sign * (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    ev = VR.events(z, 2.0, 4)
    ev = ev[(ev >= 5) & (ev + 2 < nb) & (b["tend"][ev] >= np.datetime64("2018-01-01"))]
    gap = np.r_[0, np.diff(m["ts"]).astype(np.int64)]
    cnt = {(t, bb): [0, 0] for t in TAUS for bb in BS}
    cnt_by = {p: {(t, bb): [0, 0] for t in TAUS for bb in BS} for p in (1, 2)}
    for t in ev:
        k_ev = b["i1"][t]
        w0 = b["i0"][t - 3]
        bC4 = C[b["i1"][t - 4]]
        seg = H[w0:k_ev + 1]
        HI = max(bC4, seg.max())
        k_hi = b["i1"][t - 4] if bC4 >= seg.max() else w0 + int(np.argmax(seg))
        LO1 = L[k_hi:k_ev + 1].min()
        k_lo1 = k_hi + int(np.argmin(L[k_hi:k_ev + 1]))
        D1 = HI - LO1
        if D1 <= 0:
            continue
        k_end = b["i1"][min(t + HB, nb - 1)]
        g = np.flatnonzero(gap[k_ev + 1:k_end + 1] > 720)
        if len(g):
            k_end = k_ev + int(g[0])
        if k_end <= k_ev + 2:
            continue
        p = 2 if str(m["ts"][k_ev])[:4] in ("2025", "2026") else 1
        LL = L[k_ev + 1:k_end + 1]
        rl = np.minimum.accumulate(np.r_[LO1, LL])[1:]
        # 最新低點設定的時間
        newlow = np.r_[LL[0] < LO1, LL[1:] < rl[:-1]]
        idx = np.arange(len(LL))
        last_set = np.maximum.accumulate(np.where(newlow, idx, -1))
        held = np.where(last_set >= 0, idx - last_set, idx + (k_ev + 1 - k_lo1))
        bounce = (C[k_ev + 1:k_end + 1] - rl) / D1
        # 之後是否再破低：未來最低 < 當下 rl
        fut_min = np.r_[np.minimum.accumulate(LL[::-1])[::-1][1:], np.inf]
        final = fut_min >= rl
        for tt in TAUS:
            for bb in BS:
                hit = np.flatnonzero((held >= tt) & (bounce >= bb))
                if len(hit):
                    f = bool(final[hit[0]])
                    cnt[(tt, bb)][0] += 1; cnt[(tt, bb)][1] += f
                    cnt_by[p][(tt, bb)][0] += 1; cnt_by[p][(tt, bb)][1] += f
    fmt = lambda c: {f"{t}_{bb}": [c[(t, bb)][0], round(c[(t, bb)][1] / c[(t, bb)][0], 4) if c[(t, bb)][0] else None] for t in TAUS for bb in BS}
    return {"n_ev": int(len(ev)), "all": fmt(cnt), "p1": fmt(cnt_by[1]), "p2": fmt(cnt_by[2])}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "fm_out"
    out.mkdir(exist_ok=True)
    m = AS.load(src)
    _, _, _, _, _, V, _, _ = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    O, H, L, C, Craw, ts, sess = m["O"], m["H"], m["L"], m["C"], m["Craw"], m["ts"], m["sess"]
    n = len(C)
    res = {"M5": {}, "M678": {}}
    print("M5", flush=True)
    for T in (15, 45):
        res["M5"][f"{T}_plunge"] = survival(m, T, +1)
        res["M5"][f"{T}_mirror"] = survival(m, T, -1)
    # 交易日（夜盤歸下一個日盤）
    sh = np.where(sess == 1, ts - np.timedelta64(6, "h"), ts)
    cal = sh.astype("datetime64[D]")
    ddays = np.unique(cal[sess == 0])
    tj = np.where(sess == 1, np.searchsorted(ddays, cal, side="right"), np.searchsorted(ddays, cal, side="left"))
    tj = np.minimum(tj, len(ddays) - 1)
    last = np.r_[np.flatnonzero(np.diff(tj) != 0), n - 1]
    first = np.r_[0, last[:-1] + 1]
    dj = tj[last]
    dLow = pd.Series(np.minimum.reduceat(L, first), index=dj)
    dClose = pd.Series(C[last], index=dj)
    lc = np.log(C)
    r1 = np.r_[np.nan, np.diff(lc)]
    r1[np.r_[10 ** 6, np.diff(ts).astype(np.int64)] > 60] = np.nan
    dvol = pd.Series(r1).groupby(tj).std()
    prevLow = dLow.shift(1).reindex(range(len(ddays))).values
    prevClose = dClose.shift(1).reindex(range(len(ddays))).values
    low20 = dLow.rolling(20).min().shift(1).reindex(range(len(ddays))).values
    pv = dvol.shift(1)
    vpct = pv.rolling(250, min_periods=120).apply(lambda x: (x[:-1] < x[-1]).mean() if len(x) > 1 else np.nan, raw=True).reindex(range(len(ddays))).values
    vtrend = (pv.rolling(5).mean() / pv.rolling(60).mean()).reindex(range(len(ddays))).values
    # 本盤開盤價、VWAP
    sstart = np.r_[True, (np.diff(sess) != 0) | (np.diff(ts).astype(np.int64) > 120)]
    sid = np.cumsum(sstart) - 1
    sopen = O[np.flatnonzero(sstart)][sid]
    tp = (H + L + C) / 3
    cpv = pd.Series(tp * V).groupby(sid).cumsum().values
    cv = pd.Series(V).groupby(sid).cumsum().values
    vwap = np.where(cv > 0, cpv / np.where(cv > 0, cv, 1), C)
    # 當天日盤開盤跳空（相對前一交易日收盤，÷ 前一日 1 分 σ × √300）
    day_open = pd.Series(O[(sess == 0) & sstart], index=tj[(sess == 0) & sstart])
    day_open = day_open[~day_open.index.duplicated()].reindex(range(len(ddays))).values
    gapz = (np.log(day_open) - np.log(prevClose)) / (pv.reindex(range(len(ddays))).values * np.sqrt(300))
    settle = settlement_days([pd.Timestamp(x).date() for x in ddays])
    is_settle = np.array([pd.Timestamp(x).date() in settle for x in ddays])
    nxt_gap = np.r_[np.diff(ddays).astype(np.int64), 1]
    pre_hol = nxt_gap > 3
    mon = ddays.astype("datetime64[M]")
    month_end = np.r_[mon[3:] != mon[:-3], [True, True, True]]
    wd = (ddays.astype("datetime64[D]").view("int64") - 4) % 7          # 0=週一
    print("M678", flush=True)
    for T in TFS:
        tr = pd.read_csv(base / "seq_out" / f"triggers_{T}.csv", encoding="utf-8-sig")
        tr = tr[tr.result != "none"].reset_index(drop=True)
        tt = np.array(pd.to_datetime(tr.time).values, dtype="datetime64[m]")
        k = np.searchsorted(ts, tt)
        assert np.all(ts[k] == tt)
        a = k - tr.bounce_min.values
        D1 = tr.D1_pts.values * m["ratio"][k]
        rl = L[a]
        d = tj[k]
        ex = (tr.result == "success").astype(float).values - (tr.dist_low_pts / (tr.dist_low_pts + tr.D1_pts / 2)).values
        rawlow = rl / m["ratio"][a]
        hh = (ts[k] - ts[k].astype("datetime64[D]")).astype(int)
        G = {
            "低點離前日低點 ≤0.15 D1": np.abs(rl - prevLow[d]) <= 0.15 * D1,
            "低點跌破前日低點": rl < prevLow[d],
            "低點離前日收盤 ≤0.15 D1": np.abs(rl - prevClose[d]) <= 0.15 * D1,
            "低點離本盤開盤 ≤0.15 D1": np.abs(rl - sopen[k]) <= 0.15 * D1,
            "確認時價格在 VWAP 之上": C[k] > vwap[k],
            "低點離 VWAP ≥1 D1": (vwap[k] - rl) >= D1,
            "低點跌破 20 日低點": rl < low20[d],
            "低點離整數 100 點 ≤5 點": np.abs(rawlow - np.round(rawlow / 100) * 100) <= 5,
            "低點離整數 500 點 ≤10 點": np.abs(rawlow - np.round(rawlow / 500) * 500) <= 10,
            "週一": wd[d] == 0, "週三": wd[d] == 2, "週五": wd[d] == 4,
            "月結算日": is_settle[d], "連假前": pre_hol[d], "月底 3 天": month_end[d],
            "日盤開盤 30 分（08:45–09:15）": (sess[k] == 0) & (hh < 9 * 60 + 15),
            "日盤最後 30 分（13:15 後）": (sess[k] == 0) & (hh >= 13 * 60 + 15),
            "夜盤 21:30–23:00": (sess[k] == 1) & (hh >= 21 * 60 + 30) & (hh < 23 * 60),
            "夜盤 01:00 後": (sess[k] == 1) & (hh < 5 * 60 + 1),
            "前日波動百分位 ≥80": vpct[d] >= 0.8,
            "前日波動百分位 ≤20": vpct[d] <= 0.2,
            "5 日/60 日波動 ≥1.3": vtrend[d] >= 1.3,
            # 夜盤屬於下一個交易日，當天日盤開盤還沒發生 → 只用日盤的確認（避免前視）
            "日盤：開盤跳空 ≤ −1σ": (sess[k] == 0) & (gapz[d] <= -1),
            "日盤：開盤跳空 ≥ +1σ": (sess[k] == 0) & (gapz[d] >= 1),
        }
        yr = tr.year.values
        day = d
        rows = {}
        for nm, g in G.items():
            g = np.nan_to_num(np.asarray(g, float)).astype(bool)
            u = (sess[k] == 0) if nm.startswith("日盤：") else np.ones(len(g), bool)   # 日盤專屬特徵只和日盤比
            rows[nm] = {"in": cl_diff(ex[u & (yr <= 2024)], g[u & (yr <= 2024)], day[u & (yr <= 2024)]),
                        "oos": cl_diff(ex[u & (yr >= 2025)], g[u & (yr >= 2025)], day[u & (yr >= 2025)])}
        res["M678"][str(T)] = rows
        print(T, len(tr), flush=True)
    res["meta"] = {"n_groups": len(G), "n_tests": len(G) * len(TFS)}
    (out / "model_b.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print("done", flush=True)


if __name__ == "__main__":
    main()
