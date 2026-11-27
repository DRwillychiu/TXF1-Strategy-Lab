"""L5 候選改法 K0–K3 照 docs/ops/l5_opt_20261126/L5_OPT_criteria_20261126.md 的五條門檻判定。
只用 .pla 已有的開關（參數覆寫），不改策略檔。K0 先對體檢的 trades_L5_base.csv 自我檢查。
Usage: python -X utf8 scripts/research/l5_opt_20261126/l5_candidates.py
"""
import csv, json, sys, datetime as dt
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tearsheet_20261126"))
import ts_engine as E  # noqa
from txfcore.quotes import fast  # noqa
from txfcore.types.mctime import mc_date_to_date  # noqa

CANDS = {"K0": {}, "K1": {"Min_RR_Mid": 99}, "K2": {"Night_Only": True}, "K3": {"Stop_Day_On": True}}
NAME = {"K0": "現行 V1.1.0", "K1": "只留箱底腿", "K2": "只做夜盤", "K3": "停損改前一日振幅"}
HZ = 465

def mi(s): return int(np.datetime64(s.replace(" ", "T"), "m").astype(np.int64))
def stamp(b): return mi(dt.datetime.combine(mc_date_to_date(b.mc_date), dt.time(b.mc_time // 100, b.mc_time % 100)).strftime("%Y-%m-%d %H:%M"))
m = fast.load_minutes(E.DATA); TS, H, L, C = m.ts, m.h, m.l, m.c
D = m.daily().to_list(); W = m.weekly().to_list()
dts = np.array([stamp(b) for b in D]); wts = np.array([stamp(b) for b in W])
dh, dl, dc = (np.array([getattr(b, k) for b in D]) for k in ("high", "low", "close")); wc = np.array([b.close for b in W])
tr = np.maximum(dh[1:] - dl[1:], np.maximum(abs(dh[1:] - dc[:-1]), abs(dl[1:] - dc[:-1])))
ATR = np.full(len(D), np.nan)
for i in range(20, len(D)): ATR[i] = tr[i - 20:i].mean()
def ma(x, n, i): return x[i - n + 1:i + 1].mean() if i >= n - 1 else np.nan
def sess_of(t):
    x = int(t) % 1440; hh = x // 60 * 100 + x % 60
    return "日盤" if 845 < hh <= 1345 else "夜盤"

# 對照組：同濾網任一 15 分 K（分時段）
i0 = int(np.searchsorted(TS, mi("2018-03-01 00:00")))
BASE = {"日盤": [], "夜盤": []}
for i in range(i0, len(TS) - 1500, 15):
    t = TS[i]; j = int(np.searchsorted(dts, t, "right") - 1); w = int(np.searchsorted(wts, t, "right") - 1)
    if (dc[j] > ma(dc, 60, j)) and (wc[w] > ma(wc, 20, w)) and (wc[w] > ma(wc, 60, w)):
        BASE[sess_of(t)].append((C[i + HZ] - C[i]) / ATR[j])
BM = {k: float(np.mean(v)) for k, v in BASE.items()}

def trades_of(rows):
    T = {}
    for r in rows:
        e_dt, lab, e_px, x_dt, x_lab, x_px, q, net = r
        t = T.setdefault((e_dt, lab), {"entry": e_dt, "px": float(e_px), "net": 0.0, "last": x_dt})
        t["net"] += float(net); t["last"] = max(t["last"], x_dt)
    out = sorted(T.values(), key=lambda t: t["entry"])
    for t in out:
        e = mi(t["entry"]); j = int(np.searchsorted(dts, e, "right") - 1)
        t["A"] = float(ATR[j]); t["u"] = t["net"] / 400.0 / t["A"]; t["y"] = int(t["entry"][:4])
        t["s"] = int(np.searchsorted(TS, e - 15, "right")); t["e"] = int(np.searchsorted(TS, mi(t["last"]), "right")) - 1
        t["sess"] = sess_of(e); t["fwd"] = (C[min(t["s"] + HZ, len(C) - 1)] - t["px"]) / t["A"]
    return out

def minute_dd(tr_):
    realized = np.zeros(len(TS)); openp = np.zeros(len(TS))
    for t in tr_:                                   # 微台 2 口 ＝ 大台 2 口淨利 ÷ 20
        realized[t["e"]] += t["net"] / 20.0
        if t["e"] > t["s"]:
            openp[t["s"]:t["e"]] += (C[t["s"]:t["e"]] - t["px"]) * 10.0 * 2
    eq = np.cumsum(realized) + openp
    pk = np.maximum.accumulate(np.maximum(eq, 0.0)); return float((pk - eq).max())

feed = E.Feed("L5")
res = {}
for k, over in CANDS.items():
    rows = feed.run(over)
    if k == "K0":
        ref = list(csv.DictReader((E.OUT / "trades_L5_base.csv").open(encoding="utf-8")))
        same = len(ref) == len(rows) and all(abs(float(a["net_ntd"]) - b[7]) < 1e-6 and a["entry_dt"] == b[0] for a, b in zip(ref, rows))
        print(f"K0 自我檢查（對體檢 trades_L5_base.csv 逐列）：{'PASS' if same else 'FAIL'}  {len(rows)} 列")
        if not same: sys.exit(1)
    E.save("L5", rows, f"cand_{k}")
    tr_ = trades_of(rows)
    u = np.array([t["u"] for t in tr_]); tstat = u.mean() / (u.std(ddof=1) / np.sqrt(len(u)))
    yr = {y: round(float(sum(t["u"] for t in tr_ if t["y"] == y)), 2) for y in range(2018, 2027)}
    a = sum(v for y, v in yr.items() if y <= 2021); b = sum(v for y, v in yr.items() if y >= 2022)
    f = np.array([t["fwd"] for t in tr_]); bm = float(np.mean([BM[t["sess"]] for t in tr_]))
    ft = (f.mean() - bm) / (f.std(ddof=1) / np.sqrt(len(f)))
    dd = minute_dd(tr_)
    res[k] = {"name": NAME[k], "over": {kk: str(vv) for kk, vv in over.items()}, "n": len(tr_), "u_sum": round(float(u.sum()), 2),
              "u_mean": round(float(u.mean()), 4), "t": round(float(tstat), 2), "u_2018_21": round(a, 2), "u_2022_26": round(b, 2),
              "pos_years": sum(1 for v in yr.values() if v > 0), "years": yr, "net_big2": round(sum(t["net"] for t in tr_)),
              "dd_micro2": round(dd), "fwd465": round(float(f.mean()), 4), "base465": round(bm, 4), "fwd_t": round(float(ft), 2)}
k0dd = res["K0"]["dd_micro2"]
for k, r in res.items():
    g = [r["u_mean"] > 0 and r["t"] >= 2.0, r["u_2018_21"] > 0 and r["u_2022_26"] > 0, r["pos_years"] >= 6,
         r["dd_micro2"] <= k0dd, r["fwd_t"] >= 2.0]
    r["gates"] = g; r["pass"] = all(g)
print(f"\n{'':4s}{'改法':14s}{'筆':>5s}{'u合計':>8s}{'t':>6s}{'18-21':>8s}{'22-26':>8s}{'正年':>5s}{'淨利大台2口':>13s}{'回撤微台2口':>12s}{'進場t':>7s}  門檻1-5")
for k, r in res.items():
    print(f"{k:4s}{r['name']:14s}{r['n']:>5d}{r['u_sum']:>8.2f}{r['t']:>6.2f}{r['u_2018_21']:>8.2f}{r['u_2022_26']:>8.2f}{r['pos_years']:>4d}/9"
          f"{r['net_big2']:>13,}{r['dd_micro2']:>12,}{r['fwd_t']:>7.2f}  {''.join('過' if x else '✗' for x in r['gates'])}  {'通過' if r['pass'] else '不通過'}")
print("\n逐年 u：")
for k, r in res.items():
    print(k, "  ".join(f"{y}:{v:+.2f}" for y, v in r["years"].items()))
(HERE / "out/l5_candidates.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
