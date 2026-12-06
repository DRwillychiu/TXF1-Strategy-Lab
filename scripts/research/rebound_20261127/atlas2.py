"""全部歷史的「急殺 → 反彈」波段（11/28 Willy：把所有歷史行情中有出現急殺的反彈行情，全部抓出來分析）。只描述。

資料：台指期 1 分 K，2000-01～2026-11（2017-05-15 前只有日盤），換月乘比例調整（百分比不受影響）。
波段法（zigzag，用最高、最低價）：反轉門檻 r ＝ 0.5%、1%、2%、3%、5%（價格百分比，跨年代可比）
  下跌波段：波段高點 → 波段低點（跌幅 ≥ r）；接著的上漲波段：波段低點 → 下一個波段高點（＝這次的反彈行情）
每筆波段的欄位：
  下殺：跌幅 %、點數（原始）、花幾分鐘（交易分鐘）、速度（%／小時）、速度在同門檻內的分位（急殺＝最快的 1/3）
  反彈：漲幅 %、點數、回補（反彈 ÷ 下殺）、花幾分鐘、是否收復下殺起點（V 轉）、反彈後下一段又跌多少
  低點那一刻：年、日夜盤、30 分鐘時段、星期、是否結算日、是否連假前最後一個交易日
  行情（前一個交易日日 K）：多頭／空頭／盤整／其他（同 atlas_regime：ER20 < 0.25 盤整；60 日線上且上彎多頭；下且下彎空頭）
  第幾段：同一個交易日內、同門檻的第幾個下跌波段
  跳空：下殺波段是否跨過休盤（日盤↔夜盤、隔夜、週末）
  量：下殺期間每分鐘成交量 ÷ 之前 5 個交易日每分鐘平均
  區間位置：低點是否跌破前 20 個交易日最低點
輸出：atlas2_out/legs_{r}.csv、atlas2.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/atlas2.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vregime as VR  # noqa: E402
import plunge_phenomenon as PH  # noqa: E402
from step4_backtest import settlement_days  # noqa: E402

RS = [0.005, 0.01, 0.02, 0.03, 0.05]


def load(src):
    ts, O, H, L, C, V, sess, sidx = VR.load(src, dt.date(2000, 1, 1), dt.date(2026, 11, 25), day_only=False)
    Craw = C.copy()
    O, H, L, C, _ = PH.roll_adjust(ts, O, H, L, C, sess)
    t64 = np.array(ts, dtype="datetime64[m]")
    sess = np.asarray(sess)
    sh = np.where(sess == 1, t64 - np.timedelta64(6, "h"), t64)
    day = sh.astype("datetime64[D]")
    ddays = np.unique(day[sess == 0])
    j = np.where(sess == 1, np.searchsorted(ddays, day, side="right"), np.searchsorted(ddays, day, side="left"))
    j = np.minimum(j, len(ddays) - 1)
    gap = np.r_[0, np.diff(t64).astype(np.int64)]
    return {"ts": t64, "H": H, "L": L, "C": C, "Craw": Craw, "V": V, "sess": sess, "tday": j, "ddays": ddays, "gap": gap}


def daily(m):
    j = m["tday"]
    last = np.r_[np.flatnonzero(np.diff(j) != 0), len(j) - 1]
    first = np.r_[0, last[:-1] + 1]
    C = pd.Series(m["C"][last])
    Lo = pd.Series(np.minimum.reduceat(m["L"], first))
    er = (C - C.shift(20)).abs() / C.diff().abs().rolling(20).sum()
    sma60 = C.rolling(60).mean()
    up = (C > sma60) & (sma60 > sma60.shift(10))
    dn = (C < sma60) & (sma60 < sma60.shift(10))
    reg = np.where(er < 0.25, "盤整", np.where(up, "多頭", np.where(dn, "空頭", "其他")))
    reg = np.where(er.isna() | sma60.isna(), "無", reg)
    lo20 = Lo.rolling(20).min().shift(1).values
    vol = pd.Series(np.add.reduceat(m["V"], first) / (last - first + 1)).rolling(5).mean().shift(1).values
    dates = m["ddays"][j[last]]
    settle = set(settlement_days([pd.Timestamp(x).date() for x in m["ddays"]]))
    is_set = np.array([pd.Timestamp(x).date() in settle for x in dates])
    nxt_gap = np.r_[np.diff(dates).astype(np.int64), 1]
    pre_hol = nxt_gap > 3                                                # 之後休市超過 3 天（含連假）
    return {"tday_of": j[last], "reg": reg, "lo20": lo20, "vol5": vol, "settle": is_set, "pre_hol": pre_hol, "dates": dates}


def zigzag(H, L, r):
    piv = []                                                             # (index, price, 'H'/'L')
    n = len(H)
    trend, ext_i, ext_p = 0, 0, H[0]
    lo_i, lo_p, hi_i, hi_p = 0, L[0], 0, H[0]
    for i in range(1, n):
        if trend >= 0:
            if H[i] > hi_p:
                hi_i, hi_p = i, H[i]
            if L[i] <= hi_p * (1 - r) and (trend == 1 or True):
                if trend == 1 or hi_i < i:
                    piv.append((hi_i, hi_p, "H"))
                    trend, lo_i, lo_p = -1, i, L[i]
                    continue
        if trend <= 0:
            if L[i] < lo_p:
                lo_i, lo_p = i, L[i]
            if H[i] >= lo_p * (1 + r):
                piv.append((lo_i, lo_p, "L"))
                trend, hi_i, hi_p = 1, i, H[i]
    return piv


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "atlas2_out"
    out.mkdir(exist_ok=True)
    m = load(src)
    d = daily(m)
    ratio = m["C"] / m["Craw"]
    brk = np.cumsum(m["gap"] > 30)                                       # 休盤段落編號
    res = {}
    for r in RS:
        piv = zigzag(m["H"], m["L"], r)
        # 保證高低交替
        cl = []
        for p in piv:
            if cl and cl[-1][2] == p[2]:
                if (p[2] == "H" and p[1] > cl[-1][1]) or (p[2] == "L" and p[1] < cl[-1][1]):
                    cl[-1] = p
                continue
            cl.append(p)
        rows = []
        day_count = {}
        for a in range(len(cl) - 3):
            h0, l0, h1, l1 = cl[a], cl[a + 1], cl[a + 2], cl[a + 3]
            if h0[2] != "H":
                continue
            ih, il, ih2, il2 = h0[0], l0[0], h1[0], l1[0]
            drop = (h0[1] - l0[1]) / h0[1]
            reb = (h1[1] - l0[1]) / l0[1]
            mins = max(il - ih, 1)
            td = m["tday"][il]
            jd = int(np.searchsorted(d["tday_of"], td))
            jprev = jd - 1
            reg = d["reg"][jprev] if jprev >= 0 else "無"
            key = (td,)
            day_count[key] = day_count.get(key, 0) + 1
            vleg = m["V"][ih:il + 1].mean()
            v5 = d["vol5"][jd] if jd < len(d["vol5"]) else np.nan
            t = pd.Timestamp(m["ts"][il])
            hh = t.hour * 100 + t.minute
            rat = ratio[il]
            rows.append({"high_time": str(pd.Timestamp(m["ts"][ih])), "low_time": str(t), "peak_time": str(pd.Timestamp(m["ts"][ih2])),
                         "year": int(str(m["ts"][il])[:4]), "night": int(m["sess"][il] == 1), "bucket": (hh // 100) * 100 + (30 if hh % 100 >= 30 else 0),
                         "dow": int(t.dayofweek), "settle": bool(d["settle"][jd]) if jd < len(d["settle"]) else False,
                         "pre_holiday": bool(d["pre_hol"][jd]) if jd < len(d["pre_hol"]) else False, "regime": reg,
                         "nth_today": int(day_count[key]), "gap_in_leg": bool(brk[il] != brk[ih]),
                         "vol_x": float(vleg / v5) if v5 and np.isfinite(v5) and v5 > 0 else np.nan,
                         "break_20d_low": bool(jprev >= 0 and np.isfinite(d["lo20"][jd]) and l0[1] < d["lo20"][jd]),
                         "drop_pct": float(drop * 100), "drop_pts": float((h0[1] - l0[1]) / rat), "drop_min": int(mins),
                         "speed_pct_h": float(drop * 100 / mins * 60), "reb_pct": float(reb * 100), "reb_pts": float((h1[1] - l0[1]) / rat),
                         "retrace": float((h1[1] - l0[1]) / (h0[1] - l0[1])), "reb_min": int(max(ih2 - il, 1)),
                         "v_turn": bool(h1[1] >= h0[1]), "next_drop_pct": float((h1[1] - l1[1]) / h1[1] * 100),
                         "next_low_below": bool(l1[1] < l0[1])})
        # 鏡像對照：急漲 → 回檔（低點 → 高點 → 下一個低點）
        up = []
        for a in range(len(cl) - 3):
            l0, h0, l1, h1 = cl[a], cl[a + 1], cl[a + 2], cl[a + 3]
            if l0[2] != "L":
                continue
            il, ih, il2 = l0[0], h0[0], l1[0]
            td = m["tday"][ih]
            jprev = int(np.searchsorted(d["tday_of"], td)) - 1
            rat = ratio[ih]
            mins = max(ih - il, 1)
            rise = (h0[1] - l0[1]) / l0[1]
            up.append({"low_time": str(pd.Timestamp(m["ts"][il])), "high_time": str(pd.Timestamp(m["ts"][ih])), "year": int(str(m["ts"][ih])[:4]),
                       "regime": d["reg"][jprev] if jprev >= 0 else "無", "gap_in_leg": bool(brk[il] != brk[ih]),
                       "rise_pct": float(rise * 100), "rise_pts": float((h0[1] - l0[1]) / rat), "rise_min": int(mins), "speed_pct_h": float(rise * 100 / mins * 60),
                       "pb_pct": float((h0[1] - l1[1]) / h0[1] * 100), "pb_pts": float((h0[1] - l1[1]) / rat), "retrace": float((h0[1] - l1[1]) / (h0[1] - l0[1])),
                       "pb_min": int(max(il2 - ih, 1)), "v_turn": bool(l1[1] <= l0[1]), "next_high_above": bool(h1[1] > h0[1])})
        du = pd.DataFrame(up)
        u1, u2 = np.percentile(du.speed_pct_h, [33.3, 66.7])
        du["speed_class"] = np.where(du.speed_pct_h > u2, "急漲", np.where(du.speed_pct_h > u1, "中速", "緩漲"))
        du.to_csv(out / f"legs_up_{r * 100:g}.csv", index=False, encoding="utf-8-sig")
        df = pd.DataFrame(rows)
        q1, q2 = np.percentile(df.speed_pct_h, [33.3, 66.7])
        df["speed_class"] = np.where(df.speed_pct_h > q2, "急殺", np.where(df.speed_pct_h > q1, "中速", "緩跌"))
        df.to_csv(out / f"legs_{r * 100:g}.csv", index=False, encoding="utf-8-sig")
        res[f"{r * 100:g}"] = {"n": int(len(df)), "speed_cuts": [float(q1), float(q2)]}
        print(r, len(df), "fast", int((df.speed_class == "急殺").sum()), "speed cuts %/h", round(q1, 2), round(q2, 2), flush=True)
    (out / "atlas2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
