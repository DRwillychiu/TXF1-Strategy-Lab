"""拆多方帳戶最深回落的來源（Willy 11/23「拆多方回撤來源」）。推論。
資料：L1、L3、L5 單支 MC 報表（2025-08-18 起）＋ TXF1 1 分 K；口徑同 account_dd.py（微台每支 2 口，MC ÷20）。
輸出：
  1. 回落起訖（最高點→最低點）與各支貢獻（收盤盯市權益的變化）
  2. 回落期間的每筆交易：進出場訊號、勝負、最大虧損
  3. 行情：台指期在回落期間的走勢、日波動，和逐月損益對照（空方帳戶一起列）

Usage:
  python -I -X utf8 scripts/research/account_dd_20261122/long_dd_breakdown.py <TXF1 1 分鐘.txt> <out.md> <out_trades.csv>
"""
import bisect
import collections
import csv
import datetime as dt
import statistics as st
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account_dd as A  # noqa: E402
from extract_mc_trades import load, trades  # noqa: E402

LONG = ["L1", "L3", "L5"]
SHORT = ["L2", "L4", "L6"]
T0 = dt.datetime(2025, 8, 18)


def labeled(k):
    out = []
    for t in trades(load(str(A.REPORTS[k]))):
        out.append(dict(s=k, e=A.parse_dt(t["entry_dt"]), x=A.parse_dt(t["exit_dt"]), ein=t["entry_label"],
                        xout=t["exit_label"], ep=float(t["entry_px"]), xp=float(t["exit_px"]), q=float(t["qty"]),
                        net=float(t["net_ntd"]) / A.SCALE))
    return out


def tday(t):
    return (t + dt.timedelta(hours=9)).date()


def fmt(v):
    return f"{v:,.0f}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    min_path, out_md, out_csv = sys.argv[1:4]
    S = {k: A.single(k)[0] for k in A.REPORTS}
    LB = {k: labeled(k) for k in LONG}
    bars = A.Bars(min_path, dt.datetime(2024, 1, 1))
    ts = bars.ts
    i0 = bisect.bisect_left(ts, T0)
    cur = {k: bars.curves([t for t in S[k] if t["e"] >= T0]) for k in LONG + SHORT}
    lo = sum(cur[k][0] for k in LONG); hi = sum(cur[k][1] for k in LONG); cl = sum(cur[k][2] for k in LONG)
    mA, jT = A.mdd_peak(lo, hi, i0)
    pk = np.maximum.accumulate(np.maximum(hi[i0:], 0.0))
    jP = i0 + int(np.argmax(hi[i0:jT + 1] >= pk[jT - i0] - 1e-9))
    after = np.nonzero(cl[jT:] >= hi[jP])[0]
    jR = jT + int(after[0]) if len(after) else None
    L = ["# 多方帳戶最深回落：來源拆解（2026-11-23，推論）", "",
         "> Willy 11/23「拆多方回撤來源」。資料：L1、L3、L5 單支 MC 報表（2025-08-18 起）＋ TXF1 1 分 K；微台每支 2 口，MC 口徑 ÷20。",
         "> 程式：`scripts/research/account_dd_20261122/long_dd_breakdown.py`（附 .txt）。", ""]
    L += ["## 一、回落起訖", "",
          f"- 最高點：{ts[jP]:%Y-%m-%d %H:%M}（權益 {fmt(hi[jP])}）",
          f"- 最低點：{ts[jT]:%Y-%m-%d %H:%M}（權益 {fmt(lo[jT])}）→ 回落 {fmt(mA)}（占 15 萬 {-mA / A.CAP * 100:.1f}%）",
          f"- 歷時：{len({tday(t) for t in ts[jP:jT + 1]})} 個交易日；" + (f"回到最高點：{ts[jR]:%Y-%m-%d}" if jR else "到資料結束（11/21）還沒回到最高點"),
          f"- 台指期：{bars.C[jP]:,.0f} → {bars.C[jT]:,.0f}（{(bars.C[jT] / bars.C[jP] - 1) * 100:+.1f}%）；期間最高 {bars.H[jP:jT + 1].max():,.0f}、最低 {bars.L[jP:jT + 1].min():,.0f}", ""]
    L += ["各支貢獻（收盤盯市權益的變化，最高點那根 → 最低點那根）：", "", "| 策略 | 變化 | 占回落 |", "|---|---|---|"]
    tot = sum(cur[k][2][jT] - cur[k][2][jP] for k in LONG)
    for k in LONG:
        d = cur[k][2][jT] - cur[k][2][jP]
        L.append(f"| {k} | {fmt(d)} | {d / tot * 100:.0f}% |")
    L.append(f"| 合計（收盤盯市） | {fmt(tot)} | 100% |")
    L += ["", f"（合計和 {fmt(mA)} 的差，是最高點用盤中最高、最低點用盤中最低算的部分。）", ""]

    # 二、交易
    t_lo, t_hi = ts[jP], ts[jT]
    ep = [t for k in LONG for t in LB[k] if t["x"] > t_lo and t["e"] <= t_hi]
    L += ["## 二、回落期間的交易（出場在最高點之後、進場在最低點之前）", "",
          "| 策略 | 筆數 | 賺 | 賠 | 勝率 | 合計 | 平均賺 | 平均賠 | 最大一筆虧 |", "|---|---|---|---|---|---|---|---|---|"]
    for k in LONG:
        tt = [t for t in ep if t["s"] == k]
        if not tt:
            L.append(f"| {k} | 0 | | | | | | | |"); continue
        w = [t["net"] for t in tt if t["net"] > 0]; l_ = [t["net"] for t in tt if t["net"] <= 0]
        L.append(f"| {k} | {len(tt)} | {len(w)} | {len(l_)} | {len(w) / len(tt) * 100:.0f}% | {fmt(sum(t['net'] for t in tt))} | {fmt(st.mean(w)) if w else '—'} | {fmt(st.mean(l_)) if l_ else '—'} | {fmt(min(t['net'] for t in tt))} |")
    L.append("")
    # 全期對照
    L += ["對照：同一支在 2025-08-18 起全部交易", "", "| 策略 | 筆數 | 勝率 | 平均賺 | 平均賠 |", "|---|---|---|---|---|"]
    for k in LONG:
        tt = LB[k]
        w = [t["net"] for t in tt if t["net"] > 0]; l_ = [t["net"] for t in tt if t["net"] <= 0]
        L.append(f"| {k} | {len(tt)} | {len(w) / len(tt) * 100:.0f}% | {fmt(st.mean(w))} | {fmt(st.mean(l_))} |")
    L.append("")
    # 出場訊號
    L += ["回落期間依出場訊號：", "", "| 策略 | 出場訊號 | 筆數 | 合計 |", "|---|---|---|---|"]
    g = collections.defaultdict(list)
    for t in ep:
        g[(t["s"], t["xout"])].append(t["net"])
    for (k, x), v in sorted(g.items(), key=lambda kv: sum(kv[1])):
        L.append(f"| {k} | {x} | {len(v)} | {fmt(sum(v))} |")
    L.append("")
    L += ["回落期間虧最多的 10 筆：", "", "| 策略 | 進場 | 進場訊號 | 出場 | 出場訊號 | 進場價 | 出場價 | 損益 |", "|---|---|---|---|---|---|---|---|"]
    for t in sorted(ep, key=lambda t: t["net"])[:10]:
        L.append(f"| {t['s']} | {t['e']:%Y-%m-%d %H:%M} | {t['ein']} | {t['x']:%Y-%m-%d %H:%M} | {t['xout']} | {t['ep']:,.0f} | {t['xp']:,.0f} | {fmt(t['net'])} |")
    L.append("")

    # 三、行情與逐月
    days = collections.OrderedDict()
    for i in range(i0, bars.n):
        d = tday(ts[i])
        if d not in days:
            days[d] = [bars.H[i], bars.L[i], bars.C[i]]
        else:
            r = days[d]; r[0] = max(r[0], bars.H[i]); r[1] = min(r[1], bars.L[i]); r[2] = bars.C[i]
    dl = list(days.items())
    rng = {d: (h - l) / c * 100 for d, (h, l, c) in dl}
    in_ep = [rng[d] for d in days if tday(t_lo) <= d <= tday(t_hi)]
    before = [rng[d] for d in days if d < tday(t_lo)]
    L += ["## 三、行情", "",
          f"- 日內振幅（高－低）÷收盤：回落期間中位數 {st.median(in_ep):.2f}%，之前（2025-08-18 起）中位數 {st.median(before):.2f}%。", ""]
    mon = collections.OrderedDict()
    last_c = {}
    for d, (h, l, c) in dl:
        last_c[d.strftime("%Y-%m")] = c
    months = list(last_c)
    L += ["逐月（收盤盯市損益；台指期月漲跌用月底收盤）：", "",
          "| 月份 | 台指期 | " + " | ".join(LONG) + " | 多方合計 | " + " | ".join(SHORT) + " | 空方合計 |",
          "|---|---|" + "---|" * (len(LONG) + 1 + len(SHORT) + 1)]
    idx_end = {}
    for i in range(i0, bars.n):
        idx_end[tday(ts[i]).strftime("%Y-%m")] = i
    prev_i = i0 - 1; prev_c = None
    for m in months:
        j = idx_end[m]
        cells = []
        for k in LONG + SHORT:
            c2 = cur[k][2]
            cells.append(c2[j] - (c2[prev_i] if prev_i >= i0 else 0.0))
        lc = sum(cells[:len(LONG)]); sc = sum(cells[len(LONG):])
        chg = f"{(last_c[m] / prev_c - 1) * 100:+.1f}%" if prev_c else "—"
        L.append(f"| {m} | {last_c[m]:,.0f}（{chg}） | " + " | ".join(fmt(v) for v in cells[:len(LONG)]) + f" | **{fmt(lc)}** | " + " | ".join(fmt(v) for v in cells[len(LONG):]) + f" | **{fmt(sc)}** |")
        prev_i = j; prev_c = last_c[m]
    L.append("")
    Path(out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["s", "e", "ein", "x", "xout", "ep", "xp", "q", "net"])
        w.writeheader()
        for t in sorted(ep, key=lambda t: t["e"]):
            w.writerow({k: t[k] for k in w.fieldnames})
    print("\n".join(L))


if __name__ == "__main__":
    main()
