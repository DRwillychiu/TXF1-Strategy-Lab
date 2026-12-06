"""搶反彈總整理（11/28）：時間維度出現機率、各年度、各週期，以及「不通過」的拆解。

A. 下殺低點的時間維度（3%、5% 下殺，2018–2026，事後確認的低點，描述用）：
   每小時：低點占比 ÷ 該小時交易分鐘占比（＞1 表示比平常多）；星期幾；月份；年度（段數、下殺時間、4 小時回補、再破底）
B. 近底進場（VNEAR，已寫死的回測）拆解：
   - 停損原因：再破底（之後跌破急殺最低點）vs 被洗掉（停損後保險時間內又到原本的停利）
   - 停損放寬掃描：停損放在 L* − x·B，x＝0.5（原規則）、1、2、3、5，停利價不變；樣本內、樣本外分開
   - 年度 × 週期、日盤 × 夜盤、連假前
   注意：B 是看過 2018–2026 之後的拆解，只能拿來提出新假設；新規則要重新寫死、用樣本內挑、樣本外檢查。
輸出：summary_out/summary.json、4 張圖
執行：
  python -I -X utf8 scripts/research/rebound_20261127/rebound_summary.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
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
import vmulti as VM  # noqa: E402
import vnear as VN  # noqa: E402

TFS = (3, 5, 10, 15, 30, 60)
P_NOW = 37854.0
XS = (0.5, 1.0, 2.0, 3.0, 5.0)


def hour_bucket(ts):
    h = ts.hour
    return h if h != 8 else 9 if ts.minute > 45 else 8   # 08:46–08:59 併到 9 點那格


def part_a(base: Path, m):
    res = {}
    t64 = m["ts"]
    sel = t64 >= np.datetime64("2018-01-01")
    hours = ((t64[sel] - t64[sel].astype("datetime64[D]")).astype(int) // 60)
    hours = np.where(hours == 8, 9, hours)
    tot = len(hours)
    time_share = {int(h): float(np.mean(hours == h)) for h in np.unique(hours)}
    for th in ("3", "5"):
        df = pd.read_csv(base / "plunge_fingerprint" / f"legs_features_{th}pct.csv", parse_dates=["low_time"])
        df["hour"] = [hour_bucket(t) for t in df.low_time]
        df["year"] = df.low_time.dt.year
        df["wd"] = df.low_time.dt.weekday
        df["month"] = df.low_time.dt.month
        df["recent"] = df.low_time >= "2025-07-01"
        out = {"n": int(len(df))}
        hr = {}
        for h in sorted(time_share):
            for lab, sub in (("all", df), ("past", df[~df.recent]), ("recent", df[df.recent])):
                share = float(np.mean(sub.hour == h)) if len(sub) else 0.0
                hr.setdefault(h, {})[lab] = {"share": share, "lift": share / time_share[h] if time_share[h] else None}
            hr[h]["time_share"] = time_share[h]
        out["by_hour"] = hr
        out["by_weekday"] = {int(w): {"n": int((df.wd == w).sum()), "share": float(np.mean(df.wd == w)),
                                      "rebreak": float(df[df.wd == w].next_low_lower.mean()) if (df.wd == w).any() else None} for w in range(5)}
        out["by_month"] = {int(mo): int((df.month == mo).sum()) for mo in range(1, 13)}
        out["by_year"] = {int(y): {"n": int(len(g)), "down_pct_med": float(g.down_pct.median()), "down_hours_med": float(g.down_hours.median()),
                                   "reb4h_med": float(g.rebound_frac_4h.median()), "retrace_med": float(g.retrace.median()),
                                   "rebreak": float(g.next_low_lower.mean()), "night_share": float(np.mean(g["where"] == "night")),
                                   "open_share": float(np.mean(g["where"] == "day_open"))} for y, g in df.groupby("year")}
        out["by_where"] = {w: {"n": int(len(g)), "rebreak": float(g.next_low_lower.mean()), "retrace_med": float(g.retrace.median()),
                               "reb4h_med": float(g.rebound_frac_4h.median())} for w, g in df.groupby("where")}
        res[th] = out
    return res, time_share


def part_b(base: Path, m):
    s60 = VN.sigma60_per_min(m)
    res = {}
    allrows = []
    for T in TFS:
        cap = VM.CAP_BARS * T
        for per in ("IS", "OOS"):
            df = pd.read_csv(base / "vnear_out" / f"trades_T{T}_{per}.csv")
            rows = []
            for _, t in df.iterrows():
                e = int(t.entry_min)
                P = m["C"][e]
                Lst = P * (1 - t.entry_above_low_today / P_NOW)
                B = t.B_frac * P
                risk = P * t.risk_today / P_NOW
                tgt = P + t.R * risk
                Praw = t.risk_pts / (t.risk_today / P_NOW) if t.risk_today > 0 else m["Craw"][e]
                cost_pct = t.cost / Praw * 100
                a, z = e + 1, min(e + 1 + cap, len(m["C"]))
                lows, highs = m["L"][a:z], m["H"][a:z]
                rebreak = bool(len(lows) and lows.min() < Lst)
                r_ = {"tf": T, "period": per, "year": int(t.year), "kind": t.kind, "net_pct": float(t.net_pct), "sess": int(t.sess),
                      "hour": int(t.hour), "rebreak": rebreak, "gap_pts": float(t.gap_pts), "try": int(t["try"])}
                # 停損後，保險時間內有沒有又到原停利
                if t.kind == "stop":
                    r_["washed_then_target"] = bool(len(highs) and highs.max() >= tgt)
                for x in XS:
                    stop = Lst - x * B
                    rr = VN.bracket(m, e, P, stop, tgt, cap)
                    if rr is None:
                        r_[f"x{x:g}"] = np.nan
                        continue
                    xx, px, kind = rr
                    r_[f"x{x:g}"] = (px / P - 1) * 100 - cost_pct
                rows.append(r_)
            allrows += rows
            d = pd.DataFrame(rows)
            if d.empty:
                continue
            st = d[d.kind == "stop"]
            res[f"T{T}_{per}"] = {
                "n": int(len(d)), "stop_share": float(len(st) / len(d)),
                "stop_rebreak_share": float(st.rebreak.mean()) if len(st) else None,
                "stop_washed_then_target": float(st.washed_then_target.mean()) if len(st) else None,
                "sweep": {f"x{x:g}": {"mean_pct": float(d[f"x{x:g}"].mean()), "t": float(d[f"x{x:g}"].mean() / (d[f"x{x:g}"].std(ddof=1) / math.sqrt(d[f"x{x:g}"].notna().sum())))}
                          for x in XS},
                "night_mean_pct": float(d[d.sess == 1].net_pct.mean()) if (d.sess == 1).any() else None,
                "day_mean_pct": float(d[d.sess == 0].net_pct.mean()) if (d.sess == 0).any() else None,
                "first_try_mean_pct": float(d[d["try"] == 1].net_pct.mean()), "second_try_mean_pct": float(d[d["try"] == 2].net_pct.mean()) if (d["try"] == 2).any() else None,
                "by_year": {int(y): float(g.net_pct.mean()) for y, g in d.groupby("year")}}
    return res, pd.DataFrame(allrows)


def figures(base: Path, A, ts_share, B, rows):
    out = base / "summary_out"
    # 1 低點小時分布
    hs = sorted(ts_share)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    x = np.arange(len(hs))
    for off, lab, col in ((-0.2, "past", "tab:blue"), (0.2, "recent", "tab:red")):
        ax.bar(x + off, [A["3"]["by_hour"][h][lab]["lift"] for h in hs], width=0.4, color=col, label=f"3% lows {lab} (2018-2025H1 / 2025H2-)")
    ax.axhline(1, color="k", lw=0.8)
    ax.set_xticks(x, [f"{h:02d}" for h in hs])
    ax.set_ylabel("share of lows / share of time")
    ax.set_title("When do plunge lows happen? (>1 = more than normal)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "s_fig1_low_hour_lift.png", dpi=130); plt.close(fig)
    # 2 年度輪廓
    yrs = sorted(A["3"]["by_year"])
    by = A["3"]["by_year"]
    fig, axs = plt.subplots(2, 2, figsize=(9, 5.5))
    for axx, key, ttl in ((axs[0, 0], "n", "number of 3% plunge legs"), (axs[0, 1], "down_hours_med", "median decline hours"),
                          (axs[1, 0], "reb4h_med", "median rebound in 4h (share of drop)"), (axs[1, 1], "rebreak", "share re-broken later")):
        axx.bar([str(y) for y in yrs], [by[y][key] for y in yrs], color="tab:gray")
        axx.set_title(ttl, fontsize=9)
        axx.tick_params(labelsize=7)
    fig.tight_layout(); fig.savefig(out / "s_fig2_year_profile.png", dpi=130); plt.close(fig)
    # 3 週期 × 年度
    years = list(range(2018, 2027))
    mat = np.full((len(TFS), len(years)), np.nan)
    for i, T in enumerate(TFS):
        for j, y in enumerate(years):
            per = "IS" if y <= 2023 else "OOS"
            v = B.get(f"T{T}_{per}", {}).get("by_year", {}).get(y)
            if v is not None:
                mat[i, j] = v * P_NOW / 100
    fig, ax = plt.subplots(figsize=(9, 3.6))
    im = ax.imshow(mat, cmap="RdYlGn", vmin=-60, vmax=60, aspect="auto")
    ax.set_xticks(range(len(years)), years); ax.set_yticks(range(len(TFS)), [f"{T}K" for T in TFS])
    for i in range(len(TFS)):
        for j in range(len(years)):
            if np.isfinite(mat[i, j]):
                ax.text(j, i, f"{mat[i, j]:.0f}", ha="center", va="center", fontsize=7)
    ax.set_title("Near-bottom rebound: net points per trade (today's scale) by timeframe x year")
    fig.colorbar(im, ax=ax, shrink=0.8)
    fig.tight_layout(); fig.savefig(out / "s_fig3_tf_year.png", dpi=130); plt.close(fig)
    # 4 停損放寬掃描
    fig, ax = plt.subplots(figsize=(8, 4))
    for T, col in zip(TFS, plt.cm.viridis(np.linspace(0, 0.9, len(TFS)))):
        for per, ls in (("IS", "-"), ("OOS", "--")):
            s = B.get(f"T{T}_{per}")
            if not s:
                continue
            ax.plot(XS, [s["sweep"][f"x{x:g}"]["mean_pct"] * P_NOW / 100 for x in XS], ls, color=col, marker="o", ms=3, label=f"{T}K {per}")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlabel("stop = plunge low - x * B   (rule used x = 0.5)")
    ax.set_ylabel("net points per trade (today's scale)")
    ax.set_title("What if the stop were wider? (same target price)")
    ax.legend(fontsize=7, ncol=3)
    fig.tight_layout(); fig.savefig(out / "s_fig4_stop_sweep.png", dpi=130); plt.close(fig)


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    (base / "summary_out").mkdir(exist_ok=True)
    m = VM.load_min(src, "test")
    A, ts_share = part_a(base, m)
    B, rows = part_b(base, m)
    rows.to_csv(base / "summary_out" / "vnear_trade_diagnosis.csv", index=False, encoding="utf-8-sig")
    figures(base, A, ts_share, B, rows)
    (base / "summary_out" / "summary.json").write_text(json.dumps({"A": A, "B": B}, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print("A3 hours lift all:", {h: round(v["all"]["lift"], 2) for h, v in A["3"]["by_hour"].items() if isinstance(v, dict) and "all" in v})
    print("A3 recent lift:", {h: round(v["recent"]["lift"], 2) for h, v in A["3"]["by_hour"].items()})
    print("A3 weekday:", A["3"]["by_weekday"])
    print("A3 by_where:", A["3"]["by_where"])
    for y, v in A["3"]["by_year"].items():
        print("A3", y, {k: round(x, 2) for k, x in v.items()})
    for k, v in B.items():
        print("B", k, {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items() if kk not in ("sweep", "by_year")},
              "sweep", {x: round(s["mean_pct"] * P_NOW / 100, 1) for x, s in v["sweep"].items()})


if __name__ == "__main__":
    main()
