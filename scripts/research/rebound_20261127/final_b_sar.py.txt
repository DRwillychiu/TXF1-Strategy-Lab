"""最後一輪 B：空單（L2、L4、L6）虧損出場後反手做多——先看 2018–2024 現象；達標才考 2025–26。
照 REBOUND_FINAL_PROTOCOL_20261128.md 第 3 節（啟動核對 SHA）。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/final_b_sar.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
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

LOCK = "REBOUND_FINAL_PROTOCOL_20261128.md"
ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / "tests" / "fixtures"
SHORTS = {"L2": ("mc_L2_v110_20261122_trades.csv", 60), "L4": ("mc_L4_v110_20261122_trades.csv", 15), "L6": ("mc_L6_v100_20261122_trades.csv", 5)}
HS = [15, 30, 60, 120, 240]
COST, Z_REQ, N_SET, SEED = 13.6, 2.33, 1000, 20261128


def check_lock(base):
    info = json.loads((base / "final_out" / "criteria_lock.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((base / LOCK).read_bytes()).hexdigest()
    if sha != info["sha256"]:
        raise SystemExit(f"協定 SHA 不符，拒跑：{sha}")
    return sha


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sha = check_lock(base)
    out = base / "final_out"
    m = PS.load(src)
    ts = m["ts"]
    ratio = m["C"] / m["Craw"]
    Or, Hr, Cr = m["O"] / ratio, m["H"] / ratio, m["Craw"]
    n = len(ts)
    ev = []
    for name, (fn, tf) in SHORTS.items():
        d = pd.read_csv(FIX / fn)
        d = d[d.net_ntd < 0]
        for _, r in d.iterrows():
            te = np.datetime64(pd.Timestamp(r.exit_dt), "m")
            ke = int(np.searchsorted(ts, te))
            if ke >= n - 300:
                continue
            k0 = int(np.searchsorted(ts, te - np.timedelta64(tf, "m"), side="right"))
            seg = np.flatnonzero(Hr[k0:ke + 1] >= r.exit_px - 1e-9)
            ks = k0 + int(seg[0]) if len(seg) else ke
            ev.append({"strategy": name, "k": ks, "found": bool(len(seg)), "exit_dt": r.exit_dt, "label": r.exit_label,
                       "X": float(r.exit_px - r.entry_px), "exit_px": float(r.exit_px)})
    e = pd.DataFrame(ev).drop_duplicates(subset=["strategy", "k"]).sort_values("k").reset_index(drop=True)
    e["year"] = (ts[e.k.values].astype("datetime64[Y]").astype(int) + 1970)
    e["time"] = [str(pd.Timestamp(ts[k])) for k in e.k]
    e["entry"] = Or[e.k.values + 1] + 5.0
    for h in HS:
        e[f"f{h}"] = Cr[e.k.values + h] - e.entry
    yrs = ts.astype("datetime64[Y]").astype(int) + 1970
    bucket = (m["hhmm"] // 100) * 100 + (m["hhmm"] % 100 >= 30) * 30
    idx_all = np.arange(n)
    rng = np.random.default_rng(SEED)

    def placebo(sub):
        sets = np.zeros((N_SET, len(HS)))
        pools = {}
        for k in sub.k.values:
            key = (int(yrs[k]), int(bucket[k]), int(m["sess"][k]))
            if key not in pools:
                pools[key] = idx_all[(yrs == key[0]) & (bucket == key[1]) & (m["sess"] == key[2]) & (idx_all < n - 300)]
        for i, k in enumerate(sub.k.values):
            pool = pools[(int(yrs[k]), int(bucket[k]), int(m["sess"][k]))]
            pk = rng.choice(pool, size=N_SET)
            ent = Or[pk + 1] + 5.0
            for jh, h in enumerate(HS):
                sets[:, jh] += Cr[pk + h] - ent
        return sets / len(sub)

    def analyse(sub):
        pl = placebo(sub)
        g = {"n": int(len(sub)), "X_median": float(sub.X.median())}
        for jh, h in enumerate(HS):
            mean = float(sub[f"f{h}"].mean())
            g[str(h)] = {"mean": mean, "placebo": float(pl[:, jh].mean()), "excess": float(mean - pl[:, jh].mean()),
                         "z": float((mean - pl[:, jh].mean()) / pl[:, jh].std(ddof=1)), "win": float((sub[f"f{h}"] > 0).mean())}
        return g

    dis = e[e.year <= 2024]
    res = {"lock_sha256": sha, "n_events_total": int(len(e)), "found_share": float(e.found.mean()),
           "discovery_2018_24": {"ALL": analyse(dis)}}
    for s in SHORTS:
        if (dis.strategy == s).sum() >= 15:
            res["discovery_2018_24"][s] = analyse(dis[dis.strategy == s])
    big = dis[dis.X >= dis.X.quantile(0.67)]
    res["discovery_2018_24"]["虧損距離最大的 1/3（描述）"] = analyse(big)
    A = res["discovery_2018_24"]["ALL"]
    qual = [h for h in HS if A[str(h)]["excess"] >= COST and A[str(h)]["z"] >= Z_REQ]
    neg = [h for h in HS if A[str(h)]["z"] <= -Z_REQ]
    res["qualified_horizons"] = qual
    res["significantly_negative_horizons"] = neg
    res["qualified"] = bool(qual)
    e[e.year <= 2024].drop(columns=[c for c in e.columns if c.startswith("f")]).to_csv(out / "sar_events_2018_24.csv", index=False, encoding="utf-8-sig")
    (out / "b_sar.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print("events", len(e), "found", round(e.found.mean(), 3), "discovery n", len(dis), "2025-26 n（不看結果）", int((e.year >= 2025).sum()))
    for nm, g in res["discovery_2018_24"].items():
        print(nm, g["n"], "X med", round(g["X_median"]), {h: (round(g[str(h)]["mean"], 1), round(g[str(h)]["excess"], 1), round(g[str(h)]["z"], 2), round(g[str(h)]["win"], 2)) for h in HS})
    print("qualified", qual, "neg", neg)


if __name__ == "__main__":
    main()
