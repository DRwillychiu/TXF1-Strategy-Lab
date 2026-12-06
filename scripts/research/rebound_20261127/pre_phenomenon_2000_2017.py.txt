"""前置研究：2000–2017 年反彈現象描述（只讀 2018-01-01 之前的資料）。

Willy 11/27 裁決（ev_20261127174249_16a8）：
  前置研究 2000–2017；樣本內 2018–2023；樣本外 2024–2026；2018 前不得用來定參數或判定通過。
本程式讀到第一筆 2018 年資料就停止，2018 以後一根都不讀。

只用日盤（08:46–13:45 的 1 分 K）。2017-05-15 起才有夜盤，為了前後一致，夜盤不納入。
TXF1 是近月連續，沒有做換約價差調整（已知限制）。

輸出（out 資料夾）：
  daily_2000_2017.csv       每日特徵與之後報酬
  summary.json              所有表格數字
  fig1_zbucket.png          依「當日偏離幾個標準差」分組的之後報酬
  fig2_intraday_path.png    大跌日與隔天的盤中平均走勢
  fig3_swinglow_volume.png  事後定義的反彈低點前後成交量與價格
  fig4_yearly.png           大跌日之後 5 日報酬，逐年

執行：
  python -I -X utf8 scripts/research/rebound_20261127/pre_phenomenon_2000_2017.py ^
      .cache/quotes_merged/TXF1_1min_merged_20261125.txt ^
      docs/research/rebound_20261127/pre_2000_2017
"""
from __future__ import annotations

import csv
import json
import math
import random
import statistics as st
import sys
from pathlib import Path

END_YEAR_EXCL = 2018
COST = 10.0  # 點，來回
SEED = 20261127


# ---------- 讀資料 ----------
def minute_index(hhmm: int) -> int:
    """08:46 → 1 … 13:45 → 300（K 棒時間為結束時間）。"""
    h, m = divmod(hhmm, 100)
    return (h * 60 + m) - (8 * 60 + 45)


def load_days(path: Path):
    days = []
    cur = None
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            ds = p[0].strip()
            y = int(ds[:4])
            if y >= END_YEAR_EXCL:
                break
            t = p[1].strip()
            hhmm = int(t[0:2]) * 100 + int(t[3:5])
            if not (846 <= hhmm <= 1345):
                continue
            o, h, l, c = (float(p[2]), float(p[3]), float(p[4]), float(p[5]))
            v = float(p[8])
            if cur is None or cur["date"] != ds:
                if cur is not None:
                    days.append(cur)
                cur = {"date": ds, "year": y, "open": o, "high": h, "low": l, "close": c,
                       "vol": 0.0, "low_min": minute_index(hhmm), "path": {}, "vpath": {}}
            if h > cur["high"]:
                cur["high"] = h
            if l < cur["low"]:
                cur["low"] = l
                cur["low_min"] = minute_index(hhmm)
            cur["close"] = c
            cur["vol"] += v
            mi = minute_index(hhmm)
            cur["path"][mi] = c
            cur["vpath"][mi] = cur["vpath"].get(mi, 0.0) + v
    if cur is not None:
        days.append(cur)
    return days


def price_at(day, mi):
    """mi 分鐘（含）以前最後一根收盤；沒有就用開盤。"""
    best = None
    for k in range(mi, 0, -1):
        if k in day["path"]:
            best = day["path"][k]
            break
    return best if best is not None else day["open"]


# ---------- 統計工具 ----------
def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    ph = k / n
    den = 1 + z * z / n
    cen = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (round(cen - half, 4), round(cen + half, 4))


def describe(xs):
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = st.mean(xs)
    sd = st.stdev(xs)
    wins = sum(1 for x in xs if x > 0)
    return {"n": n, "mean": round(m, 6), "median": round(st.median(xs), 6),
            "t": round(m / (sd / math.sqrt(n)), 2) if sd > 0 else None,
            "win": round(wins / n, 4), "win_ci95": wilson(wins, n)}


def episodes(idx_list, gap=10):
    """事件相隔 ≤ gap 個交易日併成同一段。"""
    eps = 0
    last = None
    for i in idx_list:
        if last is None or i - last > gap:
            eps += 1
        last = i
    return eps


def placebo_p(all_vals, obs_mean, n, draws=2000, seed=SEED):
    rng = random.Random(seed)
    pool = [x for x in all_vals if x is not None]
    if n == 0 or not pool:
        return None
    ge = 0
    for _ in range(draws):
        s = rng.sample(pool, n) if n <= len(pool) else [rng.choice(pool) for _ in range(n)]
        if st.mean(s) >= obs_mean:
            ge += 1
    return round(ge / draws, 4)


# ---------- 特徵 ----------
def build(days):
    rows = []
    for i, d in enumerate(days):
        r = {"i": i, "date": d["date"], "year": d["year"], "close": d["close"]}
        if i >= 21:
            pc = days[i - 1]["close"]
            rets = [days[j]["close"] / days[j - 1]["close"] - 1 for j in range(i - 20, i)]
            vols = [days[j]["vol"] for j in range(i - 20, i)]
            sig = st.stdev(rets)
            ret = d["close"] / pc - 1
            rng_ = d["high"] - d["low"]
            r.update({
                "ret": ret, "sigma20": sig, "z": ret / sig if sig > 0 else None,
                "gap": d["open"] / pc - 1,
                "gap_z": (d["open"] / pc - 1) / sig if sig > 0 else None,
                "cum3": d["close"] / days[i - 3]["close"] - 1,
                "dd20": d["close"] / max(x["close"] for x in days[i - 19:i + 1]) - 1,
                "volratio": d["vol"] / st.mean(vols) if st.mean(vols) > 0 else None,
                "close_loc": (d["close"] - d["low"]) / rng_ if rng_ > 0 else None,
                "low_min": d["low_min"],
                # 盤中分段（相對前一日收盤的報酬）
                "seg_gap": d["open"] / pc - 1,
                "seg_0845_0900": price_at(d, 15) / d["open"] - 1,
                "seg_0900_1330": price_at(d, 285) / price_at(d, 15) - 1,
                "seg_1330_1345": d["close"] / price_at(d, 285) - 1,
                "ret_to_1330": price_at(d, 285) / pc - 1,
            })
        # 之後的報酬（點數與 %），以當日 13:45 收盤買進為基準
        for h in (1, 3, 5, 10):
            if i + h < len(days):
                r[f"fwd{h}_pct"] = days[i + h]["close"] / d["close"] - 1
                r[f"fwd{h}_pts"] = days[i + h]["close"] - d["close"]
        if i + 1 < len(days):
            nd = days[i + 1]
            r["next_gap_pct"] = nd["open"] / d["close"] - 1
            r["next_gap_pts"] = nd["open"] - d["close"]
            r["next_open_to_close_pct"] = nd["close"] / nd["open"] - 1
            r["next_0845_0900_pct"] = price_at(nd, 15) / nd["open"] - 1
            r["next_0900_close_pct"] = nd["close"] / price_at(nd, 15) - 1
        if i + 5 < len(days):
            r["mae5_pct"] = min(x["low"] for x in days[i + 1:i + 6]) / d["close"] - 1
        rows.append(r)
    return rows


def low_bucket(mi):
    if mi is None:
        return None
    if mi <= 15:
        return "08:45-09:00"
    if mi <= 45:
        return "09:00-09:30"
    if mi <= 105:
        return "09:30-10:30"
    if mi <= 225:
        return "10:30-12:30"
    if mi <= 285:
        return "12:30-13:30"
    return "13:30-13:45"


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    days = load_days(src)
    rows = build(days)
    valid = [r for r in rows if r.get("z") is not None]
    res = {"data": {"first_day": days[0]["date"], "last_day": days[-1]["date"],
                    "n_days": len(days), "n_days_with_features": len(valid)}}

    # 1. 依偏離標準差分組
    buckets = [(-99, -3), (-3, -2), (-2, -1), (-1, 0), (0, 1), (1, 2), (2, 99)]
    zt = []
    for lo, hi in buckets:
        sel = [r for r in valid if lo < r["z"] <= hi]
        zt.append({"z_range": f"({lo},{hi}]", "days": len(sel),
                   "fwd1_pct": describe([r.get("fwd1_pct") for r in sel]),
                   "fwd5_pct": describe([r.get("fwd5_pct") for r in sel]),
                   "fwd1_pts": describe([r.get("fwd1_pts") for r in sel]),
                   "fwd5_pts": describe([r.get("fwd5_pts") for r in sel]),
                   "next_gap_pts": describe([r.get("next_gap_pts") for r in sel]),
                   "mae5_pct": describe([r.get("mae5_pct") for r in sel])})
    res["z_buckets"] = zt
    res["all_days"] = {k: describe([r.get(k) for r in valid])
                       for k in ("fwd1_pct", "fwd5_pct", "fwd1_pts", "fwd5_pts", "next_gap_pts")}

    # 2. 大跌日事件（z ≤ −2）：特徵、之後報酬、安慰劑、段數
    ev = [r for r in valid if r["z"] <= -2]
    ev_idx = [r["i"] for r in ev]
    res["event_z_le_-2"] = {
        "n": len(ev), "episodes_10d": episodes(ev_idx),
        "features_mean": {k: round(st.mean([r[k] for r in ev if r.get(k) is not None]), 4)
                          for k in ("ret", "gap", "cum3", "dd20", "volratio", "close_loc",
                                    "seg_gap", "seg_0845_0900", "seg_0900_1330", "seg_1330_1345")},
        "features_mean_all_days": {k: round(st.mean([r[k] for r in valid if r.get(k) is not None]), 4)
                                   for k in ("volratio", "close_loc", "seg_1330_1345")},
        "low_time_share": {},
        "low_time_share_all_days": {},
    }
    for name, pool in (("low_time_share", ev), ("low_time_share_all_days", valid)):
        cnt = {}
        for r in pool:
            b = low_bucket(r["low_min"])
            cnt[b] = cnt.get(b, 0) + 1
        res["event_z_le_-2"][name] = {k: round(v / len(pool), 4) for k, v in sorted(cnt.items())}
    fwd = {}
    for k in ("next_gap_pts", "next_0845_0900_pct", "next_0900_close_pct", "next_open_to_close_pct",
              "fwd1_pts", "fwd3_pts", "fwd5_pts", "fwd10_pts", "fwd1_pct", "fwd5_pct", "mae5_pct"):
        d = describe([r.get(k) for r in ev])
        if k in ("fwd1_pct", "fwd5_pct", "fwd1_pts", "fwd5_pts", "fwd3_pts", "fwd10_pts", "next_gap_pts"):
            obs = d.get("mean")
            if obs is not None:
                d["placebo_p"] = placebo_p([r.get(k) for r in valid], obs, d["n"])
        fwd[k] = d
    for h in (1, 3, 5, 10):
        fwd[f"fwd{h}_pts_net10"] = describe([r[f"fwd{h}_pts"] - COST for r in ev if r.get(f"fwd{h}_pts") is not None])
    res["event_z_le_-2"]["forward"] = fwd

    # 逐年
    yearly = []
    for y in range(2000, END_YEAR_EXCL):
        sel = [r for r in ev if r["year"] == y]
        if sel:
            yearly.append({"year": y, "n": len(sel),
                           "fwd5_pts": describe([r.get("fwd5_pts") for r in sel]).get("mean"),
                           "fwd1_pts": describe([r.get("fwd1_pts") for r in sel]).get("mean")})
    res["event_z_le_-2"]["yearly"] = yearly

    # 3. 反彈 vs 續跌（同為 z ≤ −2，用當天收盤前就知道的特徵比較）
    up = [r for r in ev if r.get("fwd5_pct") is not None and r["fwd5_pct"] > 0]
    dn = [r for r in ev if r.get("fwd5_pct") is not None and r["fwd5_pct"] <= 0]
    comp = {}
    for k in ("ret", "z", "gap", "cum3", "dd20", "volratio", "close_loc", "seg_1330_1345", "sigma20"):
        a = [r[k] for r in up if r.get(k) is not None]
        b = [r[k] for r in dn if r.get(k) is not None]
        if len(a) > 1 and len(b) > 1:
            diff = st.mean(a) - st.mean(b)
            se = math.sqrt(st.variance(a) / len(a) + st.variance(b) / len(b))
            comp[k] = {"rebound_mean": round(st.mean(a), 4), "continue_mean": round(st.mean(b), 4),
                       "diff_t": round(diff / se, 2) if se > 0 else None}
    res["rebound_vs_continue_z_le_-2"] = {"n_rebound": len(up), "n_continue": len(dn), "features": comp}

    # 4. 尾盤同向（B 的前置檢查）：13:30 前跌 ≥ 1.5% 的日子，13:30–13:45 報酬
    for tag, lo in (("to1330_le_-1.5pct", -0.015), ("to1330_le_-3pct", -0.03)):
        sel = [r for r in valid if r["ret_to_1330"] <= lo]
        res[f"close_window_{tag}"] = {
            "seg_1330_1345_pct": describe([r["seg_1330_1345"] for r in sel]),
            "next_gap_pts": describe([r.get("next_gap_pts") for r in sel]),
            "years_with_00631L(2014-10+)": describe([r["seg_1330_1345"] for r in sel if r["date"] >= "2014/10"]),
            "years_before_2014-10": describe([r["seg_1330_1345"] for r in sel if r["date"] < "2014/10"]),
        }
    res["close_window_all_days"] = describe([r["seg_1330_1345"] for r in valid])

    # 5. 開盤跳空（A 的前置檢查；2017-05 前沒有夜盤）：跳空 ≤ −2σ
    gd = [r for r in valid if r.get("gap_z") is not None and r["gap_z"] <= -2]
    res["gap_down_le_-2sigma"] = {
        "n": len(gd), "episodes_10d": episodes([r["i"] for r in gd]),
        "open_to_0900_pct": describe([r["seg_0845_0900"] for r in gd]),
        "0900_to_close_pct": describe([r["seg_0900_1330"] + r["seg_1330_1345"] for r in gd]),
        "all_days_open_to_0900_pct": describe([r["seg_0845_0900"] for r in valid]),
        "all_days_0900_to_close_pct": describe([r["seg_0900_1330"] + r["seg_1330_1345"] for r in valid]),
    }

    # 6. 事後定義的反彈低點（不可交易，只描述前後發生什麼）
    closes = [d["close"] for d in days]
    lows_idx = []
    for i in range(30, len(days) - 11):
        if closes[i] == min(closes[i - 10:i + 11]) and closes[i + 5] / closes[i] - 1 >= 0.03 \
                and closes[i] / max(closes[i - 20:i + 1]) - 1 <= -0.05:
            lows_idx.append(i)
    prof_v, prof_p = {}, {}
    for k in range(-10, 11):
        vs, ps = [], []
        for i in lows_idx:
            j = i + k
            base_v = st.mean([days[x]["vol"] for x in range(i - 30, i - 10)])
            vs.append(days[j]["vol"] / base_v if base_v > 0 else None)
            ps.append(closes[j] / closes[i] - 1)
        prof_v[k] = round(st.mean([x for x in vs if x is not None]), 3)
        prof_p[k] = round(st.mean(ps), 4)
    byi = {r["i"]: r for r in rows}
    res["swing_lows_posthoc"] = {
        "n": len(lows_idx), "dates": [days[i]["date"] for i in lows_idx],
        "volume_ratio_profile": prof_v, "price_profile_vs_low": prof_p,
        "low_day_z_mean": round(st.mean([byi[i]["z"] for i in lows_idx if byi[i].get("z") is not None]), 3),
        "low_day_close_loc_mean": round(st.mean([byi[i]["close_loc"] for i in lows_idx if byi[i].get("close_loc") is not None]), 3),
        "down_days_in_prev5_mean": round(st.mean([sum(1 for j in range(i - 4, i + 1) if closes[j] < closes[j - 1]) for i in lows_idx]), 2),
        "low_day_z_le_-2_share": round(sum(1 for i in lows_idx if (byi[i].get("z") or 0) <= -2) / len(lows_idx), 3),
    }

    # ---------- 輸出 ----------
    keys = ["date", "year", "close", "ret", "sigma20", "z", "gap", "gap_z", "cum3", "dd20", "volratio",
            "close_loc", "low_min", "seg_gap", "seg_0845_0900", "seg_0900_1330", "seg_1330_1345",
            "ret_to_1330", "next_gap_pts", "next_0845_0900_pct", "next_0900_close_pct",
            "fwd1_pts", "fwd3_pts", "fwd5_pts", "fwd10_pts", "fwd1_pct", "fwd5_pct", "mae5_pct"]
    with (out / "daily_2000_2017.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(r[k], 6) if isinstance(r.get(k), float) else r.get(k)) for k in keys})
    (out / "summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    plots(res, rows, days, ev, out)
    print(json.dumps({k: res[k] for k in ("data",)}, ensure_ascii=False))
    print("events z<=-2:", res["event_z_le_-2"]["n"], "episodes:", res["event_z_le_-2"]["episodes_10d"])


def plots(res, rows, days, ev, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    # fig1：z 分組
    zt = res["z_buckets"]
    labels = ["<=-3", "-3~-2", "-2~-1", "-1~0", "0~1", "1~2", ">=2"]
    f1 = [b["fwd1_pts"].get("mean", 0) for b in zt]
    f5 = [b["fwd5_pts"].get("mean", 0) for b in zt]
    n = [b["days"] for b in zt]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = range(len(labels))
    ax.bar([i - 0.2 for i in x], f1, 0.4, label="隔 1 日（點）", color="#4C78A8")
    ax.bar([i + 0.2 for i in x], f5, 0.4, label="隔 5 日（點）", color="#F58518")
    ax.axhline(COST, color="#B22222", ls="--", lw=1, label="來回成本 10 點")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{l}\n{k} 天" for l, k in zip(labels, n)])
    ax.set_xlabel("當日報酬偏離幾個標準差（前 20 日）")
    ax.set_ylabel("收盤買進後平均報酬（點）")
    ax.set_title("2000–2017：跌越多個標準差，之後平均報酬")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "fig1_zbucket.png", dpi=130)
    plt.close(fig)

    # fig2：大跌日與隔天盤中平均走勢（相對前一日收盤，%）
    byi = {r["i"]: r for r in rows}
    ev_i = [r["i"] for r in ev if r["i"] + 1 < len(days)]
    norm_i = [r["i"] for r in rows if r.get("z") is not None and -1 < r["z"] < 1 and r["i"] + 1 < len(days)]

    def path(idx, nextday=False):
        xs, ys = [], []
        for mi in range(0, 301):
            vals = []
            for i in idx:
                d = days[i + 1] if nextday else days[i]
                base = days[i]["close"] if nextday else days[i - 1]["close"]
                p = d["open"] if mi == 0 else price_at(d, mi)
                vals.append((p / base - 1) * 100)
            xs.append(mi)
            ys.append(st.mean(vals))
        return xs, ys
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.5), sharey=False)
    for ax, nd, title in ((axs[0], False, "大跌當天（相對前一日收盤）"), (axs[1], True, "隔天（相對大跌日收盤）")):
        x1, y1 = path(ev_i, nd)
        x2, y2 = path(norm_i, nd)
        ax.plot(x1, y1, color="#B22222", label=f"大跌日 z<=-2（{len(ev_i)} 天）")
        ax.plot(x2, y2, color="#888888", label="平常日 |z|<1")
        ax.axhline(0, color="black", lw=0.6)
        ax.set_xticks([0, 15, 75, 135, 195, 255, 285, 300])
        ax.set_xticklabels(["08:45", "09:00", "10:00", "11:00", "12:00", "13:00", "13:30", "13:45"], fontsize=8)
        ax.set_title(title)
        ax.set_ylabel("平均報酬（%）")
        ax.legend(fontsize=8)
    fig.suptitle("2000–2017：大跌日的跌勢集中在哪裡、隔天怎麼走")
    fig.tight_layout()
    fig.savefig(out / "fig2_intraday_path.png", dpi=130)
    plt.close(fig)

    # fig3：反彈低點前後
    sl = res["swing_lows_posthoc"]
    ks = list(range(-10, 11))
    fig, ax1 = plt.subplots(figsize=(9, 4.5))
    ax1.bar(ks, [sl["volume_ratio_profile"][k] for k in ks], color="#9ecae1", label="成交量 ÷ 低點前 11–30 日平均")
    ax1.axhline(1, color="#4C78A8", lw=0.8, ls=":")
    ax1.set_ylabel("成交量倍數")
    ax2 = ax1.twinx()
    ax2.plot(ks, [sl["price_profile_vs_low"][k] * 100 for k in ks], color="#B22222", marker="o", label="收盤相對低點（%）")
    ax2.set_ylabel("收盤相對低點（%）")
    ax1.set_xlabel("相對反彈低點的交易日（0 ＝ 低點當天）")
    ax1.set_title(f"2000–2017：事後定義的反彈低點（{sl['n']} 個）前後的量與價")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(out / "fig3_swinglow_volume.png", dpi=130)
    plt.close(fig)

    # fig4：逐年
    yr = res["event_z_le_-2"]["yearly"]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar([y["year"] for y in yr], [y["fwd5_pts"] or 0 for y in yr],
           color=["#2E8B57" if (y["fwd5_pts"] or 0) > COST else "#B22222" for y in yr])
    for y in yr:
        ax.text(y["year"], (y["fwd5_pts"] or 0), str(y["n"]), ha="center",
                va="bottom" if (y["fwd5_pts"] or 0) >= 0 else "top", fontsize=8)
    ax.axhline(COST, color="black", ls="--", lw=0.8)
    ax.axhline(0, color="black", lw=0.6)
    ax.set_title("2000–2017：大跌日（z<=-2）收盤買、抱 5 日的平均點數，逐年（數字＝天數）")
    ax.set_ylabel("點")
    fig.tight_layout()
    fig.savefig(out / "fig4_yearly.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
