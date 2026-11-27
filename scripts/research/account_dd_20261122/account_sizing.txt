"""兩個方案（Willy 11/22「兩種都做」）。推論。
方案一 減口數：帳戶 150,000 不變，列舉每支 0／1／2 口微台，找同時符合兩層上限的組合。
方案二 加資金：口數維持每支 2 口，算每個帳戶要多少資金。

兩層上限（Willy 11/22，ev_20261122170121_f1ff、ev_20261122171603_0e5d、ev_20261122173029_8ced，待 /ok）：
  - 總體層：帳戶合併回撤 ≤ 帳戶 × 20%。
  - 個別層：每支回撤 ≤ 分到的資金 × 上限（趨勢 20%：L1、L2、L6、S3_S；盤整 15%：L3、L4）。
    L5（盤整＋趨勢）未定，這裡用 15%（較嚴），另列 20% 的結果。
  - 個別層要的資金加總 ≤ 帳戶資金，才分得出來。
兩種回撤算法都做：A 從最高點（含持倉）、B 從起始資金（30 個交易日最差）。
口數縮放：1 口 ＝ 2 口的一半（線性）。L4、L5 有分批出場，1 口時實際行為不同，是近似。

Usage:
  python -I -X utf8 scripts/research/account_dd_20261122/account_sizing.py <TXF1 1 分鐘.txt> <out.md>
"""
import bisect
import datetime as dt
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account_dd as A  # noqa: E402

CAP, LIMIT = A.CAP, A.LIMIT
IND = {"L1": 0.20, "L2": 0.20, "L6": 0.20, "S3_S": 0.20, "L3": 0.15, "L4": 0.15, "L5": 0.15}
LOTS = (0, 1, 2)


def prep(bars, S, names, t_start):
    i0 = bisect.bisect_left(bars.ts, t_start)
    icut = bisect.bisect_left(bars.ts, A.OOS)
    cur = {}
    for k in names:
        tr = [t for t in S[k] if t["e"] >= t_start]
        lo, hi, cl, r = bars.curves(tr, 0.5)  # 1 口
        cur[k] = tuple(x[i0:].astype(np.float64) for x in (lo, hi, cl, r))
    starts = [s - i0 for s in bars.day_start if s >= i0]
    return cur, starts, icut - i0


def dd_pair(lo, hi, cl, starts, n=30):
    pk = np.maximum.accumulate(np.maximum(hi, 0.0))
    a = float((lo - pk).min())
    b = 0.0
    for k, s in enumerate(starts):
        e = starts[k + n] if k + n < len(starts) else len(lo)
        base = cl[s - 1] if s > 0 else 0.0
        b = min(b, float(lo[s:e].min()) - base)
    return a, b


def run(cur, starts, icut, names, cap=CAP, l5=0.15):
    ind = dict(IND, L5=l5)
    single = {}
    for k in names:
        lo, hi, cl, _ = cur[k]
        single[k] = dd_pair(lo, hi, cl, starts)  # 1 口
    rows = []
    for combo in itertools.product(LOTS, repeat=len(names)):
        if not any(combo):
            continue
        lo = sum(q * cur[k][0] for k, q in zip(names, combo))
        hi = sum(q * cur[k][1] for k, q in zip(names, combo))
        cl = sum(q * cur[k][2] for k, q in zip(names, combo))
        a, b = dd_pair(lo, hi, cl, starts)
        need_a = sum(-q * single[k][0] / ind[k] for k, q in zip(names, combo))  # 個別層線性近似：q 口 ＝ q × 1 口
        need_b = sum(-q * single[k][1] / ind[k] for k, q in zip(names, combo))
        net = float(cl[-1]); oos = float(cl[-1] - cl[icut - 1])
        rows.append(dict(combo=combo, a=a, b=b, need_a=need_a, need_b=need_b, net=net, oos=oos))
    return single, rows


def fmt(v):
    return f"{v:,.0f}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    min_path, out_md = sys.argv[1], sys.argv[2]
    S = {k: A.single(k)[0] for k in A.REPORTS}
    bars = A.Bars(min_path, dt.datetime(2017, 1, 1))
    L = ["# 減口數與加資金兩個方案（2026-11-22，推論）", "",
         "> Willy 11/22「兩種都做」。程式：`scripts/research/account_dd_20261122/account_sizing.py`（附 .txt）。",
         "> 兩層上限：總體 帳戶 20%；個別 趨勢 20%（L1、L2、L6、S3_S）／盤整 15%（L3、L4）；L5 未定，主表用 15%，另列 20%。",
         "> 兩種算法：A 從最高點（含持倉）、B 從起始資金（30 個交易日最差）。口數線性縮放（L4、L5 1 口時分批出場不同，是近似）。",
         "> 個別層『需要的資金』＝ 各支（口數 × 每口回撤 ÷ 上限）加總；這是各支自己最差那次的總和，比合併回撤保守。", ""]
    accts = [
        ("多方帳戶", ["L1", "L3", "L5"], dt.datetime(2025, 8, 18), "2025-08-18 起（單支報表，15 個月）"),
        ("空方帳戶", ["L2", "L4", "L6", "S3_S"], dt.datetime(2020, 2, 26), "2020-02-26 起"),
    ]
    for title, names, t0, period in accts:
        cur, starts, icut = prep(bars, S, names, t0)
        for l5 in ((0.15, 0.20) if "L5" in names else (0.15,)):
            single, rows = run(cur, starts, icut, names, l5=l5)
            tag = f"（L5 用 {int(l5 * 100)}%）" if "L5" in names else ""
            L += [f"## {title}{tag}：{period}", ""]
            L += ["每口回撤（1 口微台）：", "", "| 策略 | 個別上限 | A 從最高點 | B 30 日最差 | A 每口要分到 | B 每口要分到 |", "|---|---|---|---|---|---|"]
            ind = dict(IND, L5=l5)
            for k in names:
                a, b = single[k]
                L.append(f"| {k} | {int(ind[k] * 100)}% | {fmt(a)} | {fmt(b)} | {fmt(-a / ind[k])} | {fmt(-b / ind[k])} |")
            L.append("")
            cur2 = tuple(2 for _ in names)
            base = next(r for r in rows if r["combo"] == cur2)
            # 方案二 加資金
            L += ["### 方案二 加資金（口數不變）", "",
                  "| 口數 | 算法 | 總體層要的資金（合併回撤 ÷20%） | 個別層要的資金加總 | 帳戶至少要 |", "|---|---|---|---|---|"]
            bases = [cur2] + ([tuple(0 if k == "S3_S" else 2 for k in names)] if "S3_S" in names else [])
            for bc in bases:
                br = next(r for r in rows if r["combo"] == bc)
                for m, need in (("A 從最高點", "need_a"), ("B 起始資金 30 日", "need_b")):
                    tot = -br[m[0].lower()] / LIMIT
                    L.append(f"| {'／'.join(map(str, bc))} | {m} | {fmt(tot)}（合併 {fmt(br[m[0].lower()])}） | {fmt(br[need])} | **{fmt(max(tot, br[need]))}** |")
            L.append("")
            # 方案一 減口數
            L += ["### 方案一 減口數（帳戶 150,000 不變）", ""]
            for m, need in (("A 從最高點", "need_a"), ("B 起始資金 30 日", "need_b")):
                key = m[0].lower()
                ok = [r for r in rows if -r[key] <= CAP * LIMIT and r[need] <= CAP]
                ok.sort(key=lambda r: -r["net"])
                L += [f"**{m}**：符合兩層的組合 {len(ok)} 個（共 {len(rows)} 個）。依全期淨利排序，前 5 名：", ""]
                L += ["| " + "／".join(names) + " 口數 | 合併回撤 | 占 15 萬 | 個別層要的資金 | 全期淨利 | 樣本外淨利（10/5 起） |", "|---|---|---|---|---|---|"]
                for r in ok[:5]:
                    L.append(f"| {'／'.join(map(str, r['combo']))} | {fmt(r[key])} | {-r[key] / CAP * 100:.1f}% | {fmt(r[need])} | {fmt(r['net'])} | {fmt(r['oos'])} |")
                if not ok:
                    L.append("| 沒有符合的組合 | | | | | |")
                L.append("")
            L += [f"對照：現行每支 2 口 → A {fmt(base['a'])}（{-base['a'] / CAP * 100:.1f}%）、B {fmt(base['b'])}（{-base['b'] / CAP * 100:.1f}%）、全期淨利 {fmt(base['net'])}、樣本外 {fmt(base['oos'])}", ""]
    Path(out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
