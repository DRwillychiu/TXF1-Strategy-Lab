"""搶反彈重新研究（11/28，Willy：只用 2025–2026、研究下殺速度與反彈速度＝一次微分、二次微分）。

資料：台指期 1 分 K，2024-06-01 起暖機，統計 2025-01-02～2026-11-25，日盤＋夜盤，乘比例換月調整。
兩半各自看：2025（含 4 月關稅崩跌）、2026（波動放大）；結論要兩半同方向才算數。

數學定義（p＝對數價格，σ1＝前 20 個交易日 1 分 K 對數報酬標準差，不含當下）：
  速度（一次微分） v ＝ dp/dt，單位：σ1／分鐘；< 0 是往下
  加速度（二次微分）a ＝ d²p/dt²；在下跌中 a > 0 ＝ 跌勢在減速
  估計方式：只用「當下以前」的 1 分 K，最小平方法擬合 p(x) ＝ c ＋ v·x ＋ ½·a·x²（x＝分鐘，終點 x＝0）
            → 終點的 v、a 就是當下的速度、加速度（因果版 Savitzky–Golay，沒有用到未來）
  速度變化 dv ＝ a × 窗口長度（窗口內速度改變多少，σ1／分鐘）

事件（每個週期 T＝3、5、10、15、30、60 分，K 棒日夜盤各自切）：
  急殺 fast：最近 4 根報酬 ÷（σ_T × 2）≤ −2，間隔 ≥ 4 根
  緩跌 slow：最近 16 根報酬 ÷（σ_T × 4）≤ −2.5，而且不是急殺，間隔 ≥ 16 根
  下殺幅度 D：窗口內最高價（含窗口前一根收盤）− 窗口內最低價

A. 事件那根收盤時（下殺的形狀）：
  v_end, dv（1 分 K 擬合，窗口＝事件窗口的分鐘數）；bar_acc ＝（後半段報酬 − 前半段報酬）÷ σ_T
  結果：之後 16 根先碰 P ＋ D/3 → 會彈；先碰 P − D/3 → 續殺（沒有優勢＝50%）

B. 低點之後（反彈的速度）——近底進場的現象：
  事件後 8 根內追蹤最新低點 L*；某根 1 分 K 收盤 ≥ L* ＋ b（b ＝ D/4）→ 觸發（只用已收完的 K 棒）
  觸發時量：t_down 下殺花幾分鐘（高點到 L*）、t_up 反彈花幾分鐘（L* 到觸發）
            v_down 下殺平均速度、v_up 反彈平均速度（σ1／分）、ratio ＝ v_up ÷ v_down（V 型對稱程度）
            a_up 反彈段的加速度（L* 到觸發擬合）、ext 事件後又多殺了幾成 D
  結果：進場 E＝觸發收盤；停損 S＝L* − b/4；停利 E ＋ R ×（E − S），R＝1（隨機 50%）、R＝2（隨機 33%）
        1 分 K 判斷先碰哪個；同一分鐘都碰算停損；最多 16 根 T 分 K 的分鐘數；遇到 12 小時以上休市就停（不跨假日）
        另記：觸發後到跌破 L* 以前，最多回補了下殺的幾成（retrace）
分辨力：AUC（0.5＝分不出來），附 Mann–Whitney 的 z 值。

輸出：v2526_out/res.json、events_{fast,slow}_{T}.csv、圖 a1–a6
執行：
  python -I -X utf8 scripts/research/rebound_20261127/rebound_2526.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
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
from step4_backtest import cost_pts  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "SimHei", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False

TFS = [3, 5, 10, 15, 30, 60]
KINDS = {"fast": (4, 2.0), "slow": (16, 2.5)}
H_FWD, ARM = 16, 8
HALVES = {"2025": ("2025-01-01", "2025-12-31 23:59"), "2026": ("2026-01-01", "2026-11-25 23:59")}
FEAT_A = ["z", "v_end", "dv", "bar_acc", "last_share", "night"]
FEAT_B = ["t_down", "t_up", "v_down", "v_up", "ratio", "a_up", "ext", "v_end", "dv", "night"]
FNAME = {"z": "下殺幾個 σ", "v_end": "事件時速度", "dv": "事件時速度變化（加速度）", "bar_acc": "後半段 − 前半段報酬",
         "last_share": "最後一根占比", "night": "夜盤", "t_down": "下殺花幾分鐘", "t_up": "反彈花幾分鐘",
         "v_down": "下殺平均速度", "v_up": "反彈平均速度", "ratio": "反彈速度 ÷ 下殺速度", "a_up": "反彈段加速度",
         "ext": "事件後又多殺幾成"}
SIG1_W = 20 * 1140


def load(src):
    ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2024, 6, 1), dt.date(2026, 11, 25), day_only=False)
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    t64 = np.array(ts, dtype="datetime64[m]")
    lp = np.log(C)
    r1 = np.r_[np.nan, np.diff(lp)]
    gap = np.r_[0, np.diff(t64).astype(np.int64)]
    r1[gap > 1] = np.nan                                     # 跨時段的第一分鐘不算進 σ1
    sig1 = pd.Series(r1).rolling(SIG1_W, min_periods=SIG1_W // 2).std().shift(1).values
    return {"ts": t64, "O": O, "H": H, "L": L, "C": C, "lp": lp, "sess": np.asarray(sess), "sidx": np.asarray(sidx),
            "sig1": sig1, "gap": gap}


def bars(m, T):
    sh = np.where(m["sess"] == 1, m["ts"] - np.timedelta64(6, "h"), m["ts"])
    day = sh.astype("datetime64[D]").astype(np.int64)
    nday = -(-300 // T)
    slot = np.where(m["sess"] == 0, (m["sidx"] - 1) // T, nday + (m["sidx"] - 1) // T)
    key = day * 10000 + slot
    if np.any(np.diff(key) < 0):
        raise SystemExit("K 棒順序錯誤")
    st = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    en = np.r_[st[1:] - 1, len(key) - 1]
    return {"i0": st, "i1": en, "H": np.maximum.reduceat(m["H"], st), "L": np.minimum.reduceat(m["L"], st),
            "C": m["C"][en], "sess": m["sess"][st], "tend": m["ts"][en]}, nday + -(-840 // T)


def quadfit(y):
    """y：依時間排列的對數價格，終點 x＝0；回傳終點速度 v、加速度 a（單位：每分鐘）。"""
    n = len(y)
    if n < 3:
        return np.nan, np.nan
    x = np.arange(-(n - 1), 1, dtype=float)
    c2, c1, _ = np.polyfit(x, y, 2)
    return c1, 2 * c2


def events(z, k, gap):
    ev, last = [], -10 ** 9
    for t in np.flatnonzero(np.nan_to_num(z, nan=0.0) <= -k):
        if t - last >= gap:
            ev.append(t)
            last = t
    return np.array(ev, int)


def first_hit(m, k0, k1, up, dn):
    """從分鐘 k0 到 k1（含）看先碰 up 或 dn；同一分鐘都碰算 dn。回傳 (結果, 分鐘)。"""
    for k in range(k0, k1 + 1):
        if m["L"][k] <= dn:
            return "stop", k
        if m["H"][k] >= up:
            return "target", k
    return "timeout", k1


def horizon_end(m, k0, nmin):
    """k0 起往後 nmin 分鐘列；遇到 12 小時以上的休市就停在休市前。"""
    k1 = min(k0 + nmin - 1, len(m["C"]) - 1)
    g = np.flatnonzero(m["gap"][k0 + 1:k1 + 1] > 720)
    return k0 + int(g[0]) if len(g) else k1


def analyse(m, T, kind):
    N, kz = KINDS[kind]
    b, bpd = bars(m, T)
    n = len(b["C"])
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    zN = np.full(n, np.nan)
    zN[N:] = (lc[N:] - lc[:-N]) / (sig[N:] * math.sqrt(N))
    if kind == "slow":
        z4 = np.full(n, np.nan)
        z4[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
        zN[np.nan_to_num(z4, nan=0.0) <= -2.0] = np.nan       # 急殺另算，這裡只留緩跌
    ev = events(zN, kz, N)
    ev = ev[(ev >= N + 1) & (ev + H_FWD < n) & (b["tend"][ev] >= np.datetime64("2025-01-01"))]
    rows = []
    for t in ev:
        P = b["C"][t]
        k_ev = b["i1"][t]
        s1 = m["sig1"][k_ev]
        if not np.isfinite(s1) or s1 <= 0 or not np.isfinite(sig[t]):
            continue
        w0, w1 = b["i0"][t - N + 1], k_ev
        seg_h = m["H"][w0:w1 + 1]
        hi_in = seg_h.max()
        hi = max(b["C"][t - N], hi_in)
        k_hi = b["i1"][t - N] if b["C"][t - N] >= hi_in else w0 + int(np.argmax(seg_h))
        lo = b["L"][t - N + 1:t + 1].min()
        D = hi - lo
        if D <= 0:
            continue
        # ---- A：事件那根收盤時的速度、加速度（1 分 K，窗口＝事件窗口分鐘）
        v_end, a_end = quadfit(m["lp"][w0:w1 + 1])
        wlen = w1 - w0 + 1
        half = N // 2
        bar_acc = ((lc[t] - lc[t - half]) - (lc[t - half] - lc[t - N])) / sig[t]
        up, dn = P + D / 3, P - D / 3
        labA = "flat"
        for j in range(t + 1, t + 1 + H_FWD):
            hu, hd = b["H"][j] >= up, b["L"][j] <= dn
            if hu or hd:
                labA = "both" if (hu and hd) else ("rebound" if hu else "continue")
                break
        row = {"t": int(t), "time": str(pd.Timestamp(b["tend"][t])), "hhmm": int(pd.Timestamp(b["tend"][t]).strftime("%H%M")),
               "night": int(b["sess"][t] == 1), "z": float(zN[t]), "D_pts": float(D), "D_pct": float(D / P * 100),
               "v_end": float(v_end / s1), "dv": float(a_end * wlen / s1), "bar_acc": float(bar_acc),
               "last_share": float((lc[t] - lc[t - 1]) / (lc[t] - lc[t - N])) if lc[t] != lc[t - N] else np.nan,
               "labelA": labA}
        # ---- B：低點之後的反彈速度
        bb = D / 4
        Ls = m["L"][k_hi:w1 + 1].min()
        k_low = k_hi + int(np.argmin(m["L"][k_hi:w1 + 1]))
        k_arm_end = horizon_end(m, w1 + 1, ARM * T) if w1 + 1 < len(m["C"]) else w1
        k_tr = None
        for k in range(w1 + 1, k_arm_end + 1):
            if m["L"][k] < Ls:
                Ls, k_low = m["L"][k], k
            if m["C"][k] >= Ls + bb:
                k_tr = k
                break
        row.update({"triggered": k_tr is not None})
        if k_tr is not None and k_tr + 1 < len(m["C"]):
            E = m["C"][k_tr]
            S = Ls - bb / 4
            risk = E - S
            t_down = max(k_low - k_hi, 1)
            t_up = max(k_tr - k_low, 1)
            v_down = (math.log(hi) - math.log(Ls)) / (s1 * t_down)
            v_up = (math.log(E) - math.log(Ls)) / (s1 * t_up)
            _, a_up = quadfit(m["lp"][k_low:k_tr + 1]) if k_tr - k_low >= 2 else (np.nan, np.nan)
            k_end = horizon_end(m, k_tr + 1, H_FWD * T)
            res1, k1 = first_hit(m, k_tr + 1, k_end, E + risk, S)
            res2, k2 = first_hit(m, k_tr + 1, k_end, E + 2 * risk, S)
            # 觸發後到跌破 L* 前最多回補幾成
            seg = m["L"][k_tr + 1:k_end + 1]
            brk = np.flatnonzero(seg < Ls)
            kb = k_tr + 1 + int(brk[0]) if len(brk) else k_end
            mx = m["H"][k_tr + 1:kb + 1].max() if kb >= k_tr + 1 else E
            row.update({"time_tr": str(pd.Timestamp(m["ts"][k_tr])), "E": float(E), "risk_pts": float(risk), "b_pts": float(bb),
                        "dist_low_pts": float(E - Ls), "t_down": float(t_down), "t_up": float(t_up),
                        "v_down": float(v_down), "v_up": float(v_up), "ratio": float(v_up / v_down) if v_down > 0 else np.nan,
                        "a_up": float(a_up / s1) if np.isfinite(a_up) else np.nan, "ext": float((P - Ls) / D),
                        "res_R1": res1, "res_R2": res2,
                        "pnl_R1_pts": float(risk if res1 == "target" else (-risk if res1 == "stop" else m["C"][k1] - E)),
                        "retrace": float((mx - Ls) / (hi - Ls)), "broke_low": bool(len(brk)),
                        "cost_pts": float(cost_pts("TXF", E, E + risk))})
            # 低點前後 60 分鐘的速度輪廓（5 分鐘平均速度，σ1／分）
            prof = []
            for x in range(-60, 61, 5):
                k = k_low + x
                if 5 <= k < len(m["C"]):
                    prof.append(float((m["lp"][k] - m["lp"][k - 5]) / (5 * s1)))
                else:
                    prof.append(np.nan)
            row["profile"] = prof
        rows.append(row)
    return pd.DataFrame(rows)


def auc_z(x1, x0):
    x1, x0 = np.asarray(x1, float), np.asarray(x0, float)
    x1, x0 = x1[np.isfinite(x1)], x0[np.isfinite(x0)]
    n1, n0 = len(x1), len(x0)
    if n1 < 8 or n0 < 8:
        return None, None
    rk = pd.Series(np.r_[x1, x0]).rank().values
    a = (rk[:n1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
    se = math.sqrt((n1 + n0 + 1) / (12 * n1 * n0))
    return float(a), float((a - 0.5) / se)


def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def summarise(df):
    out = {}
    for hn, (a, zz) in list(HALVES.items()) + [("ALL", ("2025-01-01", "2026-11-25 23:59"))]:
        d = df[(df.time >= a) & (df.time <= zz)]
        g = {"n": int(len(d))}
        rc = d[d.labelA.isin(["rebound", "continue"])]
        g["A_n"] = int(len(rc))
        g["A_p"] = float((rc.labelA == "rebound").mean()) if len(rc) else None
        g["A_auc"] = {f: auc_z(rc[rc.labelA == "rebound"][f], rc[rc.labelA == "continue"][f]) for f in FEAT_A}
        tr = d[d.triggered & d.get("res_R1", pd.Series(dtype=object)).notna()] if "res_R1" in d else d.iloc[0:0]
        g["B_trig"] = int(len(tr))
        for R in ("R1", "R2"):
            s = tr[tr[f"res_{R}"].isin(["target", "stop"])]
            k = int((s[f"res_{R}"] == "target").sum())
            g[f"B_{R}"] = {"n": int(len(s)), "p": float(k / len(s)) if len(s) else None, "ci": wilson(k, len(s)),
                          "timeout": int((tr[f"res_{R}"] == "timeout").sum())}
        s = tr[tr.res_R1.isin(["target", "stop"])] if len(tr) else tr
        g["B_auc"] = {f: auc_z(s[s.res_R1 == "target"][f], s[s.res_R1 == "stop"][f]) for f in FEAT_B} if len(s) else {}
        if len(tr):
            g["B_med"] = {c: float(tr[c].median()) for c in ("D_pts", "b_pts", "dist_low_pts", "risk_pts", "cost_pts", "t_down", "t_up",
                                                             "v_down", "v_up", "ratio", "retrace")}
            g["B_retrace_q"] = [float(x) for x in np.nanpercentile(tr.retrace, [25, 50, 75])]
            g["B_broke_low"] = float(tr.broke_low.mean())
            g["B_pnl_R1_pts"] = float((tr.pnl_R1_pts - tr.cost_pts).mean())
        out[hn] = g
    # 三分位（全部期間分位點；兩半分開看成功率）
    terc = {}
    tr = df[df.triggered & df.get("res_R1", pd.Series(dtype=object)).isin(["target", "stop"])] if "res_R1" in df else df.iloc[0:0]
    for f in ("v_up", "ratio", "a_up", "t_up", "v_down", "ext", "dv"):
        x = tr[f]
        if x.notna().sum() < 30:
            continue
        q1, q2 = np.nanpercentile(x, [33.3, 66.7])
        terc[f] = {"cuts": [float(q1), float(q2)]}
        for hn, (a, zz) in HALVES.items():
            s0 = tr[(tr.time >= a) & (tr.time <= zz)]
            terc[f][hn] = {}
            for lab, mk in (("low", s0[f] <= q1), ("mid", (s0[f] > q1) & (s0[f] <= q2)), ("high", s0[f] > q2)):
                s = s0[mk]
                terc[f][hn][lab] = {"n": int(len(s)), "p": float((s.res_R1 == "target").mean()) if len(s) else None}
    out["terciles"] = terc
    return out


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "v2526_out"
    out.mkdir(exist_ok=True)
    m = load(src)
    res, profs = {}, {}
    for kind in KINDS:
        for T in TFS:
            df = analyse(m, T, kind)
            s = summarise(df)
            res[f"{kind}_{T}"] = s
            if "profile" in df:
                tr = df[df.triggered & df.res_R1.isin(["target", "stop"])]
                profs[f"{kind}_{T}"] = {lab: np.nanmean(np.array(tr[tr.res_R1 == lab].profile.tolist()), axis=0).tolist()
                                        if (tr.res_R1 == lab).sum() > 0 else None for lab in ("target", "stop")}
                df = df.drop(columns=["profile"])
            df.to_csv(out / f"events_{kind}_{T}.csv", index=False, encoding="utf-8-sig")
            a = s["ALL"]
            print(kind, T, "n", a["n"], "A_p", None if a["A_p"] is None else round(a["A_p"], 3),
                  "trig", a["B_trig"], "R1", a["B_R1"]["n"], None if a["B_R1"]["p"] is None else round(a["B_R1"]["p"], 3),
                  "R2", None if a["B_R2"]["p"] is None else round(a["B_R2"]["p"], 3),
                  "25", s["2025"]["B_R1"]["p"], "26", s["2026"]["B_R1"]["p"], flush=True)
    res["profiles"] = profs
    ntest = sum(1 for k in res if k != "profiles" for h in ("ALL",) for _ in list(res[k][h]["A_auc"]) + list(res[k][h]["B_auc"]))
    res["n_tests"] = ntest
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    figs(out, res)


def figs(out, res):
    keys = [f"{k}_{T}" for k in KINDS for T in TFS]
    lab = lambda k: ("急殺 " if k.startswith("fast") else "緩跌 ") + k.split("_")[1] + "K"
    # a1：近底進場勝率（R=1）兩半
    fig, ax = plt.subplots(figsize=(11, 4.5))
    x = np.arange(len(keys))
    for i, h in enumerate(("2025", "2026")):
        p = [res[k][h]["B_R1"]["p"] or np.nan for k in keys]
        ci = [res[k][h]["B_R1"]["ci"] for k in keys]
        lo = [p[j] - (ci[j][0] if ci[j][0] is not None else np.nan) for j in range(len(keys))]
        hi = [(ci[j][1] if ci[j][1] is not None else np.nan) - p[j] for j in range(len(keys))]
        ax.bar(x + (i - 0.5) * 0.38, p, 0.38, yerr=[lo, hi], capsize=2, label=h, color=["#4C78A8", "#F58518"][i])
    ax.axhline(0.5, color="k", ls="--", lw=1)
    ax.set_xticks(x, [lab(k) for k in keys], rotation=30)
    ax.set_ylabel("先碰停利的機率（盈虧比 1:1）")
    ax.set_title("低點反彈 D/4 就進場：先碰停利（1:1）的機率，虛線＝隨機 50%")
    ax.legend()
    fig.tight_layout(); fig.savefig(out / "a1_near_bottom_win.png", dpi=130); plt.close(fig)
    # a2：分辨力熱圖（低點後特徵，兩半）
    fig, axs = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, h in zip(axs, ("2025", "2026")):
        M = np.array([[(res[k][h]["B_auc"].get(f) or (np.nan, np.nan))[0] or np.nan for k in keys] for f in FEAT_B], float)
        im = ax.imshow(M, cmap="RdBu_r", vmin=0.35, vmax=0.65, aspect="auto")
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                if np.isfinite(M[i, j]):
                    ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=7)
        ax.set_xticks(range(len(keys)), [lab(k) for k in keys], rotation=45, fontsize=8)
        ax.set_yticks(range(len(FEAT_B)), [FNAME[f] for f in FEAT_B])
        ax.set_title(f"{h}：分辨力（>0.5＝數值大較易成功）")
    fig.colorbar(im, ax=axs, shrink=0.7)
    fig.savefig(out / "a2_auc_after_low.png", dpi=130, bbox_inches="tight"); plt.close(fig)
    # a3：速度輪廓（低點前後 60 分鐘）
    fig, axs = plt.subplots(2, 3, figsize=(13, 6.5), sharex=True)
    xs = np.arange(-60, 61, 5)
    for ax, T in zip(axs.flat, TFS):
        pr = res["profiles"].get(f"fast_{T}", {})
        for k_, c, nm in (("target", "#2CA02C", "成功（先碰停利）"), ("stop", "#D62728", "失敗（先碰停損）")):
            if pr.get(k_):
                ax.plot(xs, pr[k_], color=c, label=nm)
        ax.axhline(0, color="k", lw=0.7); ax.axvline(0, color="gray", ls=":")
        ax.set_title(f"急殺 {T}K：低點前後的速度（σ1／分）")
    axs[0, 0].legend(fontsize=8)
    for ax in axs[1]:
        ax.set_xlabel("離最低點幾分鐘")
    fig.tight_layout(); fig.savefig(out / "a3_velocity_profile.png", dpi=130); plt.close(fig)
    # a4：反彈速度三分位的成功率
    fig, axs = plt.subplots(2, 3, figsize=(13, 6.5), sharey=True)
    for ax, T in zip(axs.flat, TFS):
        tc = res[f"fast_{T}"]["terciles"].get("v_up")
        if not tc:
            continue
        for i, h in enumerate(("2025", "2026")):
            ps = [tc[h][q]["p"] or np.nan for q in ("low", "mid", "high")]
            ax.bar(np.arange(3) + (i - 0.5) * 0.38, ps, 0.38, label=h, color=["#4C78A8", "#F58518"][i])
        ax.axhline(0.5, color="k", ls="--", lw=1)
        ax.set_xticks(range(3), ["反彈慢", "中", "反彈快"])
        ax.set_title(f"急殺 {T}K")
    axs[0, 0].legend(fontsize=8); axs[0, 0].set_ylabel("成功率（1:1）")
    fig.suptitle("反彈速度分三組：越快越容易成功嗎？")
    fig.tight_layout(); fig.savefig(out / "a4_vup_terciles.png", dpi=130); plt.close(fig)
    # a5：事件時加速度的分辨力（A）
    fig, ax = plt.subplots(figsize=(11, 4))
    for i, h in enumerate(("2025", "2026")):
        v = [(res[k][h]["A_auc"].get("dv") or (np.nan, np.nan))[0] or np.nan for k in keys]
        ax.bar(x + (i - 0.5) * 0.38, v, 0.38, label=h, color=["#4C78A8", "#F58518"][i])
    ax.axhline(0.5, color="k", ls="--", lw=1); ax.set_ylim(0.3, 0.7)
    ax.set_xticks(x, [lab(k) for k in keys], rotation=30)
    ax.set_title("事件那根收盤時「跌勢在減速」能不能分出會彈：分辨力（0.5＝分不出）")
    ax.legend(); fig.tight_layout(); fig.savefig(out / "a5_event_accel_auc.png", dpi=130); plt.close(fig)
    # a6：回補幾成的分布
    fig, ax = plt.subplots(figsize=(10, 4))
    for i, k in enumerate(keys):
        q = res[k]["ALL"].get("B_retrace_q")
        if q:
            ax.plot([i, i], [q[0], q[2]], color="#4C78A8", lw=6)
            ax.plot(i, q[1], "o", color="k")
    ax.set_xticks(range(len(keys)), [lab(k) for k in keys], rotation=30)
    ax.set_ylabel("回補下殺的幾成")
    ax.set_title("進場後、跌破低點前，最多回補下殺的幾成（中位數與 25–75%）")
    fig.tight_layout(); fig.savefig(out / "a6_retrace.png", dpi=130); plt.close(fig)


if __name__ == "__main__":
    main()
