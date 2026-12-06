"""反彈前後的變化（11/28 Willy：不管多頭或空頭的急殺，出現反彈的前後發生哪些變化，再細微、再廣都要；例如成交量開始放大）。只描述。

資料：台指期 1 分 K，2018-01～2026-11，日盤＋夜盤；換月乘比例調整。
樣本：sequence.py 的「反彈確認」（T＝5/15/30/45/60 分 K 第一段急殺後，1 分 K 收盤 ≥ 最新低點 + D1/4），共約 3 萬次。
  成功＝之後先漲到 確認價 + D1/2；失敗＝之後先跌破那個低點（＝假底）。兩者都是「彈了 D1/4 的低點」，差別只在後來守不守得住。
每分鐘的量、振幅都和「同一時段（同盤別、同一分鐘）前 20 個交易日的中位數」比，所以 1.0＝平常。
看兩件事：
  A. 以低點那一分鐘為 0，往前、往後各 60 分鐘，各項指標的平均軌跡（成功 vs 失敗，多頭／空頭／盤整）
  B. 確認那一刻「當下量得到」的 17 個特徵，分 5 組，看成功率比隨機基準多幾個百分點；
     分組切點只用 2018–24 定，再套到 2025–26 看是否同向；日期叢集 bootstrap 算區間
輸出：turn_out/profiles.json、features_{T}.csv、feat_summary.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/turn_profile.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asym as AS  # noqa: E402
import vregime as VR  # noqa: E402

TFS = [5, 15, 30, 45, 60]
OFF = np.arange(-60, 61)
REG = {"多頭": "bull", "空頭": "bear", "盤整": "range"}


def tod_base(key, x):
    s = pd.DataFrame({"k": key, "x": x})
    return s.groupby("k")["x"].transform(lambda v: v.shift(1).rolling(20, min_periods=10).median()).values


def win(arr, seg, a, lo, hi):
    """arr 在 [a+lo, a+hi] 的值（跨盤別為 nan），回傳 (n, hi-lo+1)"""
    o = np.arange(lo, hi + 1)
    idx = np.clip(a[:, None] + o[None, :], 0, len(arr) - 1)
    v = arr[idx].astype(float)
    v[seg[idx] != seg[a][:, None]] = np.nan
    return v


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    sq, out = base / "seq_out", base / "turn_out"
    out.mkdir(exist_ok=True)
    m = AS.load(src)
    _, _, _, _, _, V, _, _ = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    O, H, L, C, ts = m["O"], m["H"], m["L"], m["C"], m["ts"]
    n = len(C)
    assert len(V) == n
    gap = np.r_[10 ** 6, np.diff(ts).astype(np.int64)]
    seg = np.cumsum(gap > 60)
    key = m["sess"] * 10000 + m["sidx"]
    rng = (H - L) / C
    r1 = np.r_[np.nan, np.diff(np.log(C))]
    r1[gap > 60] = np.nan
    print("基準計算中", flush=True)
    vb = tod_base(key, V)
    rb = tod_base(key, rng)
    ab = tod_base(key, np.abs(r1))
    lv = np.log((V + 1) / (vb + 1))                       # 量 ÷ 平常（log）
    lr = np.log((rng + 1e-5) / (rb + 1e-5))               # 振幅 ÷ 平常（log）
    zr = r1 / np.where(ab > 0, ab, np.nan)                # 1 分報酬 ÷ 平常絕對報酬
    hl = H - L
    clv = np.where(hl > 0, (C - L) / np.where(hl > 0, hl, 1), np.nan)
    lw = np.where(hl > 0, (np.minimum(O, C) - L) / np.where(hl > 0, hl, 1), np.nan)
    upv = V * (C > O)
    dnv = V * (C < O)
    profiles = {}
    for T in TFS:
        tr = pd.read_csv(sq / f"triggers_{T}.csv", encoding="utf-8-sig")
        tr = tr[tr.result != "none"].reset_index(drop=True)
        k = np.searchsorted(ts, np.array(pd.to_datetime(tr.time).values, dtype="datetime64[m]"))
        assert np.all(ts[k] == np.array(pd.to_datetime(tr.time).values, dtype="datetime64[m]"))
        a = k - tr.bounce_min.values                       # 低點那一分鐘
        D1 = tr.D1_pts.values * m["ratio"][k]
        chk = np.abs((C[k] - L[a]) / m["ratio"][k] - tr.dist_low_pts.values) / tr.D1_pts.values
        print(T, "低點對帳：差>D1的1%筆數", int((chk > 0.01).sum()), "最大", round(float(chk.max()), 4), flush=True)
        assert chk.max() < 0.03                             # 差異只來自換月比例取 k 或 k_ev
        succ = (tr.result == "success").values
        p0 = (tr.dist_low_pts / (tr.dist_low_pts + tr.D1_pts / 2)).values
        # ---- A. 軌跡 ----
        W = {"vol": win(lv, seg, a, -60, 60), "rng": win(lr, seg, a, -60, 60), "ret": win(zr, seg, a, -60, 60),
             "clv": win(clv, seg, a, -60, 60)}
        upw, vw = win(upv, seg, a, -60, 60), win(V.astype(float), seg, a, -60, 60)
        px = (win(C, seg, a, -60, 60) - L[a][:, None]) / D1[:, None]
        prof = {}
        groups = {"all": np.ones(len(tr), bool)}
        for zh, en in REG.items():
            groups[en] = (tr.regime == zh).values
        for gname, g in groups.items():
            for res, rm in (("s", succ), ("f", ~succ)):
                mk = g & rm
                if mk.sum() < 30:
                    continue
                d = {"n": int(mk.sum())}
                for f in ("vol", "rng"):
                    d[f] = np.round(np.exp(np.nanmean(W[f][mk], 0)), 3).tolist()
                d["ret"] = np.round(np.nanmean(W["ret"][mk], 0), 3).tolist()
                d["clv"] = np.round(np.nanmean(W["clv"][mk], 0), 3).tolist()
                d["upshare"] = np.round(np.nansum(upw[mk], 0) / np.nansum(vw[mk], 0), 3).tolist()
                d["px"] = np.round(np.nanmedian(px[mk], 0), 3).tolist()
                prof[f"{gname}_{res}"] = d
        profiles[str(T)] = prof
        # ---- B. 確認當下量得到的特徵 ----
        def mw(arr, lo, hi, anchor=a):
            return np.nanmean(win(arr, seg, anchor, lo, hi), 1)
        bm = tr.bounce_min.values
        # 反彈期間（低點後到確認），bounce_min=0 時用低點那根
        bidx = np.arange(1, 61)
        bwin_v = win(V.astype(float), seg, a, 1, 60)
        bmask = bidx[None, :] <= bm[:, None]
        bv = np.where(bmask, bwin_v, 0).sum(1)
        bu = np.where(bmask, win(upv, seg, a, 1, 60), 0).sum(1)
        blv = np.where(bmask, win(lv, seg, a, 1, 60), np.nan)
        blr = np.where(bmask, win(lr, seg, a, 1, 60), np.nan)
        with np.errstate(all="ignore"):
            b_lv = np.where(bm > 0, np.nanmean(blv, 1), lv[a])
            b_lr = np.where(bm > 0, np.nanmean(blr, 1), lr[a])
            b_up = np.where(bm > 0, bu / np.where(bv > 0, bv, np.nan), (C[a] > O[a]).astype(float))
            Lw = win(L, seg, a, -30, 0)
            runmin = np.fmin.accumulate(np.where(np.isnan(Lw), np.inf, Lw), axis=1)
            newlows = (Lw[:, 1:] < runmin[:, :-1]).sum(1)
            c0, c5, c10 = C[a], np.take(C, np.maximum(a - 5, 0)), np.take(C, np.maximum(a - 10, 0))
            dv15 = np.nansum(win(dnv, seg, a, -14, 0), 1) / np.nansum(win(V.astype(float), seg, a, -14, 0), 1)
            F = {
                "低點那分鐘的量": lv[a],
                "低點前後3分最大量": np.nanmax(win(lv, seg, a, -2, 0), 1),
                "量：最後5分比前25分": mw(lv, -4, 0) - mw(lv, -29, -5),
                "低點前5分的量水準": mw(lv, -4, 0),
                "反彈期間的量": b_lv,
                "反彈量比殺到低點的量": b_lv - mw(lv, -4, 0),
                "確認那分鐘的量": lv[k],
                "反彈期間上漲K的量占比": b_up,
                "低點前15分下跌K的量占比": dv15,
                "振幅：最後5分比前25分": mw(lr, -4, 0) - mw(lr, -29, -5),
                "低點前30分的振幅水準": mw(lr, -29, 0),
                "反彈期間的振幅": b_lr,
                "低點那根下影線比例": lw[a],
                "低點那根收盤位置": clv[a],
                "減速：最後5分跌幅減前5分(÷D1)": ((c0 - c5) - (c5 - c10)) / D1,
                "低點前30分創新低次數": newlows.astype(float),
                "從低點彈到確認的分鐘": bm.astype(float),
            }
        ff = pd.DataFrame(F)
        ff["succ"] = succ.astype(int)
        ff["p0"] = p0
        ff["year"] = tr.year.values
        ff["regime"] = tr.regime.values
        ff["date"] = pd.to_datetime(tr.time).dt.date.astype(str).values
        ff["legs"] = tr.legs.values
        ff.to_csv(out / f"features_{T}.csv", index=False, encoding="utf-8-sig")
        print(T, "triggers", len(tr), "success", round(succ.mean(), 3), flush=True)
    (out / "profiles.json").write_text(json.dumps(profiles, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
