"""七支策略體檢第 1–4 項：逐年、波動分段、出場效率、合併回撤（定義：docs/ops/tearsheet_20261126/TEARSHEET_criteria_20261126.md）。
Usage: python -X utf8 scripts/research/tearsheet_20261126/tearsheet.py
輸入：out/trades_<策略>_base.csv（L1 用 trades_L1_from2017.csv）、S3_S 的 MC 報表、合併 1 分 K。
輸出：out/tearsheet.json（給報告用）＋螢幕摘要。金額：MC 口徑（大台 2 口）；「微台」＝÷20。
"""
import csv
import datetime as dt
import json
import sys

import numpy as np

import ts_engine as E

sys.path.insert(0, str(E.ROOT / "scripts/research/s16_v1260_port"))
from extract_mc_trades import load, trades as mc_trades_of  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.types.mctime import mc_date_to_date  # noqa: E402

NAMES = ["L1", "L3", "L5", "L2", "L4", "L6", "S3_S"]
LONG, SHORT = ["L1", "L3", "L5"], ["L2", "L4", "L6", "S3_S"]
MC_START = {}      # MC 報表起算（第一筆進場），之前是 Python 推論
BPV = 200
S3S_XLS = E.ROOT / "docs/ops/S3S_rerun_20261120/MC_S3S_scan1_55_20261121.xls"   # v0.1.0：102 筆、4,137,600
m = fast.load_minutes(E.DATA)
TS, H, L, C = m.ts, m.h, m.l, m.c


def mi(s: str) -> int:
    return int(np.datetime64(s.replace(" ", "T"), "m").astype(np.int64))


def read(name):
    if name == "S3_S":
        rows = [(t["entry_dt"], t["entry_label"], float(t["entry_px"]), t["exit_dt"], t["exit_label"], float(t["exit_px"]),
                 int(t["qty"]), float(t["net_ntd"])) for t in mc_trades_of(load(str(S3S_XLS)))]
        MC_START[name] = rows[0][0]
        return rows
    f = E.OUT / ("trades_L1_from2017.csv" if name == "L1" else f"trades_{name}_base.csv")
    rows = [(r["entry_dt"], r["entry_label"], float(r["entry_px"]), r["exit_dt"], r["exit_label"], float(r["exit_px"]),
             int(float(r["qty"])), float(r["net_ntd"])) for r in csv.DictReader(f.open(encoding="utf-8"))]
    MC_START[name] = E.mc_fixture(name)[0]["entry_dt"]
    return rows


def span(name, t):
    """持倉起訖的 1 分 K 索引（含頭含尾）：進／出場那根 K 棒內第一個碰到成交價的 1 分 K。"""
    P = E.PERIOD[name]
    e, x = mi(t[0]), mi(t[3])
    lo, hi = np.searchsorted(TS, e - P, "right"), np.searchsorted(TS, e, "right")
    hit = np.nonzero((L[lo:hi] <= t[2]) & (H[lo:hi] >= t[2]))[0]
    s = lo + (int(hit[0]) if len(hit) else 0)
    lo2, hi2 = max(s, np.searchsorted(TS, x - P, "right")), np.searchsorted(TS, x, "right")
    hit = np.nonzero((L[lo2:hi2] <= t[5]) & (H[lo2:hi2] >= t[5]))[0]
    en = lo2 + int(hit[0]) if len(hit) else max(hi2 - 1, s)
    return int(s), int(max(en, s))


# ---- 日 ATR%（進場前一個已收盤日） ----
days = m.between(1170101, E.END).daily().to_list()
d_ts = np.array([mi(dt.datetime.combine(mc_date_to_date(b.mc_date), dt.time(b.mc_time // 100, b.mc_time % 100)).strftime("%Y-%m-%d %H:%M"))
                 for b in days])
hi_, lo_, cl_ = (np.array([getattr(b, k) for b in days]) for k in ("high", "low", "close"))
tr_ = np.maximum(hi_[1:] - lo_[1:], np.maximum(abs(hi_[1:] - cl_[:-1]), abs(lo_[1:] - cl_[:-1])))
atrp = np.full(len(days), np.nan)
for i in range(20, len(days)):
    atrp[i] = tr_[i - 20:i].mean() / cl_[i] * 100
ok = ~np.isnan(atrp) & (d_ts >= mi("2018-01-01 00:00"))
q1, q2 = np.quantile(atrp[ok], [1 / 3, 2 / 3])


def regime(entry):
    i = np.searchsorted(d_ts, mi(entry), "right") - 1
    v = atrp[i] if i >= 0 else np.nan
    return "?" if np.isnan(v) else "低" if v <= q1 else "中" if v <= q2 else "高"


def pf(xs):
    gp = sum(x for x in xs if x > 0)
    gl = -sum(x for x in xs if x < 0)
    return round(gp / gl, 2) if gl else None


out = {"regime_cut_atr_pct": [round(float(q1), 3), round(float(q2), 3)], "strategies": {}}
N = len(TS)
eq = {}
for name in NAMES:
    tr = read(name)
    d = E.DIR[name]
    S = {"mc_start": MC_START[name], "first": tr[0][0], "last": tr[-1][0]}
    S["all"] = E.stats(tr)
    S["mc_period"] = E.stats([t for t in tr if t[0] >= MC_START[name] and t[3] <= E.MC_END])
    # 1 逐年（依出場年）
    yr = {}
    for t in tr:
        yr.setdefault(t[3][:4], []).append(t[7])
    net = sum(t[7] for t in tr)
    S["yearly"] = {y: {"net": round(sum(v)), "n": len(v), "pf": pf(v), "verified": f"{y}-12-31" >= MC_START[name][:10]}
                   for y, v in sorted(yr.items())}
    top = max(S["yearly"].items(), key=lambda kv: kv[1]["net"])
    S["top_year"] = {"year": top[0], "net": top[1]["net"], "share": round(top[1]["net"] / net, 3) if net > 0 else None}
    S["loss_years"] = [sum(1 for v in S["yearly"].values() if v["net"] < 0), len(S["yearly"])]
    # 2 波動分段
    rg = {}
    for t in tr:
        rg.setdefault(regime(t[0]), []).append(t[7])
    S["regime"] = {k: {"net": round(sum(v)), "n": len(v), "pf": pf(v)} for k, v in sorted(rg.items())}
    # 3 出場效率 ＋ 4 每分鐘權益
    realized = np.zeros(N)
    openp = np.zeros(N)
    sum_real = sum_mfe = 0.0
    give = []
    loser_had = losers = 0
    worst_pts = 0.0
    for t in tr:
        s, e = span(name, t)
        q = t[6]
        mfe = (H[s:e + 1].max() - t[2]) if d > 0 else (t[2] - L[s:e + 1].min())
        r = d * (t[5] - t[2])
        worst_pts = min(worst_pts, r)
        if mfe > 0:
            sum_real += r * q
            sum_mfe += mfe * q
        if r > 0 and mfe > 0:
            give.append((mfe - r) / mfe)
        if r < 0:
            losers += 1
            loser_had += int(mfe >= -r)
        if e > s:
            openp[s:e] += d * (C[s:e] - t[2]) * BPV * q
        realized[min(e, N - 1)] += t[7]
    S["exit"] = {"efficiency": round(sum_real / sum_mfe, 3) if sum_mfe else None, "sum_real_pts": round(sum_real),
                 "sum_mfe_pts": round(sum_mfe),
                 "winner_giveback_median": round(float(np.median(give)), 3) if give else None,
                 "losers": losers, "losers_once_up_by_loss": int(loser_had), "worst_trade_pts": round(worst_pts)}
    eq[name] = np.cumsum(realized) + openp
    out["strategies"][name] = S


def stamp(i):
    return str(TS[i].astype("datetime64[m]")).replace("T", " ")


def dd(curve, a, b):
    seg = curve[a:b] - curve[a]
    peak = np.maximum.accumulate(seg)
    k = int(np.argmax(peak - seg))
    p = int(np.argmax(seg[:k + 1])) if k else 0
    return {"dd": round(float((peak - seg)[k])), "peak_at": stamp(a + p), "trough_at": stamp(a + k)}


# 4a 各支回撤（MC 報表期間，對照 MC「最大策略虧損」）
MC_DD = {"L1": 827600, "L3": 631200, "L5": 1308400, "L2": 435600, "L4": 455400, "L6": 465600, "S3_S": 712400}
for name in NAMES:
    a = int(np.searchsorted(TS, mi(MC_START[name]) - 60))
    b = int(np.searchsorted(TS, mi(E.MC_END), "right"))
    x = dd(eq[name], a, b)
    x["mc_report"] = MC_DD[name]
    out["strategies"][name]["dd_mc_period"] = x

# 4b 合併（共同期間＝七支都已有第一筆交易之後；MC 佐證起點另列）
common = max(out["strategies"][n]["first"] for n in NAMES)
a = int(np.searchsorted(TS, mi(common) - 60))
b = N
P = {"window": [common, stamp(N - 1)], "verified_from": max(MC_START.values()), "single": {}, "groups": {}}
for name in NAMES:
    P["single"][name] = dd(eq[name], a, b)
GROUPS = (("多方 L1+L3+L5", LONG), ("空方 L2+L4+L6+S3_S", SHORT), ("空方三支 L2+L4+L6", ["L2", "L4", "L6"]),
          ("七支合計", NAMES), ("六支合計（不含 S3_S）", NAMES[:-1]))
for g, mem in GROUPS:
    x = dd(sum(eq[n] for n in mem), a, b)
    s = sum(P["single"][n]["dd"] for n in mem)
    x["sum_single"] = s
    x["ratio"] = round(x["dd"] / s, 3)
    k = int(np.searchsorted(TS, mi(x["trough_at"])))
    each = {}
    for n in mem:
        seg = eq[n][a:k + 1] - eq[n][a]
        each[n] = round(float(np.maximum.accumulate(seg)[-1] - seg[-1]))
    x["each_at_trough"] = each
    P["groups"][g] = x
# 日損益相關（日曆日最後一根 1 分 K）
day = TS[a:b] // 1440
last = np.r_[np.nonzero(np.diff(day))[0], len(day) - 1]
dp = {n: np.diff(eq[n][a:b][last]) for n in NAMES}
P["corr"] = {x: {y: round(float(np.corrcoef(dp[x], dp[y])[0, 1]), 2) for y in NAMES} for x in NAMES}
P["net_window"] = {n: round(float(eq[n][b - 1] - eq[n][a])) for n in NAMES}
out["portfolio"] = P
(E.OUT / "tearsheet.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

# ---- 螢幕摘要 ----
print("波動分段切點（日 ATR20÷收盤 %）:", out["regime_cut_atr_pct"])
for n in NAMES:
    S = out["strategies"][n]
    print(f"\n== {n}  全期 {S['first'][:10]}～{S['last'][:10]}（MC 佐證自 {S['mc_start'][:10]}） all {S['all']}")
    print("  逐年(*=推論):", " ".join(f"{y}{'' if v['verified'] else '*'}:{v['net']}/{v['n']}" for y, v in S["yearly"].items()))
    print("  最大年份:", S["top_year"], " 虧損年/總年:", S["loss_years"])
    print("  波動:", S["regime"])
    print("  出場:", S["exit"])
    print("  回撤(MC期間，1分K收盤):", S["dd_mc_period"])
print("\n== 組合 window", P["window"], "七支都有 MC 佐證自", P["verified_from"])
for g, x in P["groups"].items():
    print(f"  {g}: dd {x['dd']}（微台 {round(x['dd'] / 20)}） {x['peak_at']}→{x['trough_at']}  各支加總 {x['sum_single']} 比 {x['ratio']}  當時各支 {x['each_at_trough']}")
print("  單支:", {n: v["dd"] for n, v in P["single"].items()})
print("  窗內淨利:", P["net_window"])
print("  相關:")
for n in NAMES:
    print("   ", n, P["corr"][n])
