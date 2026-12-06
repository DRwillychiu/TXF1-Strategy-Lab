"""VFAIL 回測：照 VFAIL_STEP4_criteria_LOCKED_20261128_1206.md 執行（啟動先核對 SHA，不符就拒跑）。

規則（寫死檔第 2 節）：
  事件：T 分 K（10、15、30）收盤，4 根報酬 ÷ (σ_T × 2) ≤ −2，間隔 ≥ 4 根；D＝窗口最高（含前一根收盤）− 窗口最低
  階段 1：1 分 K 收盤 ≥ L1 + D/4（L1＝最新低點，持續更新）→ 不進場，記 H1
  階段 2：L2＝自 H1 以來最低；L2 < L1 − D/16 → 破底，L1＝L2 回到階段 1（最多重來 1 次）
  階段 3：1 分 K 收盤 ≥ L2 + D/8 且 L2 ≥ L1 − D/16 → 訊號；扣成本盈虧比 < 1 → 不進場
  進場：下一分鐘起觸價買單＝訊號收盤價，成交＝max(觸價, 開盤) + 5
  停損：min(L1, L2) − D/16，成交＝min(停損, 開盤) − 5（進場那一分鐘碰到就算，成交＝停損 − 5）
  停利：min(L1, L2) + 0.5 × (窗口最高 − min(L1, L2))，限價，要穿過才成交，滑價 0；同一分鐘兩邊都碰算停損
  時間：事件後 16 根內要有訊號；進場後最多 16 根，下一根開盤市價 − 5 出場
  休市：之後休市超過 12 小時的那一盤（含週末、連假）不進場，持倉在那一盤最後一分鐘收盤 − 5 平倉
  結算日：12:30 起不進場，第一個 ≥ 12:30 的分鐘開盤 − 5 強制出場
寫死檔沒寫、程式採用的細節（報告第 1 節揭露）：
  (1) H1 每創新高就重設，L2 從那一分鐘收盤重新算；(2) 被盈虧比擋掉的訊號不進場，繼續等下一個訊號；
  (3) 觸價單掛到 16 根訊號期限為止；期間跌破 L1 − D/16 或碰到休市、結算 12:30 → 撤單；
  (4) 同一個週期一次只有一個部位，前一筆（或前一個等待中的設定）結束前的事件不算；
  (5) 主要成本用微台（TMF：手續費 12 元／邊＋期交稅），另報大台；(6) 跌停鎖死沒有另外模擬（休市前平倉避開 2025-04-07），報告列出 2025-04 的交易。
隨機對照：每筆交易換成同年、同 30 分鐘時段、同日夜盤的隨機分鐘，以下一分鐘開盤 + 5 市價進場，停損、停利距離與持有規則相同；1000 組，種子固定。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vfail.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rebound_2526 as RB  # noqa: E402
from step4_backtest import cost_pts, settlement_days  # noqa: E402

LOCK = "VFAIL_STEP4_criteria_LOCKED_20261128_1206.md"
TFS = [10, 15, 30]
SLIP = 5.0
T_REQ = 2.77
N_RAND, SEED = 1000, 20261128


def check_lock(base):
    info = json.loads((base / "vfail_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if info["file"] != LOCK or sha != info["sha256"]:
        raise SystemExit(f"寫死檔 SHA 不符，拒跑：{sha}")
    return sha


def fee_pts(prod, a, b):
    return cost_pts(prod, a, b) - 2 * SLIP


def prep(m):
    n = len(m["C"])
    gap = m["gap"]
    seg = np.cumsum(gap > 30)
    seg_last = np.r_[np.flatnonzero(np.diff(seg) != 0), n - 1]
    nxt_gap = np.r_[gap[1:], 10 ** 6]
    seg_closure = nxt_gap[seg_last] > 720
    ts = m["ts"]
    hhmm = (ts - ts.astype("datetime64[D]")).astype(int)
    hhmm = (hhmm // 60) * 100 + hhmm % 60
    day_dates = sorted({pd.Timestamp(x).date() for x in np.unique(ts[m["sess"] == 0].astype("datetime64[D]"))})
    st = settlement_days(day_dates)
    dd = ts.astype("datetime64[D]")
    sdays = np.array([np.datetime64(d) for d in sorted(st)], dtype="datetime64[D]")
    is_settle = np.isin(dd, sdays) & (m["sess"] == 0)
    cut = is_settle & (hhmm >= 1230) & (hhmm <= 1345)
    noentry = seg_closure[seg] | cut
    cut_idx = np.flatnonzero(cut & np.r_[True, ~cut[:-1]])          # 每個結算日 12:30 的第一分鐘
    clo_last = seg_last[seg_closure]
    return {"seg": seg, "noentry": noentry, "cut_idx": cut_idx, "clo_last": clo_last, "hhmm": hhmm}


def limit_for(m, P, b, bar_of_min, kf):
    """進場在 kf：回傳 (k_lim, 種類)；種類 open＝在 k_lim 開盤出場，close＝在 k_lim 收盤出場。"""
    j = bar_of_min[kf]
    k_time = b["i0"][j + 17] if j + 17 < len(b["i0"]) else len(m["C"]) - 1
    cands = [(k_time, "open", "time")]
    i = np.searchsorted(P["cut_idx"], kf + 1)
    if i < len(P["cut_idx"]):
        cands.append((int(P["cut_idx"][i]), "open", "settle"))
    i = np.searchsorted(P["clo_last"], kf)
    if i < len(P["clo_last"]):
        cands.append((int(P["clo_last"][i]), "close", "closure"))
    return min(cands, key=lambda x: (x[0], x[1] == "open"))


def sim(m, kf, E, S, TP, lim):
    """從進場分鐘 kf 模擬到 lim；回傳 (出場價, 出場分鐘, 原因)。"""
    k_lim, kind, why = lim
    hi = k_lim if kind == "open" else k_lim + 1
    Ls, Hs = m["L"][kf:hi], m["H"][kf:hi]
    hs = Ls <= S
    ht = Hs > TP
    if len(ht):
        ht[0] = False
    i_s = int(np.argmax(hs)) if hs.any() else 10 ** 9
    i_t = int(np.argmax(ht)) if ht.any() else 10 ** 9
    if i_s == 10 ** 9 and i_t == 10 ** 9:
        if kind == "open":
            return m["O"][k_lim] - SLIP, k_lim, why
        return m["C"][k_lim] - SLIP, k_lim, why
    if i_s <= i_t:
        k = kf + i_s
        px = S - SLIP if i_s == 0 else min(S, m["O"][k]) - SLIP
        return px, k, "stop"
    return TP, kf + i_t, "target"


def run_tf(m, P, T, prod="TMF"):
    b, bpd = RB.bars(m, T)
    nb = len(b["C"])
    bar_of_min = np.repeat(np.arange(nb), b["i1"] - b["i0"] + 1)
    lc = np.log(b["C"])
    r = np.r_[np.nan, np.diff(lc)]
    W = 20 * bpd
    sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
    z = np.full(nb, np.nan)
    z[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
    ev = RB.events(z, 2.0, 4)
    ev = ev[(ev >= 5) & (ev + 18 < nb) & (b["tend"][ev] >= np.datetime64("2025-01-01"))]
    trades, busy_until, stats = [], -1, {"events": 0, "skipped_busy": 0, "no_stage1": 0, "broke_twice": 0, "rr_reject": 0,
                                         "no_signal": 0, "cancel": 0, "unfilled": 0}
    for t in ev:
        k_ev = b["i1"][t]
        if k_ev <= busy_until:
            stats["skipped_busy"] += 1
            continue
        stats["events"] += 1
        hi_in = b["H"][t - 3:t + 1].max()
        HIW = max(b["C"][t - 4], hi_in)
        L1 = b["L"][t - 3:t + 1].min()
        D = HIW - L1
        if D <= 0:
            continue
        k_end = b["i1"][min(t + 16, nb - 1)]
        stage, retries, H1, L2, order, reached1, rr_rej = 0, 0, None, None, None, False, 0
        k = k_ev + 1
        outcome = "no_signal"
        while k <= k_end:
            if stage < 2 and m["gap"][k] > 720:
                outcome = "cancel"
                break
            if stage == 0:
                if m["L"][k] < L1:
                    L1 = m["L"][k]
                if m["C"][k] >= L1 + D / 4:
                    stage, H1, L2, reached1 = 1, m["H"][k], m["C"][k], True
            elif stage == 1:
                if m["H"][k] > H1:
                    H1, L2 = m["H"][k], m["C"][k]
                else:
                    L2 = min(L2, m["L"][k])
                if L2 < L1 - D / 16:
                    if retries == 0:
                        retries, L1, stage = 1, L2, 0
                        k += 1
                        continue
                    outcome = "broke_twice"
                    break
                if m["C"][k] >= L2 + D / 8 and not P["noentry"][k] and k + 1 <= k_end and not P["noentry"][k + 1]:
                    lo = min(L1, L2)
                    trig = m["C"][k]
                    S = lo - D / 16
                    TP = lo + 0.5 * (HIW - lo)
                    Ee = trig + SLIP
                    f = fee_pts(prod, Ee, TP)
                    rr = (TP - Ee - f) / (Ee - (S - SLIP) + f)
                    if rr < 1:
                        rr_rej += 1
                    else:
                        order = {"k_sig": k, "trig": trig, "S": S, "TP": TP, "lo": lo, "L1": L1, "L2": L2, "H1": H1, "rr": rr}
                        stage = 2
            elif stage == 2:
                if P["noentry"][k] or m["gap"][k] > 720:
                    outcome = "cancel"
                    break
                if m["H"][k] >= order["trig"]:
                    E = max(order["trig"], m["O"][k]) + SLIP
                    lim = limit_for(m, P, b, bar_of_min, k)
                    X, kx, why = sim(m, k, E, order["S"], order["TP"], lim)
                    fee = fee_pts(prod, E, X)
                    fee_txf = fee_pts("TXF", E, X)
                    trades.append({"tf": T, "event": str(pd.Timestamp(b["tend"][t])), "signal": str(pd.Timestamp(m["ts"][order["k_sig"]])),
                                   "entry_time": str(pd.Timestamp(m["ts"][k])), "exit_time": str(pd.Timestamp(m["ts"][kx])),
                                   "year": int(str(m["ts"][k])[:4]), "k_entry": int(k), "k_exit": int(kx),
                                   "D": float(D), "HIW": float(HIW), "L1": float(order["L1"]), "L2": float(order["L2"]),
                                   "H1": float(order["H1"]), "trig": float(order["trig"]), "entry": float(E), "stop": float(order["S"]),
                                   "target": float(order["TP"]), "exit": float(X), "reason": why, "rr_plan": float(order["rr"]),
                                   "gross": float(X - E), "fee": float(fee), "pnl": float(X - E - fee), "pnl_txf": float(X - E - fee_txf),
                                   "night": int(m["sess"][k] == 1), "retried": retries})
                    busy_until = kx
                    outcome = "trade"
                    break
                if m["L"][k] < order["L1"] - D / 16:
                    outcome = "cancel"
                    break
            k += 1
        if outcome == "trade":
            continue
        busy_until = max(busy_until, k)
        if outcome == "no_signal":
            if order is not None:
                stats["unfilled"] += 1
            elif not reached1:
                stats["no_stage1"] += 1
            elif rr_rej:
                stats["rr_reject"] += 1
            else:
                stats["no_signal"] += 1
        else:
            stats[outcome] += 1
    return pd.DataFrame(trades), stats, b, bar_of_min


def tstat(x):
    x = np.asarray(x, float)
    if len(x) < 2 or x.std(ddof=1) == 0:
        return None
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def random_control(m, P, b, bar_of_min, tr, rng):
    """每筆換成同年、同 30 分鐘、同日夜盤的隨機分鐘；回傳 N_RAND 組的平均每筆損益。"""
    ts = m["ts"]
    yr = ts.astype("datetime64[Y]").astype(int) + 1970
    bucket = (P["hhmm"] // 100) * 100 + (P["hhmm"] % 100 >= 30) * 30
    ok = (~P["noentry"]) & (np.arange(len(ts)) + 2 < len(ts)) & (yr >= 2025)
    ok[:-1] &= ~P["noentry"][1:]
    pools = {}
    for i, row in tr.iterrows():
        k = int(row.k_entry)
        key = (yr[k], int(bucket[k]), int(m["sess"][k]))
        if key not in pools:
            pools[key] = np.flatnonzero(ok & (yr == key[0]) & (bucket == key[1]) & (m["sess"] == key[2]))
    means = np.empty(N_RAND)
    for rep in range(N_RAND):
        pn = []
        for _, row in tr.iterrows():
            k0 = int(row.k_entry)
            pool = pools[(yr[k0], int(bucket[k0]), int(m["sess"][k0]))]
            k = int(rng.choice(pool)) + 1
            E = m["O"][k] + SLIP
            S = E - (row.entry - row.stop)
            TP = E + (row.target - row.entry)
            lim = limit_for(m, P, b, bar_of_min, k)
            X, _, _ = sim(m, k, E, S, TP, lim)
            pn.append(X - E - row.fee)
        means[rep] = np.mean(pn)
    return means


def summarise(tr, rnd):
    out = {"n": int(len(tr))}
    if not len(tr):
        return out
    for nm, s in (("ALL", tr), ("2025", tr[tr.year == 2025]), ("2026", tr[tr.year == 2026])):
        win = s[s.reason == "target"]
        out[nm] = {"n": int(len(s)), "mean": float(s.pnl.mean()) if len(s) else None, "t": tstat(s.pnl),
                   "mean_txf": float(s.pnl_txf.mean()) if len(s) else None,
                   "win": float((s.reason == "target").mean()) if len(s) else None,
                   "reasons": s.reason.value_counts().to_dict(), "sum": float(s.pnl.sum())}
    loss = (tr.entry - tr.stop + SLIP + tr.fee)
    gain = (tr.target - tr.entry - tr.fee)
    out["breakeven_win"] = float((loss / (loss + gain)).mean())
    out["med"] = {"D": float(tr.D.median()), "risk": float((tr.entry - tr.stop).median()), "reward": float((tr.target - tr.entry).median()),
                  "rr_plan": float(tr.rr_plan.median())}
    for s_ in (10, 20):
        extra = (s_ - SLIP) * (1 + (tr.reason != "target").astype(int))
        out[f"stress_{s_}"] = {"mean": float((tr.pnl - extra).mean()), "t": tstat(tr.pnl - extra)}
    out["rand"] = {"p95": float(np.percentile(rnd, 95)), "median": float(np.median(rnd)),
                   "pct_rank": float((rnd < tr.pnl.mean()).mean())}
    eq = tr.pnl.cumsum()
    out["mdd_pts"] = float((eq.cummax() - eq).max())
    return out


def verdict(s):
    if s["n"] == 0:
        return {"pass": False, "observe": True, "why": ["沒有交易"]}
    why, ok = [], True
    obs = s["2025"]["n"] < 30 or s["2026"]["n"] < 30
    a = s["ALL"]
    c1 = a["mean"] > 0 and (a["t"] or 0) >= T_REQ
    c2 = (s["2025"]["mean"] or -1) > 0 and (s["2026"]["mean"] or -1) > 0
    c3 = a["mean"] > s["rand"]["p95"]
    c4 = s["stress_10"]["mean"] > 0
    for c, nm in ((c1, f"合併 t ≥ {T_REQ}"), (c2, "兩年都 > 0"), (c3, "勝過 95% 隨機"), (c4, "滑價 10 點仍 > 0")):
        why.append(("✔ " if c else "✘ ") + nm)
        ok &= c
    return {"pass": bool(ok and not obs), "observe": bool(obs), "why": why}


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "vfail_out"
    m = RB.load(src)
    P = prep(m)
    rng = np.random.default_rng(SEED)
    res = {"lock_sha256": sha, "tfs": {}}
    for T in TFS:
        tr, st, b, bom = run_tf(m, P, T)
        tr.to_csv(out / f"trades_{T}.csv", index=False, encoding="utf-8-sig")
        rnd = random_control(m, P, b, bom, tr, rng) if len(tr) else np.array([0.0])
        s = summarise(tr, rnd)
        s["funnel"] = st
        s["verdict"] = verdict(s)
        res["tfs"][str(T)] = s
        a = s.get("ALL", {})
        print(T, "trades", s["n"], "mean", a.get("mean"), "t", a.get("t"), "25", s.get("2025", {}).get("mean"),
              "26", s.get("2026", {}).get("mean"), "rand95", s.get("rand", {}).get("p95"), "verdict", s["verdict"], "funnel", st, flush=True)
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
