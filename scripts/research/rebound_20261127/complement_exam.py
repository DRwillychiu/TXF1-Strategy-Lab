"""P1 互補考題：照 COMPLEMENT_P1_criteria_LOCKED_20261128_1523.md（啟動核對 SHA）。

每天市價：每個交易日最後一分鐘（13:45）用 1 分 K 收盤算所有持倉的未實現損益；已實現損益記在出場那個交易日。
  未實現（點）＝方向 × (調整後收盤 ÷ 進場分鐘比例 − 進場價) × 口數；比例＝調整後 ÷ 原始（跨換月不跳）
MC 交易（L1～L6）：已實現點數＝net_ntd ÷ 200 − 微台手續費稅 × 口數；元＝點數 × 10（實盤微台各 2 口，MC 大台 2 口，點數相同）
P1：public_out/trades_P1.csv（微台 1 口，已扣成本與換倉）
寫死檔沒寫、程式採用的細節：(1) MC 時間是 K 棒結束時間，找第一個 ≥ 該時間的分鐘；(2) 未實現沒先扣出場滑價與手續費，出場那天一次扣；
  (3) 隨機多單：同年隨機交易日開盤 +5 進、持有同樣根數後開盤 −5 出，成本與換倉同 P1；(4) 空單最差 5% 日＝該段內空單每日損益最低的 5%。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/complement_exam.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_screen as PS  # noqa: E402

LOCK = "COMPLEMENT_P1_criteria_LOCKED_20261128_1523.md"
ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / "tests" / "fixtures"
FILES = {"L1": ("mc_L1_v110_20261122_trades.csv", 1), "L3": ("mc_L3_v110_20261122_trades.csv", 1), "L5": ("mc_L5_v110_20261122_trades.csv", 1),
         "L2": ("mc_L2_v110_20261122_trades.csv", -1), "L4": ("mc_L4_v110_20261122_trades.csv", -1), "L6": ("mc_L6_v100_20261122_trades.csv", -1)}
SEG = {"2018-24": ("2018-01-01", "2024-12-31"), "2025-26": ("2025-01-01", "2026-11-25")}
N_RAND, SEED, CAP, CAP_ADD = 1000, 20261128, 22500.0, 5000.0


def check_lock(base):
    info = json.loads((base / "compx_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if info["file"] != LOCK or sha != info["sha256"]:
        raise SystemExit(f"寫死檔 SHA 不符，拒跑：{sha}")
    return sha


def mtm_series(m, b, trades, ndays):
    """trades: list of (k_in, k_out, entry_raw, dir, qty, realized_pts)。回傳每日權益（元，累計）。"""
    close_k = b["i1"]
    unreal = np.zeros(ndays)
    realized = np.zeros(ndays)
    for k_in, k_out, e_raw, d, q, rp in trades:
        ratio = m["C"][k_in] / m["Craw"][k_in]
        j0 = int(np.searchsorted(close_k, k_in))            # 進場那個交易日（收盤 ≥ 進場分鐘）
        j1 = int(np.searchsorted(close_k, k_out))           # 出場那個交易日
        if j1 >= ndays:
            j1 = ndays - 1
        js = np.arange(j0, j1)                               # 出場日之前的收盤：未實現
        if len(js):
            unreal[js] += d * (m["C"][close_k[js]] / ratio - e_raw) * q * 10
        realized[j1] += rp * 10
    return np.cumsum(realized) + unreal


def load_mc(m, name):
    fn, d = FILES[name]
    x = pd.read_csv(FIX / fn)
    ts = m["ts"]
    out = []
    for _, r in x.iterrows():
        k_in = int(np.searchsorted(ts, np.datetime64(pd.Timestamp(r.entry_dt), "m")))
        k_out = int(np.searchsorted(ts, np.datetime64(pd.Timestamp(r.exit_dt), "m")))
        if k_in >= len(ts):
            continue
        k_out = min(k_out, len(ts) - 1)
        fee = (PS.cost_pts("TMF", r.entry_px, r.exit_px) - 10) * r.qty
        out.append((k_in, k_out, float(r.entry_px), d, int(r.qty), float(r.net_ntd / 200 - fee)))
    return out


def p1_trades(base, extra_slip=0.0):
    d = pd.read_csv(base / "public_out" / "trades_P1.csv")
    return [(int(r.k_in), int(r.k_out), float(r.entry_raw), 1, 1, float(r.pnl - 2 * extra_slip * (1 + r.n_settle))) for _, r in d.iterrows()], d


def mdd(eq):
    eq = np.asarray(eq, float)
    return float((np.maximum.accumulate(eq) - eq).max()) if len(eq) else 0.0


def seg_idx(b, a, z):
    return np.flatnonzero((b["date"] >= np.datetime64(a)) & (b["date"] <= np.datetime64(z)))


def metrics(eqS, eqP, idx):
    s = eqS[idx] - eqS[idx[0] - 1] if idx[0] > 0 else eqS[idx]
    p = eqP[idx] - eqP[idx[0] - 1] if idx[0] > 0 else eqP[idx]
    ds = np.diff(np.r_[0.0, s])
    dp = np.diff(np.r_[0.0, p])
    worst = ds <= np.percentile(ds, 5)
    return {"shorts_net": float(s[-1]), "comb_net": float(s[-1] + p[-1]), "p1_net": float(p[-1]),
            "shorts_mdd": mdd(np.r_[0.0, s]), "comb_mdd": mdd(np.r_[0.0, s + p]),
            "worst5_n": int(worst.sum()), "p1_on_worst5": float(dp[worst].mean()), "shorts_on_worst5": float(ds[worst].mean()),
            "corr": float(np.corrcoef(ds, dp)[0, 1]) if dp.std() > 0 else None}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "compx_out"
    m = PS.load(src)
    b = PS.daily(m)
    nd = len(b["C"])
    eq = {k: mtm_series(m, b, load_mc(m, k), nd) for k in FILES}
    p1, p1df = p1_trades(base)
    eqP = mtm_series(m, b, p1, nd)
    eqP10 = mtm_series(m, b, p1_trades(base, 5.0)[0], nd)
    eqS = eq["L2"] + eq["L4"] + eq["L6"]
    eqLong = eq["L1"] + eq["L3"] + eq["L5"]
    res = {"lock_sha256": sha, "segments": {}, "stress10": {}}
    for nm, (a, z) in SEG.items():
        idx = seg_idx(b, a, z)
        res["segments"][nm] = metrics(eqS, eqP, idx)
    full = seg_idx(b, "2018-01-01", "2026-11-25")
    res["full"] = metrics(eqS, eqP, full)
    for nm, (a, z) in list(SEG.items()) + [("全期", ("2018-01-01", "2026-11-25"))]:
        res["stress10"][nm] = metrics(eqS, eqP10, seg_idx(b, a, z))
    # 隨機多單對照（全期 MDD 下降幅度）
    rng = np.random.default_rng(SEED)
    yrs = pd.to_datetime(b["date"]).year.values
    red = np.empty(N_RAND)
    s_full = eqS[full] - eqS[full[0] - 1]
    base_mdd = mdd(np.r_[0.0, s_full])
    for rep in range(N_RAND):
        tr = []
        for _, r in p1df.iterrows():
            h = max(int(r.hold_bars), 1)
            pool = np.flatnonzero((yrs == r.year) & (np.arange(nd) + h < nd))
            j = int(rng.choice(pool))
            k_in, k_out = b["i0"][j], b["i0"][j + h]
            rec = PS.make_trade(m, "R", k_in, k_out, PS.n_settle_between(m, k_in, k_out))
            tr.append((k_in, k_out, rec["entry_raw"], 1, 1, rec["pnl"]))
        eR = mtm_series(m, b, tr, nd)
        red[rep] = base_mdd - mdd(np.r_[0.0, s_full + (eR[full] - eR[full[0] - 1])])
    p1_red = base_mdd - res["full"]["comb_mdd"]
    res["random"] = {"p1_mdd_reduction": p1_red, "rand_p95": float(np.percentile(red, 95)), "rand_median": float(np.median(red)),
                     "pct_rank": float((red < p1_red).mean())}
    # 多方帳戶（2025–26）
    idx = seg_idx(b, *SEG["2025-26"])
    lo = eqLong[idx] - eqLong[idx[0] - 1]
    lp = lo + (eqP[idx] - eqP[idx[0] - 1])
    res["long_account"] = {"mdd_without": mdd(np.r_[0.0, lo]), "mdd_with": mdd(np.r_[0.0, lp]), "net_without": float(lo[-1]), "net_with": float(lp[-1])}
    # 回撤發生在哪裡（另報）
    def dd_dates(e, idx):
        e = np.r_[0.0, e]
        peak = np.maximum.accumulate(e)
        t = int(np.argmax(peak - e))
        p = int(np.argmax(e[:t + 1]))
        dates = np.r_[b["date"][idx[0]] - np.timedelta64(1, "D"), b["date"][idx]]
        return [str(dates[p]), str(dates[t])]
    i26 = seg_idx(b, *SEG["2025-26"])
    res["dd_dates"] = {"comb_2025_26": dd_dates((eqS + eqP)[i26] - (eqS + eqP)[i26[0] - 1], i26),
                       "shorts_2025_26": dd_dates(eqS[i26] - eqS[i26[0] - 1], i26),
                       "long_without_2025_26": dd_dates(eqLong[i26] - eqLong[i26[0] - 1], i26),
                       "long_with_2025_26": dd_dates((eqLong + eqP)[i26] - (eqLong + eqP)[i26[0] - 1], i26)}
    # P1 最大浮虧
    fl = []
    for k_in, k_out, e_raw, d, q, rp in p1:
        ratio = m["C"][k_in] / m["Craw"][k_in]
        fl.append(float((m["L"][k_in:k_out + 1].min() / ratio - e_raw) * 10))
    res["p1_worst_float_ntd"] = float(min(fl))
    # 對帳：平倉加總 vs 報表
    res["recon"] = {k: {"mtm_end": float(eq[k][-1]), "mc_sum_ntd_div20": float(pd.read_csv(FIX / FILES[k][0]).net_ntd.sum() / 20)} for k in FILES}
    S, R = res["segments"], res["random"]
    chk = {}
    for nm in SEG:
        g = S[nm]
        chk[f"1 合併淨利 > 空單（{nm}）"] = g["comb_net"] > g["shorts_net"]
        chk[f"2 合併 MDD ≤ 空單（{nm}）"] = g["comb_mdd"] <= g["shorts_mdd"]
        chk[f"3 空單最差 5% 日 P1 > 0（{nm}）"] = g["p1_on_worst5"] > 0
    chk["4 MDD 下降勝過 95% 隨機多單"] = R["p1_mdd_reduction"] > R["rand_p95"]
    la = res["long_account"]
    chk["5 多方帳戶 2025–26 MDD ≤ 22,500 且增加 ≤ 5,000"] = la["mdd_with"] <= CAP and la["mdd_with"] - la["mdd_without"] <= CAP_ADD
    g = res["stress10"]["全期"]
    chk["6 滑價 10 點第 1～3 條仍成立（全期）"] = g["comb_net"] > g["shorts_net"] and g["comb_mdd"] <= g["shorts_mdd"] and g["p1_on_worst5"] > 0
    res["checks"] = {k: bool(v) for k, v in chk.items()}
    res["pass"] = bool(all(chk.values()))
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("segments", "full", "random", "long_account", "p1_worst_float_ntd", "checks", "pass", "recon")},
                     ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
