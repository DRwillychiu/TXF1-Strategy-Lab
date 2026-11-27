"""現行設定（每支微台 2 口）下：多方、空方帳戶最多同時持有幾口；多空會不會同時有部位。推論。
Willy 11/22：「今天多方、空方策略分別最多持有多少口?再來會有同時持有多空部位?」
成交分鐘用 account_dd.Bars.fill_idx（MC 時間戳是 K 棒結束時間，在該根 K 棒內找實際成交那一分鐘）。

Usage:
  python -I -X utf8 scripts/research/account_dd_20261122/position_overlap.py <TXF1 1 分鐘.txt> <out.md>
"""
import bisect
import collections
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account_dd as A  # noqa: E402

LONG = ["L1", "L3", "L5"]
SHORT = ["L2", "L4", "L6", "S3_S"]


def lots_series(bars, tr, i0):
    n = bars.n - i0
    pos = np.zeros(n, dtype=np.int32)
    for t in tr:
        a = bars.fill_idx(t["e"], t["ep"], t["D"]) - i0
        z = bars.fill_idx(t["x"], t["xp"], t["D"], a + i0) - i0
        if z > a >= 0:
            pos[a:z] += int(round(t["q"]))
    return pos


def fmt(v):
    return f"{v:,.0f}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    min_path, out_md = sys.argv[1], sys.argv[2]
    S = {k: A.single(k)[0] for k in A.REPORTS}
    P = {k: A.portfolio(A.PF_SIG[k], 1) for k in A.PF_SIG}
    bars = A.Bars(min_path, dt.datetime(2017, 1, 1))
    ts = bars.ts
    L = ["# 同時持倉口數與多空重疊（現行每支微台 2 口，2026-11-22，推論）", "",
         "> 程式：`scripts/research/account_dd_20261122/position_overlap.py`（附 .txt）。逐分鐘數持倉口數。", ""]

    periods = [
        ("2025-08-18 起（全部用單支報表）", dt.datetime(2025, 8, 18), {k: S[k] for k in LONG + SHORT}),
        ("2020-12-21 起（L1、L5 用 11/20 投組報表，參考）", dt.datetime(2020, 12, 21), {**{k: S[k] for k in LONG + SHORT}, "L1": P["L1"], "L5": P["L5"]}),
    ]
    for title, t0, src in periods:
        i0 = bisect.bisect_left(ts, t0)
        per = {k: lots_series(bars, [t for t in src[k] if t["e"] >= t0], i0) for k in LONG + SHORT}
        L += [f"## {title}", ""]
        # 單支檢查
        L += ["單支最多同時口數（檢查：應 ≤ 2）：" + "、".join(f"{k} {int(per[k].max())}" for k in LONG + SHORT), ""]
        lg = sum(per[k] for k in LONG)
        sh = sum(per[k] for k in SHORT)
        sh3 = sum(per[k] for k in SHORT if k != "S3_S")
        tot_min = len(lg)
        for name, arr, members in (("多方 L1＋L3＋L5", lg, LONG), ("空方 L2＋L4＋L6（現在）", sh3, [k for k in SHORT if k != "S3_S"]),
                                   ("空方＋S3_S", sh, SHORT)):
            mx = int(arr.max()); j = int(np.argmax(arr))
            who = "、".join(f"{k} {int(per[k][j])}" for k in members if per[k][j])
            dist = collections.Counter(arr.tolist())
            held = sum(v for k, v in dist.items() if k > 0)
            L += [f"**{name}**：最多同時 **{mx} 口**（第一次在 {ts[i0 + j]:%Y-%m-%d %H:%M}：{who}）",
                  "", "| 同時口數 | 時間占比（持倉時） |", "|---|---|"]
            for k in sorted(dist):
                if k > 0:
                    L.append(f"| {k} | {dist[k] / held * 100:.1f}% |")
            days_max = sorted({(ts[i0 + i] + dt.timedelta(hours=9)).date() for i in np.nonzero(arr == mx)[0]})
            L += ["", f"達到 {mx} 口的交易日：{len(days_max)} 天（" + "、".join(f"{d:%Y-%m-%d}" for d in days_max[:12]) + ("…" if len(days_max) > 12 else "") + "）", ""]
        # 多空重疊
        for name, sarr in (("空方 L2＋L4＋L6", sh3), ("空方＋S3_S", sh)):
            both = (lg > 0) & (sarr > 0)
            nb = int(both.sum())
            days = sorted({(ts[i0 + i] + dt.timedelta(hours=9)).date() for i in np.nonzero(both)[0]})
            alld = len(set((t + dt.timedelta(hours=9)).date() for t in ts[i0:]))
            gross = (lg + sarr)[both]
            L += [f"**多方 vs {name} 同時有部位**：{nb:,} 分鐘，占全部時間 {nb / tot_min * 100:.1f}%；"
                  f"發生在 {len(days)} 個交易日（占 {len(days) / alld * 100:.1f}%）；重疊時多＋空合計最多 {int(gross.max()) if nb else 0} 口。", ""]
            if nb:
                ym = collections.Counter(f"{d:%Y}" for d in days)
                L.append("每年發生天數：" + "、".join(f"{y} {c}" for y, c in sorted(ym.items())))
                pairs = []
                for a_ in LONG:
                    for b_ in [k for k in SHORT if name.endswith("S3_S") or k != "S3_S"]:
                        m_ = (per[a_] > 0) & (per[b_] > 0)
                        if m_.any():
                            dd_ = {(ts[i0 + i] + dt.timedelta(hours=9)).date() for i in np.nonzero(m_)[0]}
                            pairs.append(f"{a_}×{b_} {len(dd_)} 天／{int(m_.sum()):,} 分鐘")
                L.append("哪兩支重疊：" + "、".join(pairs))
                L.append("")
        # 最後一根的部位
        L += [f"資料最後一根 {ts[-1]:%Y-%m-%d %H:%M} 的部位：" + ("、".join(f"{k} {int(per[k][-1])} 口" for k in LONG + SHORT if per[k][-1]) or "全部空手"), ""]
    Path(out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
