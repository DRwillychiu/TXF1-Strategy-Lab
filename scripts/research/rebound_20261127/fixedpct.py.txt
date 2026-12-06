"""固定 % 定義的急殺：「X 分鐘內從最高點跌了 Y%」，從那一刻（當下就知道）往後怎麼走。只描述。

資料：台指期 1 分 K，2000-01～2026-11（2017-05 前只有日盤），換月乘比例調整；點數換回原始點數。
事件：某一分鐘收盤時，(最近 X 分鐘最高價 − 收盤) ÷ 最高價 ≥ Y → 事件；之後 X 分鐘內不再算（避免同一段重複）
  X ＝ 5、15、30、60、120、240 分鐘（交易分鐘）；Y ＝ 0.5%、1%、1.5%、2%、3%
往後看（從事件那一分鐘收盤 P 開始；遇到 12 小時以上休市就停）：
  15／30／60／120／240 分鐘後的報酬（%）；240 分鐘內最大漲幅、最大跌幅
  是否跌破「這 X 分鐘的最低點」；再跌多少 %；真正最低點在幾分鐘後
  先漲 Y/3 還是先跌 Y/3；從真正最低點的回補（事後才知道）
對照：
  隨機：同一年、同 30 分鐘時段、同日夜盤所有分鐘的平均報酬（每個事件扣掉它那組的平均＝超額報酬）
  鏡像：「X 分鐘內從最低點漲了 Y%」之後的報酬（看漲跌是否對稱）
分組：行情（多頭／空頭／盤整，前一交易日）、日夜盤、時段、年代、當天第幾次、窗口有沒有跨休盤（跳空）、
      跌破 20 日低點、成交量、跌幅大小（窗口內最大跌幅 ÷ Y）
輸出：fixedpct_out/summary.json、events_X{X}_Y{Y}.csv
執行：
  python -I -X utf8 scripts/research/rebound_20261127/fixedpct.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas2 as A2  # noqa: E402

XS = [5, 15, 30, 60, 120, 240]
YS = [0.005, 0.01, 0.015, 0.02, 0.03]
HS = [15, 30, 60, 120, 240]
HMAX = 240


def tstat(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "fixedpct_out"
    out.mkdir(exist_ok=True)
    m = A2.load(src)
    d = A2.daily(m)
    n = len(m["C"])
    C, H, L, V = m["C"], m["H"], m["L"], m["V"]
    ratio = C / m["Craw"]
    gap = m["gap"]
    longgap = np.cumsum(gap > 720)                                       # 長休市段落
    brk = np.cumsum(gap > 30)                                            # 休盤段落
    ts = m["ts"]
    yrs = ts.astype("datetime64[Y]").astype(int) + 1970
    hh = ((ts - ts.astype("datetime64[D]")).astype(int))
    hhmm = (hh // 60) * 100 + hh % 60
    bucket = (hhmm // 100) * 100 + (hhmm % 100 >= 30) * 30
    # 前瞻報酬（同一長休市段落內才算）
    fwd = {}
    for h in HS:
        f = np.full(n, np.nan)
        ok = np.arange(n) + h < n
        idx = np.flatnonzero(ok)
        same = longgap[idx + h] == longgap[idx]
        f[idx[same]] = (C[idx[same] + h] / C[idx[same]] - 1) * 100
        fwd[h] = f
    grp = pd.DataFrame({"y": yrs, "b": bucket, "s": m["sess"]})
    base_mean = {h: pd.Series(fwd[h]).groupby([grp.y, grp.b, grp.s]).transform("mean").values for h in HS}
    tday = m["tday"]
    jd_of = np.searchsorted(d["tday_of"], tday)
    reg_prev = np.where(jd_of - 1 >= 0, d["reg"][np.maximum(jd_of - 1, 0)], "無")
    lo20 = d["lo20"][np.minimum(jd_of, len(d["lo20"]) - 1)]
    vol5 = d["vol5"][np.minimum(jd_of, len(d["vol5"]) - 1)]
    res = {}
    for X in XS:
        hiX = pd.Series(H).rolling(X, min_periods=X).max().values
        loX = pd.Series(L).rolling(X, min_periods=X).min().values
        dropc = (hiX - C) / hiX
        risec = (C - loX) / loX
        for Y in YS:
            key = f"X{X}_Y{Y * 100:g}"
            rows = []
            last, day_n = -10 ** 9, {}
            for k in np.flatnonzero(np.nan_to_num(dropc, nan=0) >= Y):
                if k - last < X or k + 2 >= n:
                    continue
                last = k
                end = min(k + HMAX, n - 1)
                cut = np.flatnonzero(longgap[k + 1:end + 1] != longgap[k])
                if len(cut):
                    end = k + int(cut[0])
                if end <= k + 1:
                    continue
                Hs, Ls = H[k + 1:end + 1], L[k + 1:end + 1]
                P = C[k]
                w0 = k - X + 1
                wlo = L[w0:k + 1].min()
                whi = hiX[k]
                jl = int(np.argmin(Ls))
                low = min(wlo, Ls[jl])
                t_low = jl + 1 if Ls[jl] < wlo else 0
                peak = Hs[jl:].max() if Ls[jl] < wlo else Hs.max()
                up, dn = P * (1 + Y / 3), P * (1 - Y / 3)
                first = "none"
                for a, b in zip(Hs, Ls):
                    if a >= up or b <= dn:
                        first = "both" if (a >= up and b <= dn) else ("rebound" if a >= up else "continue")
                        break
                td = tday[k]
                day_n[td] = day_n.get(td, 0) + 1
                row = {"time": str(pd.Timestamp(ts[k])), "year": int(yrs[k]), "night": int(m["sess"][k] == 1), "bucket": int(bucket[k]),
                       "regime": reg_prev[k], "nth_today": day_n[td], "gap_in_window": bool(brk[k] != brk[w0]),
                       "break20": bool(np.isfinite(lo20[k]) and C[k] < lo20[k]),
                       "vol_x": float(V[w0:k + 1].mean() / vol5[k]) if np.isfinite(vol5[k]) and vol5[k] > 0 else np.nan,
                       "depth_x": float(((whi - wlo) / whi) / Y), "drop_pts": float((whi - P) / ratio[k]),
                       "break_low": bool(Ls[jl] < wlo), "extra_drop_pct": float((wlo - Ls[jl]) / P * 100) if Ls[jl] < wlo else 0.0,
                       "t_low": int(t_low), "mfe_pct": float((Hs.max() / P - 1) * 100), "mae_pct": float((1 - Ls.min() / P) * 100),
                       "retrace": float((peak - low) / (whi - low)) if whi > low else np.nan, "first": first,
                       "price_raw": float(m["Craw"][k])}
                for h in HS:
                    row[f"r{h}"] = fwd[h][k]
                    row[f"x{h}"] = fwd[h][k] - base_mean[h][k]
                rows.append(row)
            df = pd.DataFrame(rows)
            df.to_csv(out / f"events_{key}.csv", index=False, encoding="utf-8-sig")
            # 鏡像
            mir = []
            last = -10 ** 9
            for k in np.flatnonzero(np.nan_to_num(risec, nan=0) >= Y):
                if k - last < X or k + 2 >= n:
                    continue
                last = k
                mir.append((k, [fwd[h][k] for h in HS], [fwd[h][k] - base_mean[h][k] for h in HS]))
            res[key] = {"n": int(len(df)), "mirror_n": int(len(mir)),
                        "mirror_r": {str(h): float(np.nanmean([x[1][i] for x in mir])) if mir else None for i, h in enumerate(HS)},
                        "mirror_x": {str(h): float(np.nanmean([x[2][i] for x in mir])) if mir else None for i, h in enumerate(HS)},
                        "mirror_xt": {str(h): tstat([x[2][i] for x in mir]) if mir else None for i, h in enumerate(HS)}}
            print(key, "n", len(df), "mirror", len(mir), "x60", round(df.x60.mean(), 3) if len(df) else None,
                  "t", None if not len(df) else round(tstat(df.x60) or 0, 2), "brk", round(df.break_low.mean(), 2) if len(df) else None, flush=True)
    (out / "summary_raw.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
