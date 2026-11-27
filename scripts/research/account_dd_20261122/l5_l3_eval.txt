"""L5 剔除評估＋L3 依行情分組（標準：docs/ops/account_dd_20261122/L5_L3_eval_criteria_20261123.md，看結果前寫死）。推論。
Usage:
  python -I -X utf8 scripts/research/account_dd_20261122/l5_l3_eval.py <TXF1 1 分鐘.txt> <out.md>
"""
import bisect
import collections
import datetime as dt
import statistics as st
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account_dd as A  # noqa: E402


def fmt(v):
    return f"{v:,.0f}"


def tday(t):
    return (t + dt.timedelta(hours=9)).date()


def combo(bars, src, names, t0):
    i0 = bisect.bisect_left(bars.ts, t0)
    tr = [t for k in names for t in src[k] if t["e"] >= t0]
    lo, hi, cl, r = bars.curves(tr)
    a, _ = A.mdd_peak(lo, hi, i0)
    return dict(net=float(cl[-1]), A=a)


def l5_part(bars, S, P, L):
    datasets = [("甲：單支報表，2025-08-18 起", S, dt.datetime(2025, 8, 18)),
                ("乙：L1、L5 用投組報表，2020-12-21 起（參考）", {**S, "L1": P["L1"], "L5": P["L5"]}, dt.datetime(2020, 12, 21))]
    L += ["## 一、L5 剔除", ""]
    verdicts = []
    for title, src, t0 in datasets:
        w = combo(bars, src, ["L1", "L3", "L5"], t0)
        wo = combo(bars, src, ["L1", "L3"], t0)
        l5 = combo(bars, src, ["L5"], t0)
        years = collections.defaultdict(float)
        for t in src["L5"]:
            if t["e"] >= t0:
                years[t["x"].year] += t["net"]
        oos = sum(t["net"] for t in src["L5"] if t["e"] >= A.OOS)
        c1 = wo["net"] / -wo["A"] > w["net"] / -w["A"]
        neg = sum(1 for v in years.values() if v < 0)
        c2 = neg >= len(years) / 2
        c3 = oos <= 0
        c4 = w["A"] < wo["A"]
        n = sum([c1, c2, c3, c4])
        verdicts.append(n)
        ok = lambda b: "通過" if b else "不通過"
        L += [f"### {title}", "",
              "| 組合 | 淨利 | A 從最高點 | 占 15 萬 | 淨利÷A |", "|---|---|---|---|---|",
              f"| L1＋L3＋L5（現在） | {fmt(w['net'])} | {fmt(w['A'])} | {-w['A'] / A.CAP * 100:.1f}% | {w['net'] / -w['A']:.2f} |",
              f"| L1＋L3（剔除 L5） | {fmt(wo['net'])} | {fmt(wo['A'])} | {-wo['A'] / A.CAP * 100:.1f}% | {wo['net'] / -wo['A']:.2f} |",
              f"| L5 單支 | {fmt(l5['net'])} | {fmt(l5['A'])} | {-l5['A'] / A.CAP * 100:.1f}% | {l5['net'] / -l5['A']:.2f} |", "",
              "L5 逐年（依出場年）：" + "、".join(f"{y} {fmt(v)}" for y, v in sorted(years.items())), "",
              "| 檢查 | 結果 | 依據 |", "|---|---|---|",
              f"| 1 全期效率 | {ok(c1)} | 剔除後 {wo['net'] / -wo['A']:.2f} vs 現在 {w['net'] / -w['A']:.2f} |",
              f"| 2 逐年 | {ok(c2)} | 虧錢 {neg} 年／共 {len(years)} 年 |",
              f"| 3 樣本外 | {ok(c3)} | L5 10/5 起 {fmt(oos)} |",
              f"| 4 分散效果 | {ok(c4)} | 有 L5 {fmt(w['A'])} vs 沒有 {fmt(wo['A'])} |",
              f"| **合計** | **{n}／4** | |", ""]
    if all(v >= 3 for v in verdicts):
        res = "建議剔除（兩份資料都 ≥ 3 條）"
    elif any(v >= 3 for v in verdicts):
        res = "不建議立刻剔除，列為觀察（只有一份 ≥ 3 條）"
    else:
        res = "不建議剔除（兩份都 < 3 條）"
    L += [f"**判定：{res}**", "", "另列（不算進判定）：L5 個別層 15%，微台 2 口要分到 436,133。", ""]


def daily(bars):
    d = collections.OrderedDict()
    for i in range(bars.n):
        d[tday(bars.ts[i])] = bars.C[i]
    return list(d.keys()), np.array(list(d.values()))


def l3_part(bars, S, L):
    days, C = daily(bars)
    tr = S["L3"]
    rows = []
    for t in tr:
        k = bisect.bisect_left(days, tday(t["e"])) - 1  # 進場前一個交易日
        if k < 20:
            continue
        er = abs(C[k] - C[k - 20]) / np.abs(np.diff(C[k - 20:k + 1])).sum()
        r20 = C[k] / C[k - 20] - 1
        rows.append(dict(e=t["e"], net=t["net"], er=er, r20=r20))
    L += ["## 二、L3 依進場前行情分組（診斷，不改規則）", "",
          f"- 筆數：{len(rows)}（共 {len(tr)}，前 20 日資料不足的不算）。", ""]
    res = {}
    for key, name in (("er", "效率比 ER20（低＝盤整）"), ("r20", "20 日漲跌幅")):
        v = np.array([r[key] for r in rows])
        q1, q2 = np.quantile(v, [1 / 3, 2 / 3])
        lab = lambda x: "低" if x <= q1 else ("中" if x <= q2 else "高")
        fm = (lambda x: f"{x:.2f}") if key == "er" else (lambda x: f"{x * 100:+.1f}%")
        L += [f"### {name}（三分位切點 {fm(q1)}、{fm(q2)}）", "",
              "| 段 | 組 | 筆數 | 勝率 | 每筆平均 | 合計 |", "|---|---|---|---|---|---|"]
        for seg, a, b in (("2017–2023", 2017, 2023), ("2024–2026", 2024, 2026), ("全期", 2017, 2026)):
            for g in ("低", "中", "高"):
                xs = [r["net"] for r in rows if a <= r["e"].year <= b and lab(r[key]) == g]
                if not xs:
                    continue
                res[(key, seg, g)] = st.mean(xs)
                L.append(f"| {seg} | {g} | {len(xs)} | {sum(1 for x in xs if x > 0) / len(xs) * 100:.0f}% | {fmt(st.mean(xs))} | {fmt(sum(xs))} |")
        L.append("")
    c_er = [res[("er", s, "低")] > res[("er", s, "高")] for s in ("2017–2023", "2024–2026")]
    c_r = [res[("r20", s, "高")] < min(res[("r20", s, "低")], res[("r20", s, "中")]) for s in ("2017–2023", "2024–2026")]
    j = lambda c: "成立（兩段都是）" if all(c) else ("不穩定（只有一段）" if any(c) else "不成立")
    L += [f"**判定：L3 在盤整（ER20 低）比較好 → {j(c_er)}；L3 怕強勢上漲（20 日漲最多那組最差）→ {j(c_r)}**", ""]
    # 最近回落期間（7/31–10/29）的進場落在哪組
    v = np.array([r["er"] for r in rows]); q1, q2 = np.quantile(v, [1 / 3, 2 / 3])
    recent = [r for r in rows if dt.datetime(2026, 7, 31) <= r["e"] <= dt.datetime(2026, 10, 29)]
    cnt = collections.Counter("低" if r["er"] <= q1 else ("中" if r["er"] <= q2 else "高") for r in recent)
    L += [f"- 多方回落期間（2026-07-31～10-29）L3 進場 {len(recent)} 筆的 ER20 分組：" + "、".join(f"{g} {cnt.get(g, 0)}" for g in ("低", "中", "高")), ""]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    min_path, out_md = sys.argv[1:3]
    S = {k: A.single(k)[0] for k in A.REPORTS}
    P = {k: A.portfolio(A.PF_SIG[k], 1) for k in A.PF_SIG}
    bars = A.Bars(min_path, dt.datetime(2017, 1, 1))
    L = ["# L5 剔除評估、L3 盤整行情診斷（2026-11-23，推論）", "",
         "> 標準：`L5_L3_eval_criteria_20261123.md`（看結果前寫死）。程式：`scripts/research/account_dd_20261122/l5_l3_eval.py`（附 .txt）。",
         "> 口徑：微台每支 2 口，MC 口徑 ÷20；A＝從最高點（含持倉）。", ""]
    l5_part(bars, S, P, L)
    l3_part(bars, S, L)
    Path(out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
