"""第 3 步：推導性質所需的計算。

只用兩種東西：
  (1) 2000–2017 前置資料（讀到第一筆 2018 年資料就停止；Willy 11/27 裁決 ev_20261127174249_16a8）
  (2) 模型公式＋情境參數（現在的指數、成交量、ETF 規模，全部標「待確認」或「情境」）
不讀 2018 以後任何一根 K 棒；樣本內 2018–2023、樣本外 2024–2026 留給第 4 步，考題寫死後才看。

計算項目（每項對應第 3 步文件的一節）：
  P1  市場統計特性：偏態、峰態、左尾指數（Hill）、超過 k 個標準差的實際次數 vs 常態、波動叢聚、槓桿效應
  P2  變異數比（Lo–MacKinlay）：日線、日盤 5 分 K，判斷各時間尺度是均值回歸還是動能
  P3  連鎖賣壓（Hawkes 代理）：1 分 K 極端波動的自我激發比例、衰減時間、分支比
  P4  流動性表徵：大跌日前後的成交量、Amihud 非流動性、Corwin–Schultz 價差、實現波動
  P5  執行成本代理：開盤第一根、收盤最後一根 1 分 K 的振幅
  P6  平方根衝擊律：B 機制（ETF 收盤再平衡）預測的暫時衝擊與回補點數（情境）
  P7  檢定力：給定事件數，最小可偵測效果（點數）
  P8  多重檢定門檻：Harvey–Liu–Zhu t≥3、Deflated Sharpe 的期望最大值
  P9  OU 過程的停利停損勝率 vs 隨機漫步
  P10 半衰期時間停損、Wald 序貫檢定門檻
  P11 對立方攻擊與尾部風險：報酬集中度、偏態、ES、口數上限示意

執行：
  python -I -X utf8 scripts/research/rebound_20261127/step3_properties_calc.py ^
      .cache/quotes_merged/TXF1_1min_merged_20261125.txt ^
      docs/research/rebound_20261127/step3_out
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

END_YEAR_EXCL = 2018
COST = 10.0                    # 點，來回（每邊 5 點）
P_NOW = 37854.0                # 11/25 15:04 收盤（RANGE_LONG 報告）；只用來把 % 換成點數示意
V_NOW = 66749.0                # 2026 年 TXF1 日盤平均成交口數（第 1 步程式實測，只含近月大台）
AUM_NOW = 1500e8 + 230.8e8     # 00631L＋00632R 規模（新聞轉述，待確認）
ACCOUNT = 150_000.0            # 多方帳戶（專案 CLAUDE.md）
RISK_BUDGET = 0.15             # 盤整 15% 個別層的口徑，只作示意（待 Willy 定）
ND = NormalDist()
EULER_GAMMA = 0.5772156649


# ---------------------------------------------------------------- 讀資料
def load(path: Path):
    day_id, mi, o, h, l, c, v, dates = [], [], [], [], [], [], [], []
    last = None
    k = -1
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            ds = p[0].strip()
            if int(ds[:4]) >= END_YEAR_EXCL:
                break
            t = p[1].strip()
            hhmm = int(t[0:2]) * 100 + int(t[3:5])
            if not (846 <= hhmm <= 1345):
                continue
            if ds != last:
                k += 1
                last = ds
                dates.append(ds)
            hh, mm = divmod(hhmm, 100)
            day_id.append(k)
            mi.append(hh * 60 + mm - 525)
            o.append(float(p[2])); h.append(float(p[3])); l.append(float(p[4]))
            c.append(float(p[5])); v.append(float(p[8]))
    a = lambda x: np.asarray(x, dtype=float)
    return dates, np.asarray(day_id), np.asarray(mi), a(o), a(h), a(l), a(c), a(v)


def acf_pairs(x, day, k):
    """同一天內 lag k 的配對索引。"""
    idx = np.arange(k, len(x))
    same = day[idx] == day[idx - k]
    return idx[same], idx[same] - k


def vr_table(x, day, qs):
    """變異數比 VR(q)＝1＋2Σ(1−k/q)ρ_k，異質變異穩健 z（Lo–MacKinlay 1988）。配對只取同一天內。"""
    x = np.asarray(x, float)
    dev = x - x.mean()
    n = len(x)
    s2 = (dev ** 2).sum()
    rho, delta = {}, {}
    for k in range(1, max(qs)):
        i, j = acf_pairs(x, day, k)
        nk = len(i)
        rho[k] = (np.sum(dev[i] * dev[j]) / nk) / (s2 / n)
        delta[k] = (n / nk) ** 2 * np.sum(dev[i] ** 2 * dev[j] ** 2) / s2 ** 2
    out = []
    for q in qs:
        vr = 1 + 2 * sum((1 - k / q) * rho[k] for k in range(1, q))
        th = sum((2 * (1 - k / q)) ** 2 * delta[k] for k in range(1, q))
        out.append({"q": q, "VR": round(float(vr), 4), "z_robust": round(float((vr - 1) / math.sqrt(th)), 2),
                    "se": round(float(math.sqrt(th)), 4)})
    return out, {k: round(float(r), 4) for k, r in rho.items() if k <= 10}


def cs_spread(hh, ll):
    """Corwin–Schultz (2012) 兩根 K 棒的價差估計，負值設 0。回傳每對的估計值（比例）。"""
    if len(hh) < 2:
        return np.array([])
    b = np.log(hh[:-1] / ll[:-1]) ** 2 + np.log(hh[1:] / ll[1:]) ** 2
    g = np.log(np.maximum(hh[:-1], hh[1:]) / np.minimum(ll[:-1], ll[1:])) ** 2
    k = 3 - 2 * math.sqrt(2)
    alpha = (np.sqrt(2 * b) - np.sqrt(b)) / k - np.sqrt(g / k)
    s = 2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))
    return np.maximum(s, 0.0)


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    dates, day, mi, o, h, l, c, v = load(src)
    nd = len(dates)
    starts = np.r_[0, np.flatnonzero(np.diff(day)) + 1]
    ends = np.r_[starts[1:], len(day)]
    d_open, d_close = o[starts], c[ends - 1]
    d_high = np.maximum.reduceat(h, starts)
    d_low = np.minimum.reduceat(l, starts)
    d_vol = np.add.reduceat(v, starts)
    d_year = np.array([int(x[:4]) for x in dates])
    res = {"data": {"first_day": dates[0], "last_day": dates[-1], "n_days": nd, "n_bars": int(len(day))}}

    # 日報酬與前 20 日標準差（和前置研究相同定義）
    r = np.full(nd, np.nan)
    r[1:] = d_close[1:] / d_close[:-1] - 1
    sig20 = np.full(nd, np.nan)
    for t in range(21, nd):
        sig20[t] = np.std(r[t - 20:t], ddof=1)
    z20 = r / sig20
    gap = np.full(nd, np.nan)
    gap[1:] = d_open[1:] / d_close[:-1] - 1
    gapz = gap / sig20

    # ---------------- P1 統計特性
    rd = r[1:]
    m, sd = rd.mean(), rd.std(ddof=1)
    skew = float(np.mean((rd - m) ** 3) / sd ** 3)
    kurt = float(np.mean((rd - m) ** 4) / sd ** 4 - 3)
    lam = 0.94
    ew = np.full(nd, np.nan)
    ew[21] = np.var(r[1:21], ddof=1)
    for t in range(22, nd):
        ew[t] = lam * ew[t - 1] + (1 - lam) * r[t - 1] ** 2
    zew = r / np.sqrt(ew)
    tails = []
    for kk in (2, 3, 4):
        exp_n = len(rd) * ND.cdf(-kk)
        a_unc = int(np.sum(rd <= -kk * sd))
        a_20 = int(np.nansum(z20 <= -kk))
        n20 = int(np.sum(~np.isnan(z20)))
        a_ew = int(np.nansum(zew <= -kk))
        new = int(np.sum(~np.isnan(zew)))
        tails.append({"k_sigma": kk, "normal_expected_per_4459d": round(exp_n, 1),
                      "actual_unconditional_sigma": a_unc,
                      "actual_rolling20_sigma": a_20, "rolling20_n": n20,
                      "actual_ewma094_sigma": a_ew, "ewma_n": new,
                      "ratio_rolling20_vs_normal": round(a_20 / (n20 * ND.cdf(-kk)), 2),
                      "ratio_ewma_vs_normal": round(a_ew / (new * ND.cdf(-kk)), 2)})

    def hill(losses, frac):
        x = np.sort(losses[losses > 0])[::-1]
        k = int(frac * len(rd))
        return round(float(1 / np.mean(np.log(x[:k] / x[k]))), 2), k
    hill_left = {f"{int(f*1000)/10}%": hill(-rd, f) for f in (0.025, 0.05, 0.10)}
    hill_right = {f"{int(f*1000)/10}%": hill(rd, f) for f in (0.025, 0.05, 0.10)}

    def acf1d(x, lags):
        x = x - x.mean()
        den = np.sum(x ** 2)
        return {k: round(float(np.sum(x[k:] * x[:-k]) / den), 4) for k in lags}
    res["P1_stylized"] = {
        "daily_mean_pct": round(m * 100, 4), "daily_sd_pct": round(sd * 100, 3),
        "skew": round(skew, 3), "excess_kurtosis": round(kurt, 2),
        "tails_vs_normal": tails, "hill_alpha_left_tail": hill_left, "hill_alpha_right_tail": hill_right,
        "acf_r": acf1d(rd, range(1, 11)), "acf_r2": acf1d(rd ** 2, range(1, 11)),
        "acf_band_95": round(1.96 / math.sqrt(len(rd)), 4),
        "leverage_corr_r_t__abs_r_t1": round(float(np.corrcoef(rd[:-1], np.abs(rd[1:]))[0, 1]), 4),
        "leverage_corr_r_t__r2_t1": round(float(np.corrcoef(rd[:-1], rd[1:] ** 2)[0, 1]), 4),
    }

    # ---------------- P2 變異數比
    dvr, dacf = vr_table(rd, np.zeros(len(rd), int), [2, 5, 10, 20])
    # 日盤 5 分 K（08:50 起，每天 59 根報酬，不跨日）
    r5, d5 = [], []
    for s_, e_ in zip(starts, ends):
        mm, cc = mi[s_:e_], c[s_:e_]
        marks = np.arange(5, 301, 5)
        pos = np.searchsorted(mm, marks, side="right") - 1
        if pos[0] < 0 or mm[0] > 5:
            continue
        px = cc[pos]
        rr = px[1:] / px[:-1] - 1
        r5.extend(rr.tolist())
        d5.extend([s_] * len(rr))
    ivr, iacf = vr_table(np.array(r5), np.array(d5), [2, 3, 6, 12, 24, 48])
    for row in ivr:
        row["horizon_min"] = row["q"] * 5
    res["P2_variance_ratio"] = {"daily": dvr, "daily_acf": dacf, "intraday_5m": ivr, "intraday_5m_acf": iacf,
                                "n_5m_returns": len(r5)}

    # Roll 價差（1 分 K 價格變動的一階自我共變異，逐年）
    roll = []
    same = day[1:] == day[:-1]
    dp = (c[1:] - c[:-1])[same]
    yr_dp = d_year[day[1:][same]]
    for y in range(2000, END_YEAR_EXCL):
        x = dp[yr_dp == y]
        dd = day[1:][same][yr_dp == y]
        ok = dd[1:] == dd[:-1]
        cov = float(np.mean((x[1:] - x.mean())[ok] * (x[:-1] - x.mean())[ok]))
        px = float(np.mean(d_close[d_year == y]))
        rs = 2 * math.sqrt(-cov) if cov < 0 else float("nan")
        roll.append({"year": y, "roll_spread_pts": round(rs, 2), "roll_spread_bp": round(rs / px * 1e4, 2),
                     "avg_price": round(px)})
    res["P2_roll_spread_by_year"] = roll

    # ---------------- P3 連鎖賣壓（Hawkes 代理）
    same1 = day[1:] == day[:-1]
    j1 = np.flatnonzero(same1) + 1                     # 有前一根的 1 分 K
    r1 = c[j1] / c[j1 - 1] - 1
    m1 = mi[j1]
    d1 = day[j1]
    absr = np.abs(r1)
    seas = np.zeros(301)
    for k in range(2, 301):
        sel = m1 == k
        seas[k] = absr[sel].mean() if sel.any() else np.nan
    norm = absr / seas[m1]
    dscale = np.bincount(d1, weights=norm, minlength=nd) / np.maximum(np.bincount(d1, minlength=nd), 1)
    prev_scale = np.r_[np.nan, dscale[:-1]]
    zz = norm / prev_scale[d1]
    ok = np.isfinite(zz)
    thr = float(np.quantile(zz[ok], 0.995))
    ext = (zz >= thr) & ok
    p_unc = float(ext[ok].mean())
    ev_day = np.zeros(nd, bool)
    ev_day[np.nan_to_num(z20, nan=0) <= -2] = True
    nm_day = np.zeros(nd, bool)
    nm_day[(np.abs(np.nan_to_num(z20, nan=9)) < 1)] = True
    haw = {}
    for name, dmask in (("all", np.ones(nd, bool)), ("event_z_le_-2", ev_day), ("normal_abs_z_lt_1", nm_day)):
        sub = dmask[d1] & ok
        pu = float(ext[sub].mean())
        rows = []
        for k in range(1, 31):
            idx = np.arange(k, len(ext))
            sd_ = (d1[idx] == d1[idx - k]) & sub[idx] & sub[idx - k]
            cond = ext[idx - k] & sd_
            pc = float(ext[idx][cond].mean()) if cond.sum() > 0 else float("nan")
            rows.append({"lag_min": k, "p_cond": round(pc, 5), "ratio": round(pc / pu, 2) if pu > 0 else None})
        H = sum((r_["p_cond"] - pu) for r_ in rows if not math.isnan(r_["p_cond"]))
        n_branch = H / (1 + H)
        # 衰減時間：ln(ratio−1) 對 lag 1–15 做直線
        ks = np.array([r_["lag_min"] for r_ in rows[:15] if r_["ratio"] and r_["ratio"] > 1])
        ys = np.array([math.log(r_["ratio"] - 1) for r_ in rows[:15] if r_["ratio"] and r_["ratio"] > 1])
        tau = float(-1 / np.polyfit(ks, ys, 1)[0]) if len(ks) >= 3 and np.polyfit(ks, ys, 1)[0] < 0 else float("nan")
        haw[name] = {"p_extreme": round(pu, 5), "n_minutes": int(sub.sum()), "lags": rows,
                     "excess_sum_H": round(H, 4), "branching_ratio_approx": round(n_branch, 3),
                     "decay_tau_min": round(tau, 1), "half_life_min": round(tau * math.log(2), 1)}
    res["P3_hawkes_proxy"] = {"threshold_quantile": 0.995, "threshold_z": round(thr, 2), **haw}

    # ---------------- P4 流動性表徵（大跌日前後）
    rv = np.sqrt(np.bincount(d1, weights=r1 ** 2, minlength=nd))
    cs = np.full(nd, np.nan)
    for t, (s_, e_) in enumerate(zip(starts, ends)):
        sp = cs_spread(h[s_:e_], l[s_:e_])
        if len(sp):
            cs[t] = float(np.mean(sp))
    amihud = np.abs(r) / d_vol
    metrics = {"volume": d_vol, "amihud": amihud, "cs_spread_1m": cs, "realized_vol": rv}
    evs = [t for t in range(31, nd - 6) if z20[t] <= -2]
    prof = {}
    for name, arr in metrics.items():
        prof[name] = {}
        for k in range(-5, 6):
            vals = []
            for t in evs:
                base = np.nanmean(arr[t - 30:t - 10])
                if base > 0 and np.isfinite(arr[t + k]):
                    vals.append(arr[t + k] / base)
            prof[name][k] = round(float(np.median(vals)), 3)
    res["P4_liquidity_event_profile"] = {"n_events": len(evs), "median_ratio_vs_baseline_t-30_t-11": prof,
                                         "cs_spread_bp_all_days_median": round(float(np.nanmedian(cs) * 1e4), 2),
                                         "cs_spread_bp_event_days_median": round(float(np.nanmedian(cs[evs]) * 1e4), 2)}

    # ---------------- P5 執行成本代理（1 分 K 振幅）
    first_ok = mi[starts] == 1
    fr_bp = (h[starts] - l[starts]) / o[starts] * 1e4
    last_ok = mi[ends - 1] == 300
    lr_bp = (h[ends - 1] - l[ends - 1]) / o[ends - 1] * 1e4
    gapdown = np.nan_to_num(gapz, nan=0) <= -2
    next_after_ev = np.zeros(nd, bool)
    for t in evs:
        if t + 1 < nd:
            next_after_ev[t + 1] = True

    def med(x, mask):
        x = x[mask]
        return {"n": int(mask.sum()), "median_bp": round(float(np.median(x)), 2),
                "mean_bp": round(float(np.mean(x)), 2),
                "median_pts_at_P_NOW": round(float(np.median(x)) * P_NOW / 1e4, 1)}
    res["P5_execution_proxy"] = {
        "first_bar_0846_all": med(fr_bp, first_ok),
        "first_bar_0846_gapdown_le_-2sigma": med(fr_bp, first_ok & gapdown),
        "first_bar_0846_next_day_after_event": med(fr_bp, first_ok & next_after_ev),
        "last_bar_1345_all": med(lr_bp, last_ok),
        "last_bar_1345_event_days": med(lr_bp, last_ok & ev_day),
        "note": "1 分 K 振幅的一半，粗略當作市價單在該分鐘可能吃到的不利價差（上限型代理）",
    }

    # ---------------- P6 平方根衝擊律（B 機制，情境）
    sq = []
    for sig in (0.01, 0.015, 0.02):
        for Y in (0.5, 1.0):
            for th in (1 / 3, 2 / 3, 1.0):
                for rr in (0.01, 0.02, 0.03, 0.05):
                    Q = 2 * AUM_NOW * rr / (P_NOW * 200)
                    imp = Y * sig * math.sqrt(Q / V_NOW) * P_NOW
                    sq.append({"sigma_d": sig, "Y": Y, "theta": round(th, 3), "day_drop": rr,
                               "Q_contracts": round(Q), "peak_impact_pts": round(imp, 1),
                               "rebound_pts": round(th * imp, 1), "net_after_cost_pts": round(th * imp - COST, 1)})
    be = []
    for sig in (0.01, 0.015, 0.02):
        for Y in (0.5, 1.0):
            for th in (1 / 3, 2 / 3, 1.0):
                # θ·Y·σ·P·sqrt(2·AUM·r/(200·P·V)) = COST → r
                k_ = th * Y * sig * P_NOW * math.sqrt(2 * AUM_NOW / (200 * P_NOW * V_NOW))
                r_be = (COST / k_) ** 2
                be.append({"sigma_d": sig, "Y": Y, "theta": round(th, 3), "breakeven_day_drop_pct": round(r_be * 100, 2)})
    res["P6_sqrt_impact"] = {"inputs": {"P_NOW": P_NOW, "V_NOW_txf1_day": V_NOW, "AUM_NOW_ntd": AUM_NOW},
                             "table": sq, "breakeven": be}

    # ---------------- P7 檢定力（最小可偵測效果）
    f1 = np.full(nd, np.nan); f5 = np.full(nd, np.nan)
    f1[:-1] = d_close[1:] / d_close[:-1] - 1
    f5[:-5] = d_close[5:] / d_close[:-5] - 1
    evm = np.nan_to_num(z20, nan=0) <= -2
    k1 = float(np.nanstd(f1[evm], ddof=1) / np.nanstd(f1, ddof=1))
    k5 = float(np.nanstd(f5[evm], ddof=1) / np.nanstd(f5, ddof=1))
    # 日盤內（09:00→13:45）變異佔整日（收盤到收盤）的比例
    p0900 = np.array([c[s_:e_][np.searchsorted(mi[s_:e_], 15, side="right") - 1] if mi[s_] <= 15 else np.nan
                      for s_, e_ in zip(starts, ends)])
    intr = d_close / p0900 - 1
    f_intra = float(np.nanvar(intr[1:]) / np.nanvar(rd))
    zsum = ND.inv_cdf(0.975) + ND.inv_cdf(0.80)
    mde = []
    for sig in (0.01, 0.015, 0.02):
        s_h = {"intraday_0900_1345": math.sqrt(f_intra) * sig * k1 * P_NOW,
               "hold_1d": k1 * sig * P_NOW, "hold_5d": k5 * sig * math.sqrt(5) * P_NOW}
        for hname, s_pts in s_h.items():
            for n_eff in (10, 20, 40, 60, 100, 250):
                mde.append({"sigma_d": sig, "horizon": hname, "n_eff": n_eff,
                            "sd_per_trade_pts": round(s_pts, 1),
                            "mde_pts": round(zsum * s_pts / math.sqrt(n_eff), 1),
                            "t3_needed_mean_pts": round(3 * s_pts / math.sqrt(n_eff), 1)})
    T_is = 6 * 242
    res["P7_power"] = {"event_vol_multiplier_1d": round(k1, 3), "event_vol_multiplier_5d": round(k5, 3),
                       "intraday_var_share_0900_1345": round(f_intra, 3), "z_alpha+z_power": round(zsum, 4),
                       "table": mde,
                       "regression_all_days": {"T_assumed_2018_2023": T_is,
                                               "min_detectable_corr": round(zsum / math.sqrt(T_is), 4),
                                               "min_detectable_R2": round((zsum / math.sqrt(T_is)) ** 2, 5)}}

    # ---------------- P8 多重檢定門檻
    ledger = {"S7_grid_11_23": 252, "range_long_11_26": 5, "pre_study_comparisons_11_27": 23}
    n_tr = sum(ledger.values())
    hurdle = []
    for years in (6, 3):
        sd_sr = math.sqrt(1 / years)
        for N in (10, 50, n_tr, 1000):
            e_max = sd_sr * ((1 - EULER_GAMMA) * ND.inv_cdf(1 - 1 / N) + EULER_GAMMA * ND.inv_cdf(1 - 1 / (N * math.e)))
            hurdle.append({"years": years, "trials": N, "expected_max_SR_ann_under_null": round(e_max, 3)})
    res["P8_multiple_testing"] = {"trial_ledger": ledger, "trials_total": n_tr,
                                  "HLZ_t_threshold": 3.0,
                                  "SR_ann_needed_for_t3": {y: round(3 / math.sqrt(y), 3) for y in (3, 6, 9)},
                                  "deflated_sharpe_hurdle": hurdle}

    # ---------------- P9 OU 過程停利停損勝率（單位：穩態標準差 s）
    def p_up_first(x0, up, dn):
        grid = np.linspace(dn, up, 20001)
        sp = np.exp(grid ** 2 / 2)
        cum = np.concatenate([[0], np.cumsum((sp[1:] + sp[:-1]) / 2 * np.diff(grid))])
        return float(np.interp(x0, grid, cum) / cum[-1])
    ou = []
    for kdev in (0.0, 1.0, 2.0, 3.0):
        combos = [(1.0, 1.0), (0.5, 1.0), (1.0, 0.5)] + ([(kdev, 1.0)] if kdev > 0 else [])
        for w, ls in combos:
            x0 = -kdev
            ou.append({"start_dev_sd": -kdev, "take_profit_sd": w, "stop_sd": ls,
                       "p_tp_first_OU": round(p_up_first(x0, x0 + w, x0 - ls), 4),
                       "p_tp_first_randomwalk": round(ls / (w + ls), 4)})
    res["P9_ou_barrier"] = ou

    # ---------------- P12 B 機制的可偵測性：預測成分的標準差 vs 持有時窗的雜訊
    #   用 2000–2017 日報酬的「形狀」縮放到情境波動 σ_d，算模型預測的回補（下跌日為正、上漲日為負）
    det = []
    shape = rd / sd
    for sig in (0.01, 0.015, 0.02):
        rr_ = shape * sig
        for Y, th in ((0.5, 1 / 3), (1.0, 2 / 3), (1.0, 1.0)):
            pred = -np.sign(rr_) * th * Y * sig * P_NOW * np.sqrt(2 * AUM_NOW * np.abs(rr_) / (200 * P_NOW * V_NOW))
            sd_pred = float(np.std(pred))
            for f in (0.05, 0.1, 0.2, 0.3, 0.5, 1.0):
                noise = sig * P_NOW * math.sqrt(f)
                corr = sd_pred / math.sqrt(sd_pred ** 2 + noise ** 2)
                det.append({"sigma_d": sig, "Y": Y, "theta": round(th, 3), "window_var_share": f,
                            "sd_pred_pts": round(sd_pred, 1), "window_noise_pts": round(noise, 1),
                            "implied_corr": round(corr, 4),
                            "detectable_T1452": bool(corr >= res["P7_power"]["regression_all_days"]["min_detectable_corr"])})
    res["P12_B_detectability"] = det

    # ---------------- P13 Kelly 部位（示意）：f* = μ/σ²（報酬單位），換成微台口數
    kel = []
    tmf_notional = P_NOW * 10
    for mu_pts in (15.0, 30.0, 50.0):
        for sd_pts in (180.0, 472.0, 645.0):
            mu, s_ = mu_pts / P_NOW, sd_pts / P_NOW
            f = mu / s_ ** 2
            kel.append({"mu_net_pts": mu_pts, "sd_per_trade_pts": sd_pts, "kelly_leverage": round(f, 2),
                        "kelly_TMF": round(f * ACCOUNT / tmf_notional, 2),
                        "half_kelly_TMF": round(0.5 * f * ACCOUNT / tmf_notional, 2),
                        "sharpe_per_trade": round(mu_pts / sd_pts, 3)})
    res["P13_kelly_illustration"] = {"account": ACCOUNT, "tmf_notional": tmf_notional, "table": kel}

    # ---------------- P10 時間停損與序貫檢定
    res["P10_time_stop_sprt"] = {
        "reverted_fraction_by_t_over_halflife": {x: round(1 - 2 ** (-x), 4) for x in (0.5, 1, 2, 3, 4)},
        "wald_sprt": {f"alpha=beta={a}": {"upper_lnA": round(math.log((1 - a) / a), 3),
                                          "lower_lnB": round(math.log(a / (1 - a)), 3)} for a in (0.05, 0.10)}}

    # ---------------- P11 對立方攻擊與尾部風險（前置事件，收盤買抱 5 日）
    ev_idx = [t for t in range(21, nd - 5) if z20[t] <= -2]
    pts = np.array([d_close[t + 5] - d_close[t] for t in ev_idx])
    pct = np.array([f5[t] for t in ev_idx])
    order = np.argsort(pts)[::-1]
    tot = pts.sum()
    es95 = float(np.mean(np.sort(pct)[:max(1, int(0.05 * len(pct)))]))
    worst = float(pct.min())

    def skw(x):
        return float(np.mean((x - x.mean()) ** 3) / x.std() ** 3)
    loss_pts_es95 = -es95 * P_NOW
    res["P11_attack_and_tail"] = {
        "n_events": len(ev_idx), "sum_pts": round(float(tot), 1),
        "top5_share_of_sum": round(float(pts[order[:5]].sum() / tot), 3) if tot != 0 else None,
        "mean_pts": round(float(pts.mean()), 2),
        "mean_pts_drop_top5": round(float(np.mean(pts[order[5:]])), 2),
        "mean_pts_drop_top5_bottom5": round(float(np.mean(pts[order[5:-5]])), 2),
        "median_pts": round(float(np.median(pts)), 2),
        "skew_fwd5_events": round(skw(pct), 3),
        "skew_fwd5_all_days": round(skw(f5[~np.isnan(f5)]), 3),
        "ES95_fwd5_pct": round(es95 * 100, 2), "worst_fwd5_pct": round(worst * 100, 2),
        "ES95_loss_pts_at_P_NOW": round(loss_pts_es95, 0),
        "ES95_loss_ntd_per_TMF": round(loss_pts_es95 * 10, 0),
        "max_TMF_contracts_for_budget": int((ACCOUNT * RISK_BUDGET) // (loss_pts_es95 * 10)),
        "budget_ntd": ACCOUNT * RISK_BUDGET,
    }

    (out / "step3_calc.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    plots(res, out)
    print(json.dumps(res["data"], ensure_ascii=False))


def plots(res, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    # 1 變異數比
    vr = res["P2_variance_ratio"]
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, rows, xl, title in ((axs[0], vr["daily"], [f"{r['q']} 日" for r in vr["daily"]], "日線（收盤到收盤）"),
                                (axs[1], vr["intraday_5m"], [f"{r['horizon_min']} 分" for r in vr["intraday_5m"]], "日盤內（5 分 K）")):
        x = range(len(rows))
        ax.errorbar(list(x), [r["VR"] for r in rows], yerr=[1.96 * r["se"] for r in rows], fmt="o-", color="#4C78A8", capsize=4)
        ax.axhline(1, color="black", lw=0.8)
        ax.set_xticks(list(x)); ax.set_xticklabels(xl)
        ax.set_title(title); ax.set_ylabel("變異數比 VR（<1 均值回歸，>1 動能）")
    fig.suptitle("2000-2017：各時間尺度是回歸還是延續（誤差線 95%）")
    fig.tight_layout(); fig.savefig(out / "s3_fig1_variance_ratio.png", dpi=130); plt.close(fig)

    # 2 Hawkes
    hk = res["P3_hawkes_proxy"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for name, col, lab in (("all", "#4C78A8", "全部日子"), ("event_z_le_-2", "#B22222", "大跌日 z<=-2"),
                           ("normal_abs_z_lt_1", "#888888", "平常日 |z|<1")):
        rows = hk[name]["lags"]
        ax.plot([r["lag_min"] for r in rows], [r["ratio"] for r in rows], marker=".", color=col,
                label=f"{lab}（分支比約 {hk[name]['branching_ratio_approx']}）")
    ax.axhline(1, color="black", lw=0.8)
    ax.set_yscale("log")
    ax.set_xlabel("距上一次極端 1 分 K 的分鐘數"); ax.set_ylabel("再出現極端的機率 ÷ 平常機率")
    ax.set_title("2000-2017：極端波動會不會引發更多極端波動（連鎖賣壓的表徵）")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "s3_fig2_hawkes.png", dpi=130); plt.close(fig)

    # 3 流動性
    lp = res["P4_liquidity_event_profile"]["median_ratio_vs_baseline_t-30_t-11"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ks = list(range(-5, 6))
    for name, col, lab in (("volume", "#4C78A8", "成交量"), ("realized_vol", "#B22222", "實現波動"),
                           ("cs_spread_1m", "#F58518", "價差估計（Corwin-Schultz）"), ("amihud", "#2E8B57", "非流動性（Amihud）")):
        ax.plot(ks, [lp[name][k] for k in ks], marker="o", color=col, label=lab)
    ax.axhline(1, color="black", lw=0.8); ax.axvline(0, color="#999", ls=":")
    ax.set_xlabel("相對大跌日的交易日（0 = 大跌日）"); ax.set_ylabel("÷ 大跌前 11-30 日平均（中位數）")
    ax.set_title(f"2000-2017：大跌日前後的流動性表徵（{res['P4_liquidity_event_profile']['n_events']} 天）")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "s3_fig3_liquidity.png", dpi=130); plt.close(fig)

    # 4 平方根衝擊律（σ=1.5%）
    fig, ax = plt.subplots(figsize=(9, 4.2))
    rows = [r for r in res["P6_sqrt_impact"]["table"] if r["sigma_d"] == 0.015]
    for (Y, th), col in zip([(1.0, 1.0), (1.0, 2 / 3), (0.5, 1.0), (1.0, 1 / 3), (0.5, 1 / 3)],
                            ["#2E8B57", "#4C78A8", "#9ecae1", "#F58518", "#B22222"]):
        sel = [r for r in rows if r["Y"] == Y and abs(r["theta"] - round(th, 3)) < 1e-6]
        ax.plot([r["day_drop"] * 100 for r in sel], [r["rebound_pts"] for r in sel], marker="o", color=col,
                label=f"Y={Y}，回補 {round(th*100)}%")
    ax.axhline(COST, color="black", ls="--", lw=1, label="來回成本 10 點")
    ax.set_xlabel("當日指數跌幅（%）"); ax.set_ylabel("預測回補（點，指數 37,854）")
    ax.set_title("模型預測：ETF 收盤再平衡造成的回補點數（日波動 1.5%，規模 1,730 億待確認）")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "s3_fig4_sqrt_impact.png", dpi=130); plt.close(fig)

    # 5 檢定力
    fig, ax = plt.subplots(figsize=(9, 4.2))
    rows = [r for r in res["P7_power"]["table"] if r["sigma_d"] == 0.015]
    for hname, col, lab in (("intraday_0900_1345", "#2E8B57", "日盤內 09:00-13:45"), ("hold_1d", "#4C78A8", "抱 1 日"),
                            ("hold_5d", "#B22222", "抱 5 日")):
        sel = [r for r in rows if r["horizon"] == hname]
        ax.plot([r["n_eff"] for r in sel], [r["mde_pts"] for r in sel], marker="o", color=col, label=lab)
    ax.axhline(COST, color="black", ls="--", lw=1, label="成本 10 點")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("有效事件數（危機段數）"); ax.set_ylabel("最小可偵測的平均報酬（點）")
    ax.set_title("檢定力：事件數不夠時，真的有賺也驗不出來（日波動 1.5%）")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "s3_fig5_power.png", dpi=130); plt.close(fig)


if __name__ == "__main__":
    main()
