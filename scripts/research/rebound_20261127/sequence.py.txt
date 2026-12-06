"""第一段急殺之後的現象順序（11/28 Willy：研究第一根急殺後出現的現象，以及急殺占整段的多少 % 時訊號成立）。只描述。

資料：台指期 1 分 K，2018-01～2026-11，日盤＋夜盤；換月乘比例調整，點數換回原始點數。
第一段急殺：T 分 K（5、15、30、45、60），最近 4 根報酬 ÷ (σ_T × 2) ≤ −2，間隔 ≥ 4 根
  D1＝窗口最高（含前一根收盤）− 窗口最低（LO1）；v1＝D1 ÷ 下殺分鐘；量1＝下殺期間每分鐘量
往後追蹤 48 根 T 分 K（遇到 12 小時以上休市就停），用 1 分 K：
  最新低點 runlow；「反彈確認」＝1 分 K 收盤 ≥ runlow + D1/4（當下就知道）
  每次反彈確認記一筆（同一個 runlow 只記一次）；之後如果跌破 runlow → 新的一段下殺（段數 +1），可以再確認一次
每次反彈確認那一刻的特徵（當下都量得到）：
  ext_now＝(LO1 − runlow) ÷ D1：從第一段低點又殺了第一段的幾倍（0＝還沒破第一段低點）
  first_share_now＝D1 ÷ (窗口最高 − runlow)：第一段占「到目前為止整段」的比例
  段數；最後一段的跌幅 ÷ D1、速度 ÷ v1、每分鐘量 ÷ 量1；距第一段幾分鐘；從 runlow 彈到確認花幾分鐘；
  假跌破＝這次的 runlow 低於上一個低點，而且 15 分鐘內就確認反彈
結果（只在確認之後看）：先漲到 確認價 + D1/2（成功），還是先跌破 runlow（失敗）；隨機走勢的基準＝1/3
另記每個事件的整段：最終低點（48 根內）、第一段占整段的比例、行情（前一交易日）、時段、急殺大小
輸出：seq_out/events_{T}.csv、triggers_{T}.csv
執行：
  python -I -X utf8 scripts/research/rebound_20261127/sequence.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asym as AS  # noqa: E402
import asym_opt as AO  # noqa: E402
import vregime as VR  # noqa: E402
import atlas_regime as ARG  # noqa: E402
import public_screen as PS  # noqa: E402

TFS = [5, 15, 30, 45, 60]
HB = 48


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "seq_out"
    out.mkdir(exist_ok=True)
    m = AS.load(src)
    # 行情：用 public_screen 的日 K 與 atlas_regime 的定義
    mp = PS.load(src)
    bd = PS.daily(mp)
    reg = ARG.regime_series(bd)
    rdays = reg.index.values.astype("datetime64[D]")
    sh = np.where(m["sess"] == 1, m["ts"] - np.timedelta64(6, "h"), m["ts"])
    cal = sh.astype("datetime64[D]")
    ddays = np.unique(cal[m["sess"] == 0])
    tdj = np.where(m["sess"] == 1, np.searchsorted(ddays, cal, side="right"), np.searchsorted(ddays, cal, side="left"))
    tdate = ddays[np.minimum(tdj, len(ddays) - 1)]
    jprev = np.searchsorted(rdays, tdate) - 1
    reg_min = np.where(jprev >= 0, reg.values[np.maximum(jprev, 0)], "無")
    gap = np.r_[0, np.diff(m["ts"]).astype(np.int64)]
    V = None
    try:
        import vregime as _v  # noqa: F401
    except Exception:
        pass
    # 成交量：重新讀（asym.load 沒有保留量）
    import datetime as dt
    ts_, O_, H_, L_, C_, V_, s_, i_ = VR.load(src, dt.date(2017, 5, 15), dt.date(2026, 11, 25), day_only=False)
    V = np.asarray(V_, float)
    assert len(V) == len(m["C"])
    H, L, C = m["H"], m["L"], m["C"]
    for T in TFS:
        b, bpd = AS.bars(m, T)
        nb = len(b["C"])
        lc = np.log(b["C"])
        r = np.r_[np.nan, np.diff(lc)]
        W = 20 * bpd
        sig = pd.Series(r).rolling(W, min_periods=W // 2).std().shift(1).values
        z = np.full(nb, np.nan)
        z[4:] = (lc[4:] - lc[:-4]) / (sig[4:] * 2.0)
        ev = VR.events(z, 2.0, 4)
        ev = ev[(ev >= 5) & (ev + 2 < nb) & (b["tend"][ev] >= np.datetime64("2018-01-01"))]
        erows, trows = [], []
        for eid, t in enumerate(ev):
            k_ev = b["i1"][t]
            w0 = b["i0"][t - 3]
            seg = H[w0:k_ev + 1]
            hin = seg.max()
            HI = max(b["C"][t - 4], hin)
            k_hi = b["i1"][t - 4] if b["C"][t - 4] >= hin else w0 + int(np.argmax(seg))
            LO1 = L[k_hi:k_ev + 1].min()
            k_lo1 = k_hi + int(np.argmin(L[k_hi:k_ev + 1]))
            D1 = HI - LO1
            if D1 <= 0:
                continue
            t1 = max(k_lo1 - k_hi, 1)
            v1 = D1 / t1
            vol1 = V[k_hi:k_lo1 + 1].mean()
            k_end = b["i1"][min(t + HB, nb - 1)]
            g = np.flatnonzero(gap[k_ev + 1:k_end + 1] > 720)
            if len(g):
                k_end = k_ev + int(g[0])
            if k_end <= k_ev + 2:
                continue
            rat = m["ratio"][k_ev]
            final_low = min(LO1, L[k_ev + 1:k_end + 1].min())
            ts0 = pd.Timestamp(m["ts"][k_ev])
            hh = ts0.hour * 100 + ts0.minute
            erows.append({"eid": eid, "time": str(ts0), "year": ts0.year, "night": int(m["sess"][k_ev] == 1),
                          "bucket": (hh // 100) * 100 + (30 if hh % 100 >= 30 else 0), "regime": reg_min[k_ev],
                          "D1_pts": float(D1 / rat), "D1_pct": float(D1 / HI * 100), "t1_min": int(t1),
                          "first_share": float(D1 / (HI - final_low)), "ext_final": float((LO1 - final_low) / D1)})
            runlow, k_run = LO1, k_lo1
            prev_low, legs = LO1, 1
            leg_top, k_top = LO1, k_lo1                                   # 上一次反彈的高點（下一段的起點）
            last_leg = (D1, t1, vol1)
            armed = True
            hi_since = C[k_ev]
            for k in range(k_ev + 1, k_end + 1):
                if L[k] < runlow:
                    if not armed:                                        # 確認過反彈後又破低 → 新的一段
                        legs += 1
                        prev_low = runlow
                        top = H[k_top:k + 1].max()
                        k_top2 = k_top + int(np.argmax(H[k_top:k + 1]))
                        leg_top, k_top = top, k_top2
                    runlow, k_run = L[k], k
                    armed = True
                    if legs > 1:
                        dleg = leg_top - runlow
                        tleg = max(k_run - k_top, 1)
                        last_leg = (dleg, tleg, V[k_top:k_run + 1].mean())
                if armed and C[k] >= runlow + D1 / 4:
                    armed = False
                    k_top = k
                    P = C[k]
                    tgt, stop = P + D1 / 2, runlow
                    res = "none"
                    for kk in range(k + 1, k_end + 1):
                        if L[kk] < stop:
                            res = "fail"
                            break
                        if H[kk] >= tgt:
                            res = "success"
                            break
                    dleg, tleg, vleg = last_leg
                    trows.append({"eid": eid, "time": str(pd.Timestamp(m["ts"][k])), "year": int(str(m["ts"][k])[:4]), "regime": reg_min[k_ev],
                                  "night": int(m["sess"][k] == 1), "legs": legs, "ext_now": float((LO1 - runlow) / D1),
                                  "first_share_now": float(D1 / (HI - runlow)),
                                  "last_leg_D1": float(dleg / D1) if legs > 1 else 1.0,
                                  "speed_ratio": float((dleg / tleg) / v1) if legs > 1 else 1.0,
                                  "vol_ratio": float(vleg / vol1) if legs > 1 and vol1 > 0 else 1.0,
                                  "min_since_event": int(k - k_ev), "bounce_min": int(k - k_run),
                                  "false_break": bool(legs > 1 and runlow < prev_low and (k - k_run) <= 15),
                                  "D1_pts": float(D1 / rat), "dist_low_pts": float((P - runlow) / rat), "result": res})
        pd.DataFrame(erows).to_csv(out / f"events_{T}.csv", index=False, encoding="utf-8-sig")
        tr = pd.DataFrame(trows)
        tr.to_csv(out / f"triggers_{T}.csv", index=False, encoding="utf-8-sig")
        rc = tr[tr.result != "none"]
        print(T, "events", len(erows), "triggers", len(tr), "success", round((rc.result == "success").mean(), 3), flush=True)


if __name__ == "__main__":
    main()
