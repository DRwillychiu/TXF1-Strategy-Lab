"""配置層回測：八種口數配置的逐年樣本外比較（規格：docs/specs/PORTFOLIO_OPT_SPEC_v0.1_20261126.md ＋ v0.2 補充；A–E 第一輪、F–H 第二輪）。
Usage: python -X utf8 scripts/research/alloc_20261126/alloc.py
輸入：體檢產出的七支逐筆交易（scripts/research/tearsheet_20261126/out/）＋合併 1 分 K。
輸出：out/alloc.json ＋螢幕摘要。金額：微台、元；成本 MC 口徑。訊號不動，只改口數。
"""
import csv
import datetime as dt
import heapq
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tearsheet_20261126"))
import ts_engine as E  # noqa: E402

sys.path.insert(0, str(E.ROOT / "scripts/research/s16_v1260_port"))
from extract_mc_trades import load, trades as mc_trades_of  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.types.mctime import mc_date_to_date  # noqa: E402

OUT = HERE / "out"
NAMES = ["L1", "L3", "L5", "L2", "L4", "L6", "S3_S"]
CAP = 3_000_000
D_MAX = 0.20 * CAP
GAMMA = 2.0
N_MAX = 20
OOS_YEARS = [2022, 2023, 2024, 2025, 2026]
B_GRID = [round(0.0005 * j, 4) for j in range(1, 61)]          # 0.05% … 3.00%
S3S_XLS = E.ROOT / "docs/ops/S3S_rerun_20261120/MC_S3S_scan1_55_20261121.xls"


def mi(s: str) -> int:
    return int(np.datetime64(s.replace(" ", "T"), "m").astype(np.int64))


# ---------- 資料 ----------
m_all = fast.load_minutes(E.DATA)
days = m_all.daily().to_list()
d_ts = np.array([mi(dt.datetime.combine(mc_date_to_date(b.mc_date), dt.time(b.mc_time // 100, b.mc_time % 100)).strftime("%Y-%m-%d %H:%M"))
                 for b in days])
hi_, lo_, cl_ = (np.array([getattr(b, k) for b in days]) for k in ("high", "low", "close"))
tr_ = np.maximum(hi_[1:] - lo_[1:], np.maximum(abs(hi_[1:] - cl_[:-1]), abs(lo_[1:] - cl_[:-1])))
ATR = np.full(len(days), np.nan)
for i in range(20, len(days)):
    ATR[i] = tr_[i - 20:i].mean()
V = ATR / cl_ * 100
REG = np.full(len(days), -1)                    # 0 低 1 中 2 高；只用過去 750 日
for i in range(770, len(days)):
    w = V[i - 750:i]
    r = float((w <= V[i]).mean())
    REG[i] = 0 if r <= 1 / 3 else 1 if r <= 2 / 3 else 2
REG_NAME = ["低", "中", "高"]

i0 = int(np.searchsorted(m_all.ts, mi("2017-01-01 00:00")))
TS, H, L, C = m_all.ts[i0:], m_all.h[i0:], m_all.l[i0:], m_all.c[i0:]
N = len(TS)


def span(name, e_dt, e_px, x_dt, x_px):
    P = E.PERIOD[name]
    e, x = mi(e_dt), mi(x_dt)
    lo, hi = np.searchsorted(TS, e - P, "right"), np.searchsorted(TS, e, "right")
    hit = np.nonzero((L[lo:hi] <= e_px) & (H[lo:hi] >= e_px))[0]
    s = lo + (int(hit[0]) if len(hit) else 0)
    lo2, hi2 = max(s, np.searchsorted(TS, x - P, "right")), np.searchsorted(TS, x, "right")
    hit = np.nonzero((L[lo2:hi2] <= x_px) & (H[lo2:hi2] >= x_px))[0]
    en = lo2 + int(hit[0]) if len(hit) else max(hi2 - 1, s)
    return int(s), int(min(max(en, s), N - 1))


def read(name):
    if name == "S3_S":
        return [(t["entry_dt"], float(t["entry_px"]), t["exit_dt"], float(t["exit_px"]), int(t["qty"]), float(t["net_ntd"]))
                for t in mc_trades_of(load(str(S3S_XLS)))]
    f = E.OUT / ("trades_L1_from2017.csv" if name == "L1" else f"trades_{name}_base.csv")
    return [(r["entry_dt"], float(r["entry_px"]), r["exit_dt"], float(r["exit_px"]), int(float(r["qty"])), float(r["net_ntd"]))
            for r in csv.DictReader(f.open(encoding="utf-8"))]


ROWS = []
for name in NAMES:
    for e_dt, e_px, x_dt, x_px, q, net in read(name):
        j = int(np.searchsorted(d_ts, mi(e_dt), "right") - 1)
        s, e = span(name, e_dt, e_px, x_dt, x_px)
        ROWS.append({"st": name, "entry": e_dt, "exit": x_dt, "ey": int(e_dt[:4]), "xy_ts": mi(x_dt), "s": s, "e": e, "dir": E.DIR[name],
                     "px": e_px, "q": q, "net": net, "p": net / (q * 200.0), "A": float(ATR[j]), "reg": int(REG[j])})
ROWS.sort(key=lambda r: (r["s"], r["e"]))
for r in ROWS:
    r["u"] = r["p"] / r["A"]


# ---------- 參數估計（只用 cutoff 之前出場的交易） ----------
def fit(cut_ts):
    ins = [r for r in ROWS if r["xy_ts"] < cut_ts]
    kappa, w, z = {}, {}, {}
    for n in NAMES:
        mine = [r for r in ins if r["st"] == n]
        z[n] = 0 if (len(mine) >= 30 and float(np.mean([r["u"] for r in mine])) <= 0) else 1
        loss = [-r["u"] for r in mine if r["p"] < 0]
        kappa[n] = float(np.percentile(loss, 90)) if len(loss) >= 10 else 1.0
        for g in range(3):
            us = [r["u"] for r in mine if r["reg"] == g]
            w[(n, g)] = 0 if (len(us) >= 20 and float(np.mean(us)) <= 0) else 1
    return ins, kappa, w, z


# ---------- 模擬 ----------
def lots_of(r, cfg, prm):
    """prm: {'kappa','w','b','n_fixed'}"""
    if cfg == "A":
        return 2
    if cfg == "B":
        return prm["n_fixed"]
    if cfg in ("F", "G", "H"):                      # v0.2：固定口數 × 開關，不除以 ATR
        zz = prm["z"][r["st"]] if cfg in ("F", "H") else 1
        ww = (prm["w"][(r["st"], r["reg"])] if r["reg"] >= 0 else 1) if cfg in ("G", "H") else 1
        return prm["n_fixed"] * zz * ww
    w = 1 if cfg == "C" else prm["w"][(r["st"], r["reg"])] if r["reg"] >= 0 else 1
    return min(N_MAX, int(math.floor(w * prm["b"] * CAP / (prm["kappa"][r["st"]] * r["A"] * 10.0))))


def simulate(rows, cfg, prm_of, brake=False, a=None, b=None, want_lots=False):
    """rows 依進場排序；prm_of(row)->參數。回傳每分鐘權益（a:b 區段）與統計。"""
    realized = np.zeros(N)
    openp = np.zeros(N)
    heap = []
    eq_r = peak = 0.0
    used = []
    for r in rows:
        while heap and heap[0][0] <= r["s"]:
            _, amt = heapq.heappop(heap)
            eq_r += amt
            peak = max(peak, eq_r)
        n = lots_of(r, cfg, prm_of(r))
        if brake:
            ddn = peak - eq_r
            n = int(math.floor(n * (1.0 if ddn < 0.5 * D_MAX else 0.5 if ddn < 0.75 * D_MAX else 0.25)))
        used.append(n)
        if n <= 0:
            continue
        amt = n * r["net"] / 40.0
        heapq.heappush(heap, (r["e"], amt))
        realized[r["e"]] += amt
        if r["e"] > r["s"]:
            openp[r["s"]:r["e"]] += r["dir"] * (C[r["s"]:r["e"]] - r["px"]) * 10.0 * (n * r["q"] / 2.0)
    eq = np.cumsum(realized) + openp
    a = 0 if a is None else a
    b = N if b is None else b
    seg = eq[a:b] - (eq[a - 1] if a > 0 else 0.0)
    pk = np.maximum.accumulate(np.maximum(seg, 0.0))
    k = int(np.argmax(pk - seg))
    res = {"net": float(seg[-1]), "dd": float((pk - seg)[k]), "trough": str(TS[a + k].astype("datetime64[m]")).replace("T", " ")}
    if want_lots:
        res["lots"] = used
        res["seg"] = seg
    return res


def idx(s):
    return int(np.searchsorted(TS, mi(s)))


def choose(cfg, ins, kappa, w, a, b, z=None):
    """在樣本內找最大的 b（或固定口數 n），使樣本內回撤 ≤ D_MAX/γ。"""
    target = D_MAX / GAMMA
    best = None
    grid = range(1, N_MAX + 1) if cfg in "BFGH" else B_GRID
    for g in grid:
        prm = {"kappa": kappa, "w": w, "z": z, "b": g, "n_fixed": g}
        r = simulate(ins, cfg if cfg != "E" else "D", lambda _r: prm, brake=(cfg == "E"), a=a, b=b)
        if r["dd"] <= target:
            best = (g, r)
    return best


def run_oos(cfg):
    prm_y, info = {}, {}
    for y in OOS_YEARS:
        cut = mi(f"{y}-01-01 00:00")
        ins, kappa, w, z = fit(cut)
        if cfg == "A":
            prm_y[y] = {"kappa": kappa, "w": w, "z": z, "b": 0, "n_fixed": 2}
            info[y] = {"choice": 2}
            continue
        best = choose(cfg, ins, kappa, w, 0, idx(f"{y}-01-01 00:00"), z)
        g = best[0] if best else (1 if cfg in "BFGH" else B_GRID[0])
        prm_y[y] = {"kappa": kappa, "w": w, "z": z, "b": g, "n_fixed": g}
        info[y] = {"choice": g, "in_sample_dd": round(best[1]["dd"]) if best else None,
                   "kappa": {k: round(v, 3) for k, v in kappa.items()},
                   "off": ([f"{n}:{REG_NAME[g_]}" for (n, g_), v in w.items() if v == 0] if cfg in ("D", "E", "G", "H") else [])
                   + ([f"{n}:整支" for n, v in z.items() if v == 0] if cfg in ("F", "H") else [])}
    rows = [r for r in ROWS if r["ey"] in OOS_YEARS]
    base = "D" if cfg == "E" else cfg
    a, b = idx("2022-01-01 00:00"), N
    res = simulate(rows, base, lambda r: prm_y[r["ey"]], brake=(cfg == "E"), a=a, b=b, want_lots=True)
    seg = res.pop("seg")
    lots = res.pop("lots")
    years = (TS[-1] - TS[a]) / (60 * 24 * 365.25)
    yearly = {}
    for y in OOS_YEARS:
        ya, yb = idx(f"{y}-01-01 00:00") - a, min(idx(f"{y + 1}-01-01 00:00") - a, len(seg))
        yearly[y] = round(float(seg[yb - 1] - (seg[ya - 1] if ya > 0 else 0.0)))
    by_st = {}
    for r, n in zip(rows, lots):
        d = by_st.setdefault(r["st"], {"rows": 0, "skipped": 0, "lots_sum": 0, "max": 0})
        d["rows"] += 1
        d["skipped"] += int(n == 0)
        d["lots_sum"] += n
        d["max"] = max(d["max"], n)
    # 同時持有的最大口數
    ev = []
    for r, n in zip(rows, lots):
        if n > 0:
            ev += [(r["s"], n * r["q"] / 2.0), (r["e"], -n * r["q"] / 2.0)]
    ev.sort(key=lambda x: (x[0], x[1]))
    cur = mx = 0.0
    for _, dlt in ev:
        cur += dlt
        mx = max(mx, cur)
    res.update({"cfg": cfg, "years": round(float(years), 3), "annual": round(res["net"] / float(years)), "J": round(res["net"] / float(years) / res["dd"], 3) if res["dd"] else None,
                "net": round(res["net"]), "dd": round(res["dd"]), "yearly": yearly, "pos_years": sum(1 for v in yearly.values() if v > 0),
                "worst_year": min(yearly.values()), "max_concurrent_lots": mx,
                "by_strategy": {k: {**v, "avg_lots": round(v["lots_sum"] / max(v["rows"] - v["skipped"], 1), 2)} for k, v in by_st.items()},
                "per_year_params": info})
    return res


out = {"spec": "docs/specs/PORTFOLIO_OPT_SPEC_v0.1_20261126.md", "capital": CAP, "d_max": D_MAX, "gamma": GAMMA, "configs": {}}
for cfg in "ABCDEFGH":
    out["configs"][cfg] = run_oos(cfg)
    r = out["configs"][cfg]
    print(f"[{cfg}] 樣本外 2022-01～2026-11：淨利 {r['net']:,}  年化 {r['annual']:,}  最大回撤 {r['dd']:,}（{r['trough']}）  J {r['J']}  正年數 {r['pos_years']}/5  最差年 {r['worst_year']:,}  同時最大口數 {r['max_concurrent_lots']}")
    print("    逐年:", r["yearly"])
    print("    每年選到的 b 或口數:", {y: v["choice"] for y, v in r["per_year_params"].items()})
    if cfg in ("D", "E", "F", "G", "H"):
        print("    每年關掉的格子:", {y: v["off"] for y, v in r["per_year_params"].items()})
    print("    各支:", {k: (v["rows"], v["skipped"], v["avg_lots"], v["max"]) for k, v in r["by_strategy"].items()}, "(列數, 沒下的, 平均口數, 最大口數)")

# ---------- 門檻判定 ----------
B = out["configs"]["B"]
verdict = {}
for cfg in "CDEFGH":
    r = out["configs"][cfg]
    c1 = r["J"] >= 1.2 * B["J"]
    c2 = r["dd"] <= D_MAX
    c3 = r["pos_years"] >= 4
    c4 = r["worst_year"] >= B["worst_year"]
    verdict[cfg] = {"J_vs_B": round(r["J"] / B["J"], 3), "c1_J>=1.2B": c1, "c2_dd<=600k": c2, "c3_pos>=4": c3, "c4_worst>=B": c4, "pass": bool(c1 and c2 and c3 and c4)}
    print(f"門檻 {cfg}: {verdict[cfg]}")
out["verdict"] = verdict

# ---------- u（倍數）口徑的逐年與波動分段 ----------
norm = {}
for n in NAMES:
    mine = [r for r in ROWS if r["st"] == n]
    yr = {}
    for r in mine:
        yr.setdefault(r["exit"][:4], []).append(r["u"] * r["q"] / 2.0)
    tot = sum(sum(v) for v in yr.values())
    top = max(yr.items(), key=lambda kv: sum(kv[1]))
    rg = {}
    for r in mine:
        rg.setdefault(REG_NAME[r["reg"]] if r["reg"] >= 0 else "?", []).append(r["u"] * r["q"] / 2.0)
    norm[n] = {"yearly_u": {y: round(sum(v), 1) for y, v in sorted(yr.items())}, "total_u": round(tot, 1),
               "top_year": top[0], "top_share": round(sum(top[1]) / tot, 3) if tot > 0 else None,
               "regime_u": {k: {"sum": round(sum(v), 1), "n": len(v), "mean": round(float(np.mean(v)), 3)} for k, v in sorted(rg.items())}}
    print(f"u 口徑 {n}: 全期 {norm[n]['total_u']}  最大年 {top[0]} 佔 {norm[n]['top_share']}  逐年 {norm[n]['yearly_u']}")
    print("      波動（只用過去資料分類）:", norm[n]["regime_u"])
out["normalized"] = norm

# ---------- 今天的口數（用全部資料估參數） ----------
now_cut = int(TS[-1]) + 1
ins, kappa, w, z = fit(now_cut)
today = {"date": str(d_ts[-1].astype("datetime64[m]")), "atr_pts": round(float(ATR[-1]), 1), "atr_pct": round(float(V[-1]), 3), "regime": REG_NAME[int(REG[-1])], "configs": {}}
for cfg in "BCDEFGH":
    best = choose(cfg, ins, kappa, w, 0, N, z)
    g = best[0] if best else None
    prm = {"kappa": kappa, "w": w, "z": z, "b": g, "n_fixed": g}
    row = {}
    for n in NAMES:
        fake = {"st": n, "A": float(ATR[-1]), "reg": int(REG[-1])}
        row[n] = lots_of(fake, "D" if cfg == "E" else cfg, prm) if g else 0
    today["configs"][cfg] = {"choice": g, "full_sample_dd": round(best[1]["dd"]) if best else None, "lots": row}
today["kappa"] = {k: round(v, 3) for k, v in kappa.items()}
today["off"] = [f"{n}:{REG_NAME[g_]}" for (n, g_), v in w.items() if v == 0] + [f"{n}:整支" for n, v in z.items() if v == 0]
out["today"] = today
print("今天:", json.dumps(today, ensure_ascii=False))
(OUT / "alloc.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
