"""1 分 K 全資料模型 A（11/28 Willy：現有 1 分線資料 100% 拿出來研究，推導潛在數據模型）。只描述。

資料：台指期 1 分 K 2000-01～2026-11（2017-05 前只有日盤）；換月乘比例調整。內外盤量、筆數欄位全為 0，不可用。
期間：P0＝2000～2017-05-14（日盤）、P1＝2017-05-15～2024、P2＝2025～2026（樣本外）。
尺度：σ＝前一交易日 1 分報酬標準差；過去 w 分報酬 z_w＝r_w ÷ (σ√w)；未來 h 分報酬 f_h＝r_h ÷ (σ√h)。不跨盤別。
M1 報酬回應曲面：z_w 分 7 組 → 未來 f_h 平均（σ 單位）與點數；w、h ∈ {5,15,30,60,120,240}
M2 量價交互：z_w ≤ −2（及 ≥ +2 鏡像）時，依視窗內量（÷ 同時段平常）分 3 組，看未來報酬
M3 變異數比 VR(q)：日盤每年；<1＝均值回歸、>1＝趨勢
M4 餘震：主震＝15 分報酬 z ≤ −3（間隔 ≥ 60 分取第一筆）；之後 1～240 分大幅 1 分 K（|r|/σ ≥ 4）的發生率 ÷ 同時段平常發生率；
   下跌餘震 vs 上漲餘震；波動（|r|/σ）衰減；冪次 p（Omori）；主震後 15～240 分再出現主震的機率 vs 隨機分鐘
輸出：fm_out/model_a.json
執行：python -I -X utf8 scripts/research/rebound_20261127/fullmodel_a.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas2 as A2  # noqa: E402

WS = [5, 15, 30, 60, 120, 240]
ZB = [-np.inf, -3, -2, -1, 1, 2, 3, np.inf]


def cl_mean(y, mask, day):
    """平均與依日期叢集的標準誤"""
    y = y[mask]
    d = day[mask]
    if len(y) < 30:
        return None, None, int(len(y))
    _, inv = np.unique(d, return_inverse=True)
    s = np.bincount(inv, y)
    c = np.bincount(inv)
    mu = s.sum() / c.sum()
    se = np.sqrt(((s - mu * c) ** 2).sum()) / c.sum()
    return float(mu), float(se), int(len(y))


def first_of_clusters(cand, seg, gapmin=60):
    out, last = [], None
    for i in cand:
        if last is None or i - last >= gapmin or seg[i] != seg[last]:
            out.append(i)
            last = i
    return np.array(out, dtype=int)


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "fm_out"
    out.mkdir(exist_ok=True)
    m = A2.load(src)
    C, V, ts, sess, tday, Craw = m["C"], m["V"], m["ts"], m["sess"], m["tday"], m["Craw"]
    n = len(C)
    seg = np.cumsum(m["gap"] > 60)
    lc = np.log(C)
    r1 = np.r_[np.nan, np.diff(lc)]
    r1[m["gap"] > 60] = np.nan
    dsd = pd.Series(r1).groupby(tday).std().values
    sd_prev = np.r_[np.nan, dsd[:-1]][tday]
    sd_prev = np.where(sd_prev > 0, sd_prev, np.nan)                 # 早年少數整天沒動的日子
    yr = ts.astype("datetime64[Y]").astype(int) + 1970
    per = np.where(ts < np.datetime64("2017-05-15"), 0, np.where(yr <= 2024, 1, 2))
    hm = (ts - ts.astype("datetime64[D]")).astype(int)
    key = sess * 10000 + hm
    vb = pd.DataFrame({"k": key, "v": V}).groupby("k")["v"].transform(lambda s: s.shift(1).rolling(20, min_periods=10).median()).values
    idx = np.arange(n)
    res = {"M1": {}, "M2": {}, "M3": {}, "M4": {}}
    Z, F, FP = {}, {}, {}
    for w in WS:
        j = idx - w
        ok = (j >= 0) & (seg[np.maximum(j, 0)] == seg)
        Z[w] = np.where(ok, (lc - lc[np.maximum(j, 0)]) / (sd_prev * np.sqrt(w)), np.nan)
    for h in WS:
        j = idx + h
        ok = (j < n) & (seg[np.minimum(j, n - 1)] == seg)
        fr = lc[np.minimum(j, n - 1)] - lc
        F[h] = np.where(ok, fr / (sd_prev * np.sqrt(h)), np.nan)
        FP[h] = np.where(ok, fr * Craw, np.nan)
    print("M1", flush=True)
    for w in WS:
        zb = np.digitize(Z[w], ZB[1:-1])
        for h in WS:
            for p in (0, 1, 2):
                cell = []
                for b in range(7):
                    mk = (per == p) & (zb == b) & np.isfinite(Z[w]) & np.isfinite(F[h])
                    mu, se, nn = cl_mean(F[h], mk, tday)
                    mp, sp, _ = cl_mean(FP[h], mk, tday)
                    cell.append({"n": nn, "mu": mu, "se": se, "pts": mp, "pts_se": sp})
                mk = (per == p) & np.isfinite(Z[w]) & np.isfinite(F[h])
                x, y = Z[w][mk], F[h][mk]
                slope = float(np.cov(x, y)[0, 1] / np.var(x)) if len(x) > 100 else None
                res["M1"][f"w{w}_h{h}_p{p}"] = {"bins": cell, "slope": slope}
    print("M2", flush=True)
    for w in (15, 60):
        vs = pd.Series(V).rolling(w).sum().values
        vbs = pd.Series(vb).rolling(w).sum().values
        lvr = np.log((vs + 1) / (vbs + 1))
        for side, cond in (("down", Z[w] <= -2), ("up", Z[w] >= 2)):
            base_mk = cond & (per == 1) & np.isfinite(lvr)
            cuts = np.quantile(lvr[base_mk], [1 / 3, 2 / 3])
            tb = np.digitize(lvr, cuts)
            for h in (15, 60, 240):
                for p in (0, 1, 2):
                    cell = []
                    for t in range(3):
                        mk = cond & (per == p) & (tb == t) & np.isfinite(F[h]) & np.isfinite(lvr)
                        mu, se, nn = cl_mean(F[h], mk, tday)
                        mp, sp, _ = cl_mean(FP[h], mk, tday)
                        cell.append({"n": nn, "mu": mu, "se": se, "pts": mp, "pts_se": sp})
                    res["M2"][f"{side}_w{w}_h{h}_p{p}"] = {"cuts": [float(np.exp(c)) for c in cuts], "terc": cell}
    print("M3", flush=True)
    day_mk = sess == 0
    for y in sorted(set(yr[day_mk].tolist())):
        mk = day_mk & (yr == y) & np.isfinite(r1)
        rr, dd = r1[mk], tday[mk]
        v1 = np.var(rr)
        df = pd.DataFrame({"d": dd, "r": rr})
        cc = df.groupby("d").cumcount().values
        row = {}
        for q in (5, 15, 30, 60, 120, 240):
            df["blk"] = cc // q
            g = df.groupby(["d", "blk"])["r"].agg(["sum", "count"])
            g = g[g["count"] == q]
            row[str(q)] = float(np.var(g["sum"].values) / (q * v1)) if len(g) > 50 else None
        res["M3"][str(y)] = {"vr": row, "ac1": float(pd.Series(rr).autocorr(1))}
    print("M4", flush=True)
    a1 = np.abs(r1) / sd_prev
    big_dn = (r1 / sd_prev <= -4).astype(float)
    big_up = (r1 / sd_prev >= 4).astype(float)
    gk = pd.Series(per * 100000 + key)
    bd_rate = pd.Series(big_dn).groupby(gk).transform("mean").values
    bu_rate = pd.Series(big_up).groupby(gk).transform("mean").values
    a_rate = pd.Series(a1).groupby(gk).transform("mean").values
    z15 = Z[15]
    mains = first_of_clusters(np.flatnonzero(z15 <= -3), seg)
    mains_u = first_of_clusters(np.flatnonzero(z15 >= 3), seg)
    taus = np.arange(1, 241)
    for nm, MS, again_cond in (("down", mains, z15 <= -3), ("up", mains_u, z15 >= 3)):
        for p in (0, 1, 2):
            ms = MS[per[MS] == p]
            J = ms[:, None] + taus[None, :]
            Jc = np.minimum(J, n - 1)
            okk = (J < n) & (seg[Jc] == seg[ms][:, None])

            def ratio(obs, exp):
                o = np.where(okk, obs[Jc], np.nan)
                e = np.where(okk, exp[Jc], np.nan)
                return (np.nansum(o, 0) / np.nansum(e, 0)).round(3).tolist()
            zz = np.where(okk, again_cond[Jc], False)
            res["M4"][f"{nm}_p{p}"] = {"n": int(len(ms)), "dn_ratio": ratio(big_dn, bd_rate), "up_ratio": ratio(big_up, bu_rate),
                                      "vol_ratio": ratio(a1, a_rate), "again_15_240": float(zz[:, 14:].any(1).mean())}
    rng = np.random.default_rng(1128)
    for p in (0, 1, 2):
        pool = np.flatnonzero((per == p) & np.isfinite(z15))
        rs = rng.choice(pool, 20000, replace=False)
        J = np.minimum(rs[:, None] + taus[None, :], n - 1)
        okk = seg[J] == seg[rs][:, None]
        res["M4"][f"rand_p{p}"] = {"again_dn_15_240": float(np.where(okk, z15[J] <= -3, False)[:, 14:].any(1).mean()),
                                   "again_up_15_240": float(np.where(okk, z15[J] >= 3, False)[:, 14:].any(1).mean())}
    t = taus.astype(float)
    for k_, v in list(res["M4"].items()):
        if "vol_ratio" in v:
            ex = np.array(v["vol_ratio"]) - 1
            mk = (t >= 5) & (ex > 0)
            if mk.sum() > 20:
                v["omori_p"] = float(-np.polyfit(np.log(t[mk]), np.log(ex[mk]), 1)[0])
                half = np.flatnonzero(ex <= ex[0] / 2)
                v["half_life_min"] = int(taus[half[0]]) if len(half) else None
    res["meta"] = {"n_rows": int(n), "per_rows": [int((per == p).sum()) for p in (0, 1, 2)],
                   "n_mains": int(len(mains)), "n_mains_up": int(len(mains_u))}
    (out / "model_a.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print("done", res["meta"], flush=True)


if __name__ == "__main__":
    main()
