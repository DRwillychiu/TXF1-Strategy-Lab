"""搶反彈逐一驗證（11/28）：週、日、60、30、15、10、5、3 分 K，同一套定義，比對「會彈」與「續殺」。

資料：台指期 1 分 K，2017-05-15 起（暖機），統計 2018-01-01～2026-11-25，日盤＋夜盤，乘比例換月調整。
K 棒：T 分 K 在日盤、夜盤各自切；日 K＝前一晚夜盤 15:00 到當天日盤 13:45（期交所同一個交易日）；週 K＝同一週的日 K。

定義（每個週期都一樣，用根數對應）：
  σ        ：前 W 根的對數報酬標準差（不含當根）；W＝20 個交易日的根數（日 K 20、週 K 26）
  急殺事件 ：最近 4 根的對數報酬 ÷（σ × 2）≤ −2；事件間隔 ≥ 4 根
  急殺幅度 D：max（4 根前收盤, 最近 4 根最高價）− 最近 4 根最低價
  結果標記 ：從事件那根收盤價 P 開始看之後 16 根：
             先碰到 P ＋ D/3 → 會彈；先碰到 P − D/3 → 續殺；同一根兩邊都碰 → 不明（排除）；16 根都沒碰 → 盤整
             上下距離相同，沒有優勢時「會彈」機率 50%
  從高點直接殺：最近 95 根最高價出現在 8 根以內（fresh）；否則是跌勢中的急殺（older）
特徵值（事件那根收盤時都已知）：
  bars_from_high 距 95 根高點幾根；z4 急殺幾個 σ；dd95 離 95 根高點幾個 σ；last_bar_share 最後一根占急殺的比例；
  clv 收盤在當根的位置（1＝收在最高）；lower_wick 下影線占全長；bear_body 黑實體占全長；range_x 當根全長 ÷ 平均全長；
  vol_x 最近 4 根量 ÷ 平常 4 根量；trend 收盤離 95 根均價幾個 σ；vol_regime σ ÷ 過去一年 σ 中位數；night 夜盤＝1
分辨力：AUC＝隨機抽一筆「會彈」和一筆「續殺」，前者特徵值比較大的機率（0.5＝分不出來）。
輸出：verify_out/verify.json、圖 v1–v6
執行：
  python -I -X utf8 scripts/research/rebound_20261127/rebound_verify.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vregime as VR  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402

TFS = ["W", "D", 60, 30, 15, 10, 5, 3]
H_FWD, K_Z, N_PL, M_HI, F_HI = 16, 2.0, 4, 95, 8
FEATS = ["bars_from_high", "z4", "dd95", "last_bar_share", "clv", "lower_wick", "bear_body", "range_x", "vol_x", "trend", "vol_regime", "night"]
PERIODS = {"IS": ("2018-01-01", "2023-12-31"), "OOS": ("2024-01-01", "2026-11-25")}


def load():
    ts, O, H, L, C, V, sess, sidx = VR.load(Path(sys.argv[1]), dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    t64 = np.array(ts, dtype="datetime64[m]")
    return {"ts": t64, "O": O, "H": H, "L": L, "C": C, "V": V, "sess": np.asarray(sess), "sidx": np.asarray(sidx)}


def make_bars(m, key):
    if np.any(np.diff(key) < 0):
        raise SystemExit("K 棒順序錯誤")
    st = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    en = np.r_[st[1:] - 1, len(key) - 1]
    return {"O": m["O"][st], "H": np.maximum.reduceat(m["H"], st), "L": np.minimum.reduceat(m["L"], st), "C": m["C"][en],
            "V": np.add.reduceat(m["V"], st), "sess": m["sess"][st], "tend": m["ts"][en], "ts": m["ts"][st]}


def keys(m, T):
    sh = np.where(m["sess"] == 1, m["ts"] - np.timedelta64(6, "h"), m["ts"])
    day = sh.astype("datetime64[D]").astype(np.int64)
    if T not in ("D", "W"):
        nday = -(-300 // T)
        slot = np.where(m["sess"] == 0, (m["sidx"] - 1) // T, nday + (m["sidx"] - 1) // T)
        return day * 10000 + slot, -(-300 // T) + -(-840 // T)
    ddays = np.unique(day[m["sess"] == 0])
    j = np.searchsorted(ddays, day, side="left")
    j = np.where(m["sess"] == 1, np.searchsorted(ddays, day, side="right"), j)   # 夜盤歸下一個交易日
    j = np.minimum(j, len(ddays) - 1)
    tdate = ddays[j]
    if T == "D":
        return tdate, 1
    d64 = tdate.astype("datetime64[D]")
    wk = ((d64 - np.datetime64("1970-01-05")).astype(np.int64)) // 7          # 週一起算
    return wk, 0.2


def analyse(m, T):
    key, bpd = keys(m, T)
    b = make_bars(m, key)
    n = len(b["C"])
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 26 if T == "W" else int(20 * bpd)
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    Wy = 52 if T == "W" else int(250 * bpd)
    sig_med = pd.Series(sig).rolling(Wy, min_periods=Wy // 4).median().values
    z4 = np.full(n, np.nan)
    z4[N_PL:] = (lc[N_PL:] - lc[:-N_PL]) / (sig[N_PL:] * 2.0)
    T_hi = VR.bars_since_high(b["H"], M_HI)
    hmax = pd.Series(b["H"]).rolling(M_HI, min_periods=M_HI).max().values
    ma = pd.Series(b["C"]).rolling(M_HI, min_periods=M_HI // 2).mean().shift(1).values
    rng = b["H"] - b["L"]
    rng_avg = pd.Series(rng).rolling(W, min_periods=W // 2).mean().shift(1).values
    v4 = pd.Series(b["V"]).rolling(4).sum().values
    v4avg = pd.Series(v4).rolling(W, min_periods=W // 2).mean().shift(4).values
    ev = VR.events(z4, K_Z)
    ev = ev[(ev >= N_PL + 1) & (ev + H_FWD < n) & (b["tend"][ev] >= np.datetime64("2018-01-01"))]
    rows = []
    for t in ev:
        P = b["C"][t]
        hwin = max(b["C"][t - N_PL], b["H"][t - N_PL + 1:t + 1].max())
        lwin = b["L"][t - N_PL + 1:t + 1].min()
        D = hwin - lwin
        if D <= 0 or not np.isfinite(sig[t]):
            continue
        up, dn = P + D / 3, P - D / 3
        lab, j_hit = "flat", None
        for j in range(t + 1, t + 1 + H_FWD):
            hu, hd = b["H"][j] >= up, b["L"][j] <= dn
            if hu and hd:
                lab = "both"
            elif hu:
                lab = "rebound"
            elif hd:
                lab = "continue"
            if hu or hd:
                j_hit = j - t
                break
        hr = b["H"][t] - b["L"][t]
        tend = pd.Timestamp(b["tend"][t])
        rows.append({"t": int(t), "time": str(tend), "year": tend.year, "hhmm": tend.hour * 100 + tend.minute, "label": lab, "bars_to_hit": j_hit,
                     "fresh": bool(T_hi[t] <= F_HI), "bars_from_high": float(T_hi[t]), "z4": float(z4[t]),
                     "dd95": float((hmax[t] / P - 1) / sig[t]) if np.isfinite(hmax[t]) else np.nan,
                     "last_bar_share": float((lc[t] - lc[t - 1]) / (lc[t] - lc[t - N_PL])) if lc[t] != lc[t - N_PL] else np.nan,
                     "clv": float((b["C"][t] - b["L"][t]) / hr) if hr > 0 else np.nan,
                     "lower_wick": float((min(b["O"][t], b["C"][t]) - b["L"][t]) / hr) if hr > 0 else np.nan,
                     "bear_body": float((b["O"][t] - b["C"][t]) / hr) if hr > 0 else np.nan,
                     "range_x": float(hr / rng_avg[t]) if rng_avg[t] > 0 else np.nan,
                     "vol_x": float(v4[t] / v4avg[t]) if v4avg[t] and v4avg[t] > 0 else np.nan,
                     "trend": float((P / ma[t] - 1) / sig[t]) if np.isfinite(ma[t]) else np.nan,
                     "vol_regime": float(sig[t] / sig_med[t]) if sig_med[t] and np.isfinite(sig_med[t]) else np.nan,
                     "night": int(b["sess"][t] == 1), "D_pct": float(D / P * 100), "sigma_pct": float(sig[t] * 100),
                     "path": [float((lc[t + i] - lc[t]) / sig[t]) if 0 <= t + i < n else np.nan for i in range(-8, H_FWD + 1)]})
    df = pd.DataFrame(rows)
    # 波動率：逐年 σ（收盤到收盤）與 Parkinson（用高低）
    yrs = pd.Series(b["tend"]).dt.year.values
    park = np.sqrt(np.log(b["H"] / b["L"]) ** 2 / (4 * math.log(2)))
    volt = {}
    for y in range(2018, 2027):
        s = (yrs == y)
        volt[y] = {"close_sigma_pct": float(np.nanstd(r[s]) * 100), "parkinson_pct": float(np.nanmean(park[s]) * 100),
                   "bars": int(s.sum())}
    return df, volt, b


def auc(x1, x0):
    x1, x0 = np.asarray(x1, float), np.asarray(x0, float)
    x1, x0 = x1[np.isfinite(x1)], x0[np.isfinite(x0)]
    if len(x1) < 5 or len(x0) < 5:
        return None
    allv = np.r_[x1, x0]
    rk = pd.Series(allv).rank().values
    return float((rk[:len(x1)].sum() - len(x1) * (len(x1) + 1) / 2) / (len(x1) * len(x0)))


def summarise(df):
    out = {}
    for pn, (a, z) in list(PERIODS.items()) + [("ALL", ("2018-01-01", "2026-11-25"))]:
        d = df[(df.time >= a) & (df.time <= z + " 23:59")]
        rc = d[d.label.isin(["rebound", "continue"])]
        g = {"n_events": int(len(d)), "rebound": int((d.label == "rebound").sum()), "continue": int((d.label == "continue").sum()),
             "both": int((d.label == "both").sum()), "flat": int((d.label == "flat").sum()),
             "p_rebound": float((rc.label == "rebound").mean()) if len(rc) else None}
        for grp in ("fresh", "older"):
            s = rc[rc.fresh] if grp == "fresh" else rc[~rc.fresh]
            g[grp] = {"n": int(len(s)), "p_rebound": float((s.label == "rebound").mean()) if len(s) else None}
        g["auc"] = {f: auc(rc[rc.label == "rebound"][f], rc[rc.label == "continue"][f]) for f in FEATS}
        out[pn] = g
    rc = df[df.label.isin(["rebound", "continue"])]
    out["by_year"] = {int(y): {"n": int(len(s)), "p_rebound": float((s.label == "rebound").mean()),
                               "p_fresh": float((s[s.fresh].label == "rebound").mean()) if s.fresh.any() else None,
                               "p_older": float((s[~s.fresh].label == "rebound").mean()) if (~s.fresh).any() else None}
                      for y, s in rc.groupby("year")}
    # 特徵三分位的會彈率（用全部期間分位，描述用）
    terc = {}
    for f in FEATS:
        x = rc[f]
        if x.notna().sum() < 30 or x.nunique() < 3:
            continue
        q1, q2 = np.nanpercentile(x, [33.3, 66.7])
        terc[f] = {"cuts": [float(q1), float(q2)]}
        for lab, mk in (("low", x <= q1), ("mid", (x > q1) & (x <= q2)), ("high", x > q2)):
            s = rc[mk]
            terc[f][lab] = {"n": int(len(s)), "p_rebound": float((s.label == "rebound").mean()) if len(s) else None}
    out["terciles"] = terc
    # 組別平均（會彈 vs 續殺）
    out["group_means"] = {lab: {f: float(rc[rc.label == lab][f].median()) for f in FEATS} for lab in ("rebound", "continue")}
    # 時段（30 分鐘）
    rc = rc.assign(bucket=(rc.hhmm // 100) * 100 + (rc.hhmm % 100 >= 30) * 30)
    out["by_bucket"] = {int(k): {"n": int(len(s)), "p_rebound": float((s.label == "rebound").mean())} for k, s in rc.groupby("bucket")}
    return out


def main():
    base = Path(sys.argv[2])
    out = base / "verify_out"
    out.mkdir(exist_ok=True)
    m = load()
    # 每 30 分鐘時段的交易時間占比（2018 起）
    sel = m["ts"] >= np.datetime64("2018-01-01")
    mins = (m["ts"][sel] - m["ts"][sel].astype("datetime64[D]")).astype(int)
    hh, mm_ = mins // 60, mins % 60
    bucket_min = hh * 100 + (mm_ >= 30) * 30
    tshare = pd.Series(bucket_min).value_counts(normalize=True).to_dict()
    res, paths = {"time_share": {int(k): float(v) for k, v in tshare.items()}}, {}
    for T in TFS:
        df, volt, b = analyse(m, T)
        s = summarise(df)
        s["volatility_by_year"] = volt
        # 事件發生的時段倍數（事件占比 ÷ 時間占比；日 K、週 K 不算）
        if T not in ("D", "W"):
            bk = ((df.hhmm // 100) * 100 + (df.hhmm % 100 >= 30) * 30)
            ev_share = bk.value_counts(normalize=True).to_dict()
            s["event_lift_by_bucket"] = {int(k): float(v / tshare[k]) for k, v in ev_share.items() if k in tshare}
        res[str(T)] = s
        rc = df[df.label.isin(["rebound", "continue"])]
        paths[str(T)] = {lab: np.nanmean(np.array(rc[rc.label == lab].path.tolist()), axis=0).tolist() if (rc.label == lab).any() else None
                         for lab in ("rebound", "continue")}
        df.drop(columns=["path"]).to_csv(out / f"events_{T}.csv", index=False, encoding="utf-8-sig")
        a = s["ALL"]
        print(T, "events", a["n_events"], "p_reb", round(a["p_rebound"] or 0, 3), "fresh", a["fresh"], "older", a["older"],
              "IS", round(s["IS"]["p_rebound"] or 0, 3), "OOS", round(s["OOS"]["p_rebound"] or 0, 3),
              "auc", {f: (round(v, 2) if v else None) for f, v in a["auc"].items()}, flush=True)
    res["paths"] = paths
    (out / "verify.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    figs(out, res)


def figs(out, res):
    labs = [str(T) for T in TFS]
    names = ["W", "D", "60K", "30K", "15K", "10K", "5K", "3K"]
    # v1 會彈機率：從高點直接殺 vs 跌勢中
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, pn in zip(axs, ("IS", "OOS")):
        x = np.arange(len(labs))
        f_ = [res[l][pn]["fresh"]["p_rebound"] or np.nan for l in labs]
        o_ = [res[l][pn]["older"]["p_rebound"] or np.nan for l in labs]
        ax.bar(x - 0.2, f_, 0.4, label="plunge straight from 95-bar high")
        ax.bar(x + 0.2, o_, 0.4, label="plunge inside a decline")
        ax.axhline(0.5, color="k", lw=0.8)
        ax.set_xticks(x, names)
        ax.set_title(f"P(rebound first)  {pn}")
        ax.set_ylim(0.3, 0.75)
    axs[0].legend(fontsize=7)
    fig.tight_layout(); fig.savefig(out / "v1_fresh_vs_older_by_tf.png", dpi=130); plt.close(fig)
    # v2 事件時段倍數疊圖
    order = list(range(900, 1400, 30)) + list(range(1500, 2400, 30)) + list(range(0, 500, 30))
    order = [b for b in order if b not in (930 - 30,)]
    fig, ax = plt.subplots(figsize=(11, 3.8))
    for l, nm in zip(labs[2:], names[2:]):
        d = res[l].get("event_lift_by_bucket", {})
        ax.plot(range(len(order)), [d.get(str(b), d.get(b, np.nan)) for b in order], marker="o", ms=2, label=nm)
    ax.axhline(1, color="k", lw=0.8)
    ax.set_xticks(range(len(order)), [f"{b // 100:02d}:{b % 100:02d}" for b in order], rotation=90, fontsize=6)
    ax.set_title("Plunge events by time of day (share of events / share of time), all timeframes overlaid")
    ax.legend(fontsize=7, ncol=6)
    fig.tight_layout(); fig.savefig(out / "v2_event_time_overlay.png", dpi=130); plt.close(fig)
    # v3 時段會彈率疊圖
    fig, ax = plt.subplots(figsize=(11, 3.8))
    for l, nm in zip(labs[2:], names[2:]):
        d = res[l]["by_bucket"]
        ys = [(d.get(str(b)) or d.get(b) or {}).get("p_rebound", np.nan) if ((d.get(str(b)) or d.get(b) or {}).get("n", 0) >= 15) else np.nan for b in order]
        ax.plot(range(len(order)), ys, marker="o", ms=2, label=nm)
    ax.axhline(0.5, color="k", lw=0.8)
    ax.set_xticks(range(len(order)), [f"{b // 100:02d}:{b % 100:02d}" for b in order], rotation=90, fontsize=6)
    ax.set_title("P(rebound first) by time of day (buckets with >= 15 events)")
    ax.legend(fontsize=7, ncol=6)
    fig.tight_layout(); fig.savefig(out / "v3_rebound_time_overlay.png", dpi=130); plt.close(fig)
    # v4 特徵 AUC 熱圖
    mat = np.array([[res[l]["ALL"]["auc"].get(f) or np.nan for l in labs] for f in FEATS])
    fig, ax = plt.subplots(figsize=(8, 5))
    im = ax.imshow(mat, cmap="RdBu_r", vmin=0.35, vmax=0.65)
    ax.set_xticks(range(len(labs)), names); ax.set_yticks(range(len(FEATS)), FEATS, fontsize=8)
    for i in range(len(FEATS)):
        for j in range(len(labs)):
            if np.isfinite(mat[i, j]):
                ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", fontsize=7)
    ax.set_title("AUC: rebound vs continue (0.5 = no information)")
    fig.colorbar(im, ax=ax, shrink=0.8)
    fig.tight_layout(); fig.savefig(out / "v4_feature_auc.png", dpi=130); plt.close(fig)
    # v5 年度 × 週期
    years = list(range(2018, 2027))
    mat = np.array([[(res[l]["by_year"].get(str(y)) or res[l]["by_year"].get(y) or {}).get("p_rebound", np.nan) for y in years] for l in labs])
    fig, ax = plt.subplots(figsize=(9, 4))
    im = ax.imshow(mat, cmap="RdYlGn", vmin=0.35, vmax=0.65, aspect="auto")
    ax.set_xticks(range(len(years)), years); ax.set_yticks(range(len(labs)), names)
    for i in range(len(labs)):
        for j in range(len(years)):
            if np.isfinite(mat[i, j]):
                ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", fontsize=7)
    ax.set_title("P(rebound first) by timeframe x year")
    fig.colorbar(im, ax=ax, shrink=0.8)
    fig.tight_layout(); fig.savefig(out / "v5_tf_year.png", dpi=130); plt.close(fig)
    # v6 平均路徑疊圖
    fig, axs = plt.subplots(2, 4, figsize=(12, 5), sharex=True)
    xs = list(range(-8, H_FWD + 1))
    for ax, l, nm in zip(axs.ravel(), labs, names):
        for lab, col in (("rebound", "tab:green"), ("continue", "tab:red")):
            p = res["paths"][l][lab]
            if p:
                ax.plot(xs, p, color=col, label=lab)
        ax.axvline(0, color="k", lw=0.6); ax.axhline(0, color="k", lw=0.6)
        ax.set_title(nm, fontsize=9)
    axs[0, 0].legend(fontsize=7)
    fig.suptitle("Average path in sigma units around the plunge bar (0 = signal bar close)", fontsize=10)
    fig.tight_layout(); fig.savefig(out / "v6_paths.png", dpi=130); plt.close(fig)


if __name__ == "__main__":
    main()
