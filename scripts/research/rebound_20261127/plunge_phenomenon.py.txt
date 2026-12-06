"""下殺反彈的現象描述（2018–2026，日盤＋夜盤，1 分 K）。這是事後回看的描述，不是交易訊號。

做法：
  1. 連續價格：結算日換月缺口向後調整（缺口＝結算日夜盤第一根開盤 − 結算日日盤最後一根收盤）。
  2. 轉折點切段（zigzag）：價格從高點跌 θ 以上、再從低點漲 θ 以上，才確認一個低點；θ ＝ 1%、2%、3%、5%、8%。
     每個低點有：前一段下殺（高點→低點）、後一段反彈（低點→下一個高點）、下一個低點（有沒有再破底）。
  3. 低點附近的特徵：所在時段（日盤／夜盤、幾點）、下殺速度、低點前後 15 分鐘的成交量倍數
     （和前 20 個同類時段、同一分鐘的平均比）、低點附近 15 分鐘 K 棒的下影線比例。
  4. 低點前後 4 小時的平均走勢（以下殺幅度為單位）與成交量倍數。
  5. 8% 以上的大下殺逐段列表。

輸出：plunge_phenomenon/phenomenon.json、episodes_8pct.csv、3 張圖
執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_phenomenon.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/plunge_phenomenon
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import statistics as st
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step4_backtest import settlement_days  # noqa: E402

START, END = dt.date(2017, 11, 1), dt.date(2026, 11, 25)
REPORT_FROM = dt.datetime(2018, 1, 1)
THETAS = (0.01, 0.02, 0.03, 0.05, 0.08)


def load(path: Path):
    ts, O, H, L, C, V, sess, sidx = [], [], [], [], [], [], [], []
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            y, m, d_ = (int(x) for x in p[0].split("/"))
            d = dt.date(y, m, d_)
            if d < START:
                continue
            if d > END:
                break
            hh, mm = int(p[1][0:2]), int(p[1][3:5])
            hhmm = hh * 100 + mm
            if 846 <= hhmm <= 1345:
                s, k = 0, hh * 60 + mm - 525                       # 日盤分鐘 1..300
            elif hhmm >= 1501:
                s, k = 1, hh * 60 + mm - 900                       # 夜盤分鐘 1..540（15:01→1）
            elif hhmm <= 500:
                s, k = 1, 540 + hh * 60 + mm                       # 00:00→540 … 05:00→840
            else:
                continue
            ts.append(dt.datetime(y, m, d_, hh, mm))
            O.append(float(p[2])); H.append(float(p[3])); L.append(float(p[4])); C.append(float(p[5]))
            V.append(float(p[8])); sess.append(s); sidx.append(k)
    a = lambda x: np.asarray(x, float)
    return ts, a(O), a(H), a(L), a(C), a(V), np.asarray(sess), np.asarray(sidx)


def roll_adjust(ts, O, H, L, C, sess):
    """結算日換月：乘比例向後調整（審查修正：原本加減點數會扭曲早年的百分比）。
    比例＝結算日夜盤第一根開盤 ÷ 結算日日盤最後一根收盤；結算日 15:00 以前的 K 棒乘上之後各次比例的乘積。
    百分比漲跌（下殺幅度、反彈幅度、轉折門檻）不受影響；點數會依比例縮放，所以報告只用百分比。"""
    import bisect
    day_dates = sorted({t.date() for t, s in zip(ts, sess) if s == 0})
    settle = settlement_days(day_dates)
    n = len(ts)
    mult = np.ones(n)
    out_gaps = []
    for s_day in sorted(settle, reverse=True):
        cut = dt.datetime(s_day.year, s_day.month, s_day.day, 15, 0)
        j = bisect.bisect_left(ts, cut)
        i = j - 1
        if j >= n or i < 0 or ts[j].date() != s_day or ts[i].date() != s_day:
            continue
        out_gaps.append((s_day.isoformat(), O[j] - C[i]))
        mult[:j] *= O[j] / C[i]
    return O * mult, H * mult, L * mult, C * mult, out_gaps


def roll_adjust_additive_unused(ts, O, H, L, C, sess):
    """（舊版，加減點數；保留供對照，不再使用）"""
    import bisect
    day_dates = sorted({t.date() for t, s in zip(ts, sess) if s == 0})
    settle = settlement_days(day_dates)
    n = len(ts)
    adj = np.zeros(n)
    out_gaps = []
    for s_day in sorted(settle, reverse=True):
        cut = dt.datetime(s_day.year, s_day.month, s_day.day, 15, 0)
        j = bisect.bisect_left(ts, cut)                      # 結算日夜盤第一根
        i = j - 1                                           # 結算日日盤最後一根
        if j >= n or i < 0 or ts[j].date() != s_day or ts[i].date() != s_day:
            continue
        g = O[j] - C[i]
        out_gaps.append((s_day.isoformat(), g))
        adj[:j] += g
    return O + adj, H + adj, L + adj, C + adj, out_gaps


def zigzag(H, L, theta):
    """回傳 pivots：[(index, price, 'H'/'L')]，用 K 棒高低點；θ 為百分比反轉門檻。"""
    piv = []
    mode = 0
    hi_i, hi = 0, H[0]
    lo_i, lo = 0, L[0]
    for i in range(1, len(H)):
        if mode >= 0:                                        # 找高點（或尚未定方向）
            if H[i] > hi:
                hi, hi_i = H[i], i
            if L[i] <= hi * (1 - theta):
                piv.append((hi_i, hi, "H"))
                mode, lo, lo_i = -1, L[i], i
                continue
        if mode <= 0:                                        # 找低點
            if L[i] < lo:
                lo, lo_i = L[i], i
            if H[i] >= lo * (1 + theta):
                if mode == -1 or not piv:
                    piv.append((lo_i, lo, "L"))
                mode, hi, hi_i = 1, H[i], i
    return piv


def vol_baseline(ts, V, sess, sidx):
    """每根 K 棒的基準量：前 20 個同類時段（日盤／夜盤）、同一分鐘的平均量。"""
    n = len(V)
    base = np.full(n, np.nan)
    key = np.array([(t.date() if s == 0 else (t - dt.timedelta(hours=6)).date()).toordinal() for t, s in zip(ts, sess)])
    for s, width in ((0, 301), (1, 841)):
        idx = np.flatnonzero(sess == s)
        ks = np.unique(key[idx])
        row = {k: r for r, k in enumerate(ks)}
        M = np.full((len(ks), width), np.nan)
        rr = np.array([row[k] for k in key[idx]])
        M[rr, sidx[idx]] = V[idx]
        filled = np.nan_to_num(M)
        cnt = (~np.isnan(M)).astype(float)
        cs, cc = np.cumsum(filled, axis=0), np.cumsum(cnt, axis=0)
        mean_prev = np.full_like(M, np.nan)
        num = cs[19:-1] - np.vstack([np.zeros((1, width)), cs[:-21]])
        den = cc[19:-1] - np.vstack([np.zeros((1, width)), cc[:-21]])
        with np.errstate(invalid="ignore", divide="ignore"):
            mean_prev[20:] = num / den
        b = mean_prev[rr, sidx[idx]]
        b[b <= 0] = np.nan
        base[idx] = b
    return base


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    ts, O, H, L, C, V, sess, sidx = load(src)
    O, H, L, C, gaps = roll_adjust(ts, O, H, L, C, sess)
    base = vol_baseline(ts, V, sess, sidx)
    vr = V / base
    n = len(ts)
    first_rep = next(i for i, t in enumerate(ts) if t >= REPORT_FROM)
    res = {"data": {"first": ts[0].isoformat(), "last": ts[-1].isoformat(), "bars": n, "roll_gaps": len(gaps),
                    "roll_gap_mean": float(np.mean([g for _, g in gaps]))}}
    legs_all = {}
    for th in THETAS:
        piv = zigzag(H, L, th)
        legs = []
        for a in range(1, len(piv) - 2):
            (iH0, pH0, t0), (iL, pL, t1), (iH1, pH1, t2), (iL2, pL2, t3) = piv[a - 1], piv[a], piv[a + 1], piv[a + 2]
            if t1 != "L" or t0 != "H" or iL < first_rep:
                continue
            w0, w1 = max(iL - 7, 0), min(iL + 7, n - 1)
            hi15, lo15 = H[w0:w1 + 1].max(), L[w0:w1 + 1].min()
            o15, c15 = O[w0], C[w1]
            shadow = (min(o15, c15) - lo15) / (hi15 - lo15) if hi15 > lo15 else np.nan
            v0, v1 = max(iL - 15, 0), min(iL + 15, n - 1)
            vratio = np.nansum(V[v0:v1 + 1]) / np.nansum(base[v0:v1 + 1]) if np.nansum(base[v0:v1 + 1]) > 0 else np.nan
            down = (pH0 - pL) / pH0
            up = (pH1 - pL) / pL
            dur_dn_h = (iL - iH0) / 60.0          # 交易分鐘 → 小時
            dur_up_h = (iH1 - iL) / 60.0
            # 跌到門檻那一刻（從高點算跌幅第一次 ≥ θ）→ 之後還跌多少、多久見底
            seg = L[iH0:iL + 1]
            cross = iH0 + int(np.argmax(seg <= pH0 * (1 - th)))
            extra_pct = (pH0 * (1 - th) - pL) / pH0 * 100      # 門檻價到最低點，占高點的 %
            # 低點之後固定時間內：最多反彈多少、會不會跌破低點（1 個交易日 ≈ 1,140 根 1 分 K）
            fwd = {}
            for dname, nb in (("1d", 1140), ("5d", 5700), ("20d", 22800)):
                if iL + nb < n:
                    mx = H[iL + 1:iL + nb + 1].max()
                    mn = L[iL + 1:iL + nb + 1].min()
                    fwd[f"max_rebound_pct_{dname}"] = (mx / pL - 1) * 100
                    fwd[f"max_rebound_frac_{dname}"] = (mx - pL) / (pH0 - pL)
                    fwd[f"break_low_{dname}"] = bool(mn < pL)
            legs.append({"theta": th, "cross_time": ts[cross].isoformat(), "extra_decline_pct": extra_pct,
                         "hours_cross_to_low": (iL - cross) / 60.0, **fwd,
                         "high_time": ts[iH0].isoformat(), "low_time": ts[iL].isoformat(),
                         "next_high_time": ts[iH1].isoformat(), "down_pct": down * 100, "up_pct": up * 100,
                         "retrace": (pH1 - pL) / (pH0 - pL), "down_pts": pH0 - pL, "up_pts": pH1 - pL,
                         "down_hours": dur_dn_h, "up_hours": dur_up_h, "speed_pct_per_h": down * 100 / max(dur_dn_h, 1 / 60),
                         "low_session": "day" if sess[iL] == 0 else "night", "low_hour": ts[iL].hour,
                         "vol_ratio_at_low": float(vratio), "lower_shadow": float(shadow),
                         "next_low_lower": bool(pL2 < pL), "next_low_vs_low_pct": (pL2 / pL - 1) * 100, "iL": iL, "iH0": iH0, "iH1": iH1})
        legs_all[th] = legs
    # 統計
    summ = {}
    for th, legs in legs_all.items():
        if not legs:
            continue
        rt = np.array([x["retrace"] for x in legs])
        years = sorted({x["low_time"][:4] for x in legs})
        def grp(key, f):
            g = {}
            for x in legs:
                g.setdefault(f(x), []).append(x["retrace"])
            return {k: {"n": len(v), "median_retrace": float(np.median(v)), "p_ge_50": float(np.mean(np.array(v) >= 0.5))}
                    for k, v in sorted(g.items())}
        def terc(key):
            vals = np.array([x[key] for x in legs], float)
            q1, q2 = np.nanpercentile(vals, [33.3, 66.7])
            ok = [x for x in legs if np.isfinite(x[key])]
            g = {}
            for x in ok:
                lab = "1_low" if x[key] <= q1 else ("2_mid" if x[key] <= q2 else "3_high")
                g.setdefault(lab, []).append(x["retrace"])
            return {k: {"n": len(v), "median_retrace": float(np.median(v)), "p_ge_50": float(np.mean(np.array(v) >= 0.5)),
                        "cut": [float(q1), float(q2)]} for k, v in sorted(g.items())}
        summ[str(th)] = {
            "n": len(legs), "per_year": {y: sum(1 for x in legs if x["low_time"][:4] == y) for y in years},
            "down_pct_median": float(np.median([x["down_pct"] for x in legs])),
            "down_hours_median": float(np.median([x["down_hours"] for x in legs])),
            "up_hours_median": float(np.median([x["up_hours"] for x in legs])),
            "retrace_median": float(np.median(rt)), "retrace_p25": float(np.percentile(rt, 25)), "retrace_p75": float(np.percentile(rt, 75)),
            "p_retrace_ge": {str(r): float(np.mean(rt >= r)) for r in (0.382, 0.5, 0.618, 1.0)},
            "p_next_low_lower": float(np.mean([x["next_low_lower"] for x in legs])),
            "by_session": grp("low_session", lambda x: x["low_session"]),
            "by_speed_tercile": terc("speed_pct_per_h"),
            "by_down_size_tercile": terc("down_pct"),
            "by_vol_ratio_tercile": terc("vol_ratio_at_low"),
            "by_lower_shadow_tercile": terc("lower_shadow"),
            "vol_ratio_at_low_median": float(np.nanmedian([x["vol_ratio_at_low"] for x in legs])),
            "lower_shadow_median": float(np.nanmedian([x["lower_shadow"] for x in legs])),
            "low_hour_share": {h: float(np.mean([x["low_hour"] == h for x in legs])) for h in sorted({x["low_hour"] for x in legs})},
            "extra_decline_pct_q": [float(q) for q in np.percentile([x["extra_decline_pct"] for x in legs], [25, 50, 75, 90])],
            "hours_cross_to_low_q": [float(q) for q in np.percentile([x["hours_cross_to_low"] for x in legs], [25, 50, 75, 90])],
            "fixed_horizon": {d: {"n": sum(1 for x in legs if f"max_rebound_pct_{d}" in x),
                                  "max_rebound_pct_median": float(np.median([x[f"max_rebound_pct_{d}"] for x in legs if f"max_rebound_pct_{d}" in x])),
                                  "max_rebound_frac_median": float(np.median([x[f"max_rebound_frac_{d}"] for x in legs if f"max_rebound_frac_{d}" in x])),
                                  "p_break_low": float(np.mean([x[f"break_low_{d}"] for x in legs if f"break_low_{d}" in x]))}
                              for d in ("1d", "5d", "20d")},
        }
    res["summary"] = summ
    # 基準：每個小時占全部交易分鐘的比例（2018 起）
    hrs = np.array([t.hour for t in ts[first_rep:]])
    res["minute_share_by_hour"] = {int(h): float(np.mean(hrs == h)) for h in np.unique(hrs)}
    # 低點前後 4 小時的平均走勢（以下殺幅度為單位）與量
    prof = {}
    for th in (0.02, 0.03, 0.05):
        paths, vols = [], []
        for x in legs_all[th]:
            iL = x["iL"]
            if iL - 240 < 0 or iL + 240 >= n:
                continue
            d = (H[x["iH0"]] - L[iL])
            paths.append((C[iL - 240:iL + 241] - L[iL]) / d)
            vols.append(vr[iL - 240:iL + 241])
        P_ = np.array(paths)
        Vv = np.array(vols)
        prof[str(th)] = {"n": len(paths), "minutes": list(range(-240, 241, 10)),
                         "median_path": [float(np.nanmedian(P_[:, m + 240])) for m in range(-240, 241, 10)],
                         "p25_path": [float(np.nanpercentile(P_[:, m + 240], 25)) for m in range(-240, 241, 10)],
                         "p75_path": [float(np.nanpercentile(P_[:, m + 240], 75)) for m in range(-240, 241, 10)],
                         "median_vol_ratio_10min": [float(np.nanmedian(np.nanmean(Vv[:, max(0, m + 240 - 5):m + 240 + 5], axis=1)))
                                                    for m in range(-240, 241, 10)]}
    res["profile"] = prof
    # 8% 大下殺逐段
    ep = [{k: v for k, v in x.items() if k not in ("iL", "iH0", "iH1", "theta")} for x in legs_all[0.08]]
    with (out / "episodes_8pct.csv").open("w", newline="", encoding="utf-8-sig") as f:
        if ep:
            w = csv.DictWriter(f, fieldnames=list(ep[0].keys()))
            w.writeheader()
            w.writerows(ep)
    res["episodes_8pct"] = ep
    for th in (0.03, 0.05):
        with (out / f"legs_{int(th*100)}pct.csv").open("w", newline="", encoding="utf-8-sig") as f:
            rows = [{k: v for k, v in x.items() if k not in ("iL", "iH0", "iH1")} for x in legs_all[th]]
            if rows:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
    (out / "phenomenon.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    plots(res, legs_all, out)
    print(json.dumps(res["data"]))
    for th, s in summ.items():
        print(th, {k: s[k] for k in ("n", "down_pct_median", "down_hours_median", "up_hours_median", "retrace_median",
                                     "retrace_p25", "retrace_p75", "p_retrace_ge", "p_next_low_lower",
                                     "vol_ratio_at_low_median", "lower_shadow_median")})


def plots(res, legs_all, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    # 1 反彈幅度分布（回補下殺的幾成）
    fig, ax = plt.subplots(figsize=(9, 4.2))
    data = [np.clip([x["retrace"] for x in legs_all[th]], 0, 3) for th in THETAS]
    ax.boxplot(data, labels=[f"下殺 {int(th*100)}%+\n{len(legs_all[th])} 段" for th in THETAS], showfliers=False)
    for yv, lab in ((0.382, "0.382"), (0.5, "0.5"), (0.618, "0.618"), (1.0, "1.0")):
        ax.axhline(yv, color="#999", lw=0.6, ls=":")
        ax.text(5.45, yv, lab, fontsize=7, va="center")
    ax.set_ylabel("反彈 ÷ 下殺（回補幾成）")
    ax.set_title("2018-2026：每一段下殺之後，第一段反彈回補了幾成（中位數＝橫線）")
    fig.tight_layout()
    fig.savefig(out / "ph_fig1_retrace.png", dpi=130)
    plt.close(fig)
    # 2 低點前後走勢與成交量（3% 下殺）
    pr = res["profile"]["0.03"]
    fig, ax1 = plt.subplots(figsize=(9, 4.5))
    mins = pr["minutes"]
    ax1.fill_between(mins, pr["p25_path"], pr["p75_path"], color="#9ecae1", alpha=0.5, label="中間一半的走勢")
    ax1.plot(mins, pr["median_path"], color="#B22222", lw=2, label="中位數走勢")
    ax1.axvline(0, color="#999", ls=":")
    ax1.set_xlabel("相對低點的分鐘（交易時間）")
    ax1.set_ylabel("價格高於低點幾成（1 ＝ 回到下殺起點）")
    ax2 = ax1.twinx()
    ax2.bar(mins, pr["median_vol_ratio_10min"], width=8, color="#888", alpha=0.35, label="成交量倍數（右軸）")
    ax2.set_ylabel("成交量 ÷ 同時段平均")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper center")
    ax1.set_title(f"2018-2026：3% 以上下殺的低點前後 4 小時（{pr['n']} 段）")
    fig.tight_layout()
    fig.savefig(out / "ph_fig2_profile.png", dpi=130)
    plt.close(fig)
    # 3 條件分組（3% 下殺）：回補幾成的中位數
    s = res["summary"]["0.03"]
    groups = [("速度", s["by_speed_tercile"]), ("幅度", s["by_down_size_tercile"]),
              ("低點成交量", s["by_vol_ratio_tercile"]), ("下影線", s["by_lower_shadow_tercile"]), ("時段", s["by_session"])]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    xs, labels, vals = [], [], []
    xpos = 0
    for gname, g in groups:
        for k, v in g.items():
            lab = {"1_low": "低", "2_mid": "中", "3_high": "高", "day": "日盤", "night": "夜盤"}.get(k, k)
            xs.append(xpos); labels.append(f"{gname}\n{lab}"); vals.append(v["median_retrace"])
            xpos += 1
        xpos += 0.6
    ax.bar(xs, vals, color="#4C78A8")
    ax.axhline(0.5, color="#B22222", ls="--", lw=0.8)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("反彈回補幾成（中位數）")
    ax.set_title("2018-2026：3% 以上下殺，什麼條件下反彈比較大")
    fig.tight_layout()
    fig.savefig(out / "ph_fig3_conditions.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
