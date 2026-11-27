"""S7 多頭回檔搶反彈：原版 0 筆原因、放寬後 ATR 參數網格、walk-forward。推論（Python 研究模擬，非 MC 報表）。

模擬口徑：15 分 K（戳記＝結束時間）算訊號，下一根開盤市價進場；持倉在 1 分 K 上找停損／停利
（同一分鐘兩邊都碰到算停損），日盤 13:45 收盤強制出場。成本：每口來回 2 點＋手續費＋期交稅（大台）。
金額＝大台 1 口（NTD）。參數在 s7_params.toml。

Usage:
  python -I -X utf8 scripts/research/s7_rebound_20261123/s7_research.py "<TXF1 1 分鐘.txt>" <輸出資料夾>
"""
import csv
import itertools
import json
import sys
import tomllib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.quotes.fast import load_minutes  # noqa: E402
from txfcore.costs.fees import round_trip_cost  # noqa: E402
from txfcore.instruments.spec import TXF  # noqa: E402
from txfcore.modules.entries import pullback_rebound_long as EN  # noqa: E402
from txfcore.modules.exits import atr_bracket_long as EX  # noqa: E402

HERE = Path(__file__).resolve().parent
CFG = tomllib.load(open(HERE / "s7_params.toml", "rb"))
PV = TXF.big_point_value


def sma(x, n):
    out = np.full(len(x), np.nan)
    cs = np.cumsum(np.r_[0, x])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def rsi_mc(c, n):
    """首值用簡單平均，之後 Wilder 平滑。"""
    d = np.diff(c, prepend=c[0])
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    out = np.full(len(c), np.nan)
    au, ad = up[1:n + 1].mean(), dn[1:n + 1].mean()
    for i in range(n, len(c)):
        if i > n:
            au += (up[i] - au) / n
            ad += (dn[i] - ad) / n
        out[i] = 100 if ad == 0 else 100 - 100 / (1 + au / ad)
    return out


def build(m, base):
    b = m.bars(15)
    c, h, l = b.c, b.h, b.l
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h, pc) - np.minimum(l, pc)
    atr, ma, rsi = sma(tr, base["atr_len"]), sma(c, base["ma_len"]), rsi_mc(c, base["rsi_len"])
    p1, p2, p3 = np.r_[np.nan, c[:-1]], np.r_[[np.nan] * 2, c[:-2]], np.r_[[np.nan] * 3, c[:-3]]
    dn = (c < p1).astype(int) + (p1 < p2).astype(int) + (p2 < p3).astype(int)
    with np.errstate(invalid="ignore", divide="ignore"):
        dev = (ma - c) / atr
    d = m.daily("mc")
    dma = sma(d.c, base["ma_len"])
    k = np.searchsorted(d.ts, b.ts, "right") - 1          # 最近一根已收的日 K
    trend = np.zeros(len(c), bool)
    ok = k >= 1
    prev_ma = dma[np.maximum(k - 1, 0)]
    trend[ok] = (d.c[k[ok]] > prev_ma[ok]) & ~np.isnan(prev_ma[ok])
    t, mod = b.mc_time, b.ts % 1440
    win = (mod > 525) & (mod <= 825) & (t >= base["win_start"]) & (t <= base["win_end"])
    valid = ~np.isnan(atr) & ~np.isnan(rsi) & ~np.isnan(ma) & (atr > 0)
    year = (b.ts // 1440).astype("datetime64[D]").astype("datetime64[Y]").astype(int) + 1970
    return dict(b=b, atr=atr, rsi=np.nan_to_num(rsi, nan=100), dn=dn, dev=np.nan_to_num(dev, nan=-9),
                trend=trend & valid, win=win & valid, year=year)


def simulate(F, m, p, start_year):
    """交易清單 [(年, 進場分鐘, 出場分鐘, 進場價, 出場價, 出場名, 淨損益NTD)]，一次一筆。"""
    sig = EN.signal(F["rsi"], F["dn"], F["dev"], F["trend"], F["win"], p) & (F["year"] >= start_year)
    b, out, busy = F["b"], [], -1
    for i in np.flatnonzero(sig):
        if b.ts[i] < busy:
            continue
        t0 = b.ts[i]
        a = np.searchsorted(m.ts, t0, "right")
        z = np.searchsorted(m.ts, (t0 // 1440) * 1440 + 825, "right")
        if a >= z:
            continue
        entry = m.o[a]
        sl, tp = EX.levels(entry, F["atr"][i], p)
        j, px, lab = EX.walk_exit(m.o[a:z], m.h[a:z], m.l[a:z], m.c[a:z], sl, tp)
        net = (px - entry) * PV - CFG["cost"]["slip_pts_round_trip"] * PV - round_trip_cost(TXF, entry, px)
        out.append((int(F["year"][i]), int(m.ts[a]), int(m.ts[a + j]), entry, px, lab, net))
        busy = m.ts[a + j]
    return out


def stats(tr):
    n = np.array([t[6] for t in tr])
    if len(n) == 0:
        return dict(n=0, net=0.0, pf=None, mdd=0.0, win=None)
    eq = np.cumsum(n)
    mdd = float(np.max(np.maximum.accumulate(np.r_[0, eq])[1:] - eq))
    g, lo = n[n > 0].sum(), -n[n < 0].sum()
    return dict(n=len(n), net=round(float(n.sum())), pf=round(float(g / lo), 3) if lo else None,
                mdd=round(mdd), win=round(float((n > 0).mean()), 3))


def main(src, outdir):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    m = load_minutes(src)
    base, sy = CFG["original"], CFG["cost"]["start_year"]
    F = build(m, base)
    R = {}
    day = (F["year"] >= sy) & F["win"]
    c = EN.conditions(F["rsi"], F["dn"], F["dev"], F["trend"], F["win"], base)
    R["orig_bars_in_window"] = int(day.sum())
    R["orig_each"] = {k: int((v & day).sum()) for k, v in c.items() if k != "window"}
    keys5 = [k for k in c if k != "window"]
    R["orig_all"] = int(np.logical_and.reduce([c[k] & day for k in keys5]).sum())
    R["orig_drop_one"] = {k: int(np.logical_and.reduce([c[x] & day for x in keys5 if x != k]).sum()) for k in keys5}
    R["orig_trades"] = stats(simulate(F, m, base, sy))
    sel = c["rsi"] & c["trend"] & day
    R["dev_quantiles_rsi15_bull"] = [round(float(x), 2) for x in np.quantile(F["dev"][sel], [.5, .9, .99, 1])] if sel.any() else []
    R["dev_max_bull_down3"] = round(float(F["dev"][c["trend"] & c["down"] & day].max()), 2)
    R["rsi_min_bull"] = round(float(F["rsi"][c["trend"] & day].min()), 2)
    rel = {**base, **CFG["relaxed"]}
    cr = EN.conditions(F["rsi"], F["dn"], F["dev"], F["trend"], F["win"], {**rel, "dev_atr": 0})
    R["relaxed_each"] = {k: int((v & day).sum()) for k, v in cr.items() if k != "window"}

    G = CFG["grid"]
    trades = {}
    for d, s, t in itertools.product(G["dev_atr"], G["stop_atr"], G["tgt_atr"]):
        trades[(d, s, t)] = simulate(F, m, {**rel, "dev_atr": d, "stop_atr": s, "tgt_atr": t}, sy)
    keys = list(trades)

    def net_by(key, yrs):
        return sum(x[6] for x in trades[key] if x[0] in yrs)

    def plateau_pick(yrs):
        """每點分數 ＝ 它與上下左右前後相鄰格（3×3×3）的淨利平均；取分數最高者。"""
        nets = {k: net_by(k, yrs) for k in keys}
        sc = {}
        for key in keys:
            ix = [G[a].index(v) for a, v in zip(("dev_atr", "stop_atr", "tgt_atr"), key)]
            nb = [(G["dev_atr"][a], G["stop_atr"][b2], G["tgt_atr"][cc])
                  for a in range(max(0, ix[0] - 1), min(len(G["dev_atr"]), ix[0] + 2))
                  for b2 in range(max(0, ix[1] - 1), min(len(G["stop_atr"]), ix[1] + 2))
                  for cc in range(max(0, ix[2] - 1), min(len(G["tgt_atr"]), ix[2] + 2))]
            sc[key] = float(np.mean([nets[k2] for k2 in nb]))
        return max(sc, key=sc.get), sc, nets

    oos0 = CFG["cost"]["oos_first_year"]
    is_y, oos_y = set(range(sy, oos0)), set(range(oos0, 2027))
    pick, sc_is, nets_is = plateau_pick(is_y)
    R["grid_rows"] = []
    for key in keys:
        si = stats([x for x in trades[key] if x[0] in is_y])
        so = stats([x for x in trades[key] if x[0] in oos_y])
        R["grid_rows"].append(dict(dev=key[0], stop=key[1], tgt=key[2], is_net=si["net"], is_n=si["n"], is_pf=si["pf"],
                                   oos_net=so["net"], oos_n=so["n"], oos_pf=so["pf"], plateau_is=round(sc_is[key])))
    R["grid_is_positive_share"] = round(sum(1 for v in nets_is.values() if v > 0) / len(keys), 3)
    R["grid_oos_positive_share"] = round(sum(1 for k in keys if net_by(k, oos_y) > 0) / len(keys), 3)
    R["grid_full_positive_share"] = round(sum(1 for k in keys if net_by(k, is_y | oos_y) > 0) / len(keys), 3)
    R["pick_is"] = pick
    iso = max(keys, key=lambda k: nets_is[k])
    R["isolated_best_is"] = iso
    R["isolated_best_oos"] = stats([x for x in trades[iso] if x[0] in oos_y])
    R["fixed_split"] = {"IS": stats([x for x in trades[pick] if x[0] in is_y]),
                        "OOS": stats([x for x in trades[pick] if x[0] in oos_y])}
    R["fixed_split_oos_by_year"] = {y: stats([x for x in trades[pick] if x[0] == y])["net"] for y in sorted(oos_y)}
    wf, wf_tr = [], []
    for y in range(oos0, 2027):
        k, _, _ = plateau_pick(set(range(sy, y)))
        ty = [x for x in trades[k] if x[0] == y]
        wf_tr += ty
        wf.append(dict(year=y, pick=k, **stats(ty)))
    R["wf"] = wf
    R["wf_total"] = stats(wf_tr)
    R["wf_years_positive"] = f"{sum(1 for w in wf if w['net'] > 0)}/{len(wf)}"
    R["wf_exit_labels"] = {lab: sum(1 for x in wf_tr if x[5] == lab) for lab in ("LX_BP_SL", "LX_BP_TP", "LX_BP_EOD")}
    with open(outdir / "s7_wf_trades.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["year", "entry", "exit", "entry_px", "exit_px", "label", "net_ntd_1lot"])
        for x in wf_tr:
            w.writerow([x[0], str(np.datetime64(x[1], "m")), str(np.datetime64(x[2], "m")), x[3], x[4], x[5], round(x[6])])
    with open(outdir / "s7_grid.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(R["grid_rows"][0]))
        w.writeheader()
        w.writerows(R["grid_rows"])
    plot(R, G, outdir)
    json.dump(R, open(outdir / "s7_result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in R.items() if k != "grid_rows"}, ensure_ascii=False, indent=1, default=str))


def plot(R, G, outdir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Microsoft JhengHei", "sans-serif"]
    rows = {(r["dev"], r["stop"], r["tgt"]): r for r in R["grid_rows"]}
    for col, title in (("is_net", "樣本內 2008–2014"), ("oos_net", "樣本外 2015–2026")):
        fig, axes = plt.subplots(1, len(G["tgt_atr"]), figsize=(3.6 * len(G["tgt_atr"]), 3.8), sharey=True)
        vmax = max(abs(r[col]) for r in R["grid_rows"]) / 1e4 or 1
        for ax, t in zip(axes, G["tgt_atr"]):
            Z = np.array([[rows[(d, s, t)][col] / 1e4 for d in G["dev_atr"]] for s in G["stop_atr"]])
            im = ax.imshow(Z, cmap="RdBu", vmin=-vmax, vmax=vmax, origin="lower", aspect="auto")
            ax.set_xticks(range(len(G["dev_atr"])), G["dev_atr"])
            ax.set_yticks(range(len(G["stop_atr"])), G["stop_atr"])
            ax.set_title(f"停利 {t} 倍 ATR")
            ax.set_xlabel("偏離門檻（倍 ATR）")
            for (yy, xx), v in np.ndenumerate(Z):
                ax.text(xx, yy, f"{v:.0f}", ha="center", va="center", fontsize=7)
        axes[0].set_ylabel("停損（倍 ATR）")
        fig.colorbar(im, ax=axes, label="淨利（萬元，大台 1 口，已扣成本）")
        fig.suptitle(f"S7 放寬版參數高原（{title}）")
        fig.savefig(outdir / f"s7_plateau_{col[:-4]}.png", dpi=110, bbox_inches="tight")
        plt.close(fig)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
