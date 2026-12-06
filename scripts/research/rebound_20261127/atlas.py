"""下殺與反彈全貌（11/28 Willy：從頭完整研究各個時間區間的下殺與反彈數據，先總整理）。只描述，不判定。

週期：5、10、15、20、30、45、60 分 K（日盤、夜盤各自切）；2018-01～2026-11；換月乘比例調整，點數換回原始點數。
下殺：
  急殺 fast：最近 4 根報酬 ÷ (σ_T × 2) ≤ −2，間隔 ≥ 4 根
  緩跌 slow：最近 16 根報酬 ÷ (σ_T × 4) ≤ −2.5，而且當下不是急殺，間隔 ≥ 16 根
  D＝窗口最高（含窗口前一根收盤）− 窗口最低；下殺時間＝窗口高點到窗口低點的分鐘數
事件後（往後 16 根，遇到 12 小時以上休市就停）：
  續殺＝事件後又跌破窗口低點多少（D 的倍數）；最低點出現在事件後幾分鐘
  反彈＝從最低點到之後最高點的漲幅；回補＝反彈 ÷（窗口最高 − 最低點）；反彈花幾分鐘
  先彈 D/3 還是先殺 D/3（同一分鐘都碰算不明）
分組：年、日夜盤、30 分鐘時段、日線 200 日均線上／下、急殺幅度（D% 三分位）
輸出：atlas_out/events_{kind}_{T}.csv、atlas.json、圖 m1–m4
執行：
  python -I -X utf8 scripts/research/rebound_20261127/atlas.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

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
import asym as AS  # noqa: E402
import asym_opt as AO  # noqa: E402
import vregime as VR  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False
TFS = [5, 10, 15, 20, 30, 45, 60]
KINDS = {"fast": (4, 2.0), "slow": (16, 2.5)}
H = 16


def events_tf(m, T, kind, above):
    N, kz = KINDS[kind]
    b, bpd = AS.bars(m, T)
    n = len(b["C"])
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z = np.full(n, np.nan)
    z[N:] = (lc[N:] - lc[:-N]) / (sig[N:] * math.sqrt(N))
    if kind == "slow":
        z4 = np.full(n, np.nan)
        z4[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
        z[np.nan_to_num(z4, nan=0.0) <= -2.0] = np.nan
    ev = VR.events(z, kz, N)
    ev = ev[(ev >= N + 1) & (ev + H < n) & (b["tend"][ev] >= np.datetime64("2018-01-01"))]
    gap = np.r_[0, np.diff(m["ts"]).astype(np.int64)]
    rows = []
    for t in ev:
        k_ev = b["i1"][t]
        w0 = b["i0"][t - N + 1]
        seg_h = m["H"][w0:k_ev + 1]
        hi_in = seg_h.max()
        HI = max(b["C"][t - N], hi_in)
        k_hi = b["i1"][t - N] if b["C"][t - N] >= hi_in else w0 + int(np.argmax(seg_h))
        seg_l = m["L"][k_hi:k_ev + 1]
        LO = seg_l.min()
        k_lo = k_hi + int(np.argmin(seg_l))
        D = HI - LO
        if D <= 0:
            continue
        k_end = b["i1"][t + H]
        g = np.flatnonzero(gap[k_ev + 1:k_end + 1] > 720)
        if len(g):
            k_end = k_ev + int(g[0])
        if k_end <= k_ev + 1:
            continue
        rat = m["ratio"][k_ev]
        P = m["C"][k_ev]
        Hs, Ls = m["H"][k_ev + 1:k_end + 1], m["L"][k_ev + 1:k_end + 1]
        jl = int(np.argmin(Ls))
        low_after = Ls[jl]
        if low_after < LO:
            lowest, t_low = low_after, jl + 1
        else:
            lowest, t_low = LO, 0
        start = jl if low_after < LO else 0
        peak_seg = Hs[start:]
        jp = int(np.argmax(peak_seg))
        peak = peak_seg[jp]
        up, dn = P + D / 3, P - D / 3
        first = "none"
        for hh, ll in zip(Hs, Ls):
            a, c = hh >= up, ll <= dn
            if a or c:
                first = "both" if (a and c) else ("rebound" if a else "continue")
                break
        ts = pd.Timestamp(m["ts"][k_ev])
        hhmm = ts.hour * 100 + ts.minute
        rows.append({"time": str(ts), "year": ts.year, "night": int(m["sess"][k_ev] == 1),
                     "bucket": (hhmm // 100) * 100 + (30 if hhmm % 100 >= 30 else 0),
                     "above200": int(above[k_ev]), "z": float(z[t]),
                     "D_pts": float(D / rat), "D_pct": float(D / HI * 100), "plunge_min": int(k_lo - k_hi),
                     "speed_pts_min": float(D / rat / max(k_lo - k_hi, 1)),
                     "ext_D": float((LO - lowest) / D), "new_low": int(low_after < LO), "t_low_min": int(t_low),
                     "rebound_pts": float((peak - lowest) / rat), "retrace": float((peak - lowest) / (HI - lowest)),
                     "t_up_min": int(jp), "end_D": float((m["C"][k_end] - P) / D),
                     "mfe_D": float((Hs.max() - P) / D), "mae_D": float((P - Ls.min()) / D), "first": first})
    return pd.DataFrame(rows)


def q(x, p):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(np.percentile(x, p)) if len(x) else None


def summ(d):
    if not len(d):
        return {"n": 0}
    rc = d[d["first"].isin(["rebound", "continue"])]
    return {"n": int(len(d)), "per_year": float(len(d) / 8.9),
            "D_pts_med": q(d.D_pts, 50), "D_pct_med": q(d.D_pct, 50), "plunge_min_med": q(d.plunge_min, 50), "speed_med": q(d.speed_pts_min, 50),
            "new_low_share": float(d.new_low.mean()), "ext_med": q(d.ext_D, 50), "ext_p75": q(d.ext_D, 75), "t_low_med": q(d[d.new_low == 1].t_low_min, 50),
            "retrace_q": [q(d.retrace, p) for p in (25, 50, 75, 90)], "rebound_pts_med": q(d.rebound_pts, 50), "rebound_pts_p90": q(d.rebound_pts, 90),
            "t_up_med": q(d.t_up_min, 50), "ret50_share": float((d.retrace >= 0.5).mean()), "ret100_share": float((d.retrace >= 1.0).mean()),
            "p_rebound_first": float((rc["first"] == "rebound").mean()) if len(rc) else None, "end_D_med": q(d.end_D, 50),
            "mfe_med": q(d.mfe_D, 50), "mae_med": q(d.mae_D, 50)}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "atlas_out"
    out.mkdir(exist_ok=True)
    m = AS.load(src)
    above = AO.daily_above200(m)
    sel = m["ts"] >= np.datetime64("2018-01-01")
    hh = m["hhmm"][sel]
    bk = (hh // 100) * 100 + (hh % 100 >= 30) * 30
    tshare = pd.Series(bk).value_counts(normalize=True).to_dict()
    res = {"time_share": {int(k): float(v) for k, v in tshare.items()}}
    for kind in KINDS:
        for T in TFS:
            d = events_tf(m, T, kind, above)
            d.to_csv(out / f"events_{kind}_{T}.csv", index=False, encoding="utf-8-sig")
            key = f"{kind}_{T}"
            g = {"ALL": summ(d)}
            g["by_year"] = {int(y): summ(s) for y, s in d.groupby("year")}
            g["by_session"] = {("夜盤" if k else "日盤"): summ(s) for k, s in d.groupby("night")}
            g["by_regime"] = {({1: "200 日線上", 0: "200 日線下", -1: "無資料"}[k]): summ(s) for k, s in d.groupby("above200")}
            cuts = np.percentile(d.D_pct, [33.3, 66.7]) if len(d) > 30 else [np.inf, np.inf]
            g["by_size"] = {nm: summ(d[mk]) for nm, mk in (("小", d.D_pct <= cuts[0]), ("中", (d.D_pct > cuts[0]) & (d.D_pct <= cuts[1])), ("大", d.D_pct > cuts[1]))}
            g["size_cuts_pct"] = [float(c) for c in cuts]
            evs = d.bucket.value_counts(normalize=True).to_dict()
            g["by_bucket"] = {int(k): summ(s) | {"lift": float(evs[k] / tshare[k]) if k in tshare else None} for k, s in d.groupby("bucket")}
            res[key] = g
            a = g["ALL"]
            print(key, a["n"], "D", round(a["D_pts_med"] or 0), "pct", round(a["D_pct_med"] or 0, 2), "newlow", round(a["new_low_share"], 2),
                  "retrace q", [round(x, 2) for x in a["retrace_q"]], "p_reb", round(a["p_rebound_first"] or 0, 3), flush=True)
    (out / "atlas.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    figs(out, res)


def figs(out, res):
    # m1：各週期回補分布（急殺）
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for i, T in enumerate(TFS):
        qq = res[f"fast_{T}"]["ALL"]["retrace_q"]
        ax.plot([i, i], [qq[0], qq[2]], lw=8, color="#4C78A8")
        ax.plot(i, qq[1], "o", color="k")
        ax.plot(i, qq[3], "^", color="#F58518")
    ax.set_xticks(range(len(TFS)), [f"{T}K" for T in TFS])
    ax.set_ylabel("回補下殺的幾成")
    ax.set_title("急殺後最多回補幾成（藍條 25–75%、黑點中位數、橘三角 90%）")
    fig.tight_layout(); fig.savefig(out / "m1_retrace_by_tf.png", dpi=130); plt.close(fig)
    # m2：逐年 急殺次數與 D 點數（15K、45K）
    fig, axs = plt.subplots(1, 2, figsize=(12, 4))
    for T, c in ((15, "#4C78A8"), (45, "#F58518")):
        by = res[f"fast_{T}"]["by_year"]
        ys = sorted(int(y) for y in by)
        axs[0].plot(ys, [by[y]["n"] for y in ys], "o-", color=c, label=f"{T}K")
        axs[1].plot(ys, [by[y]["D_pts_med"] for y in ys], "o-", color=c, label=f"{T}K")
    axs[0].set_title("每年急殺次數"); axs[1].set_title("急殺幅度中位數（點）")
    for ax in axs:
        ax.legend()
    fig.tight_layout(); fig.savefig(out / "m2_year.png", dpi=130); plt.close(fig)
    # m3：時段（15K、45K）急殺倍數與回補中位數
    fig, axs = plt.subplots(2, 1, figsize=(13, 6.5), sharex=True)
    allb = sorted({int(b) for T in (15, 45) for b in res[f"fast_{T}"]["by_bucket"]}, key=lambda b: (b < 845, b))
    x = np.arange(len(allb))
    for i, (T, c) in enumerate(((15, "#4C78A8"), (45, "#F58518"))):
        bb = res[f"fast_{T}"]["by_bucket"]
        axs[0].bar(x + (i - 0.5) * 0.4, [(bb.get(b) or bb.get(str(b)) or {}).get("lift") or 0 for b in allb], 0.4, color=c, label=f"{T}K")
        axs[1].bar(x + (i - 0.5) * 0.4, [((bb.get(b) or {}).get("retrace_q") or [0, 0])[1] for b in allb], 0.4, color=c, label=f"{T}K")
    axs[0].axhline(1, color="k", lw=0.8); axs[0].set_title("急殺發生倍數（事件占比 ÷ 時間占比）")
    axs[1].set_title("回補中位數")
    axs[1].set_xticks(x, [f"{b // 100:02d}:{b % 100:02d}" for b in allb], rotation=60, fontsize=7)
    axs[0].legend()
    fig.tight_layout(); fig.savefig(out / "m3_bucket.png", dpi=130); plt.close(fig)
    # m4：先彈機率 各週期 × 急殺／緩跌
    fig, ax = plt.subplots(figsize=(10, 4))
    for i, (kind, c) in enumerate((("fast", "#4C78A8"), ("slow", "#F58518"))):
        ax.bar(np.arange(len(TFS)) + (i - 0.5) * 0.4, [res[f"{kind}_{T}"]["ALL"]["p_rebound_first"] or 0 for T in TFS], 0.4, color=c,
               label={"fast": "急殺", "slow": "緩跌"}[kind])
    ax.axhline(0.5, color="k", ls="--")
    ax.set_xticks(range(len(TFS)), [f"{T}K" for T in TFS]); ax.set_ylim(0.3, 0.7)
    ax.set_title("事件收盤後先彈 D/3 的機率（虛線＝50%）"); ax.legend()
    fig.tight_layout(); fig.savefig(out / "m4_first_touch.png", dpi=130); plt.close(fig)


if __name__ == "__main__":
    main()
