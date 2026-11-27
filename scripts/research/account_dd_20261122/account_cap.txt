"""帳戶同時持倉上限 4 口、6 口的效果（Willy 11/23「先算每個帳戶同時最多 4 口、6口的分別效果，然後作統計數據表格比較」）。推論。

規則（模擬假設，Willy 未定細節）：
  - 每個帳戶獨立計算口數。新進場時，帳上口數 ＋ 這筆口數 > 上限 → 這筆整筆不做（分批出場的各列一起不做）。
  - 同一分鐘有多支要進場：依策略順序（多方 L1、L3、L5；空方 L2、L4、L6、S3_S）先到先做。
  - 被跳過的那筆不影響該策略之後的交易（實盤上 MC 圖會以為有部位，要另外處理，見文件）。
口徑同 account_dd.py：微台每支 2 口，MC 口徑 ÷20，含滑價，不扣稅費；帳戶 150,000。

Usage:
  python -I -X utf8 scripts/research/account_dd_20261122/account_cap.py <TXF1 1 分鐘.txt> <out.md> <out.csv>
"""
import bisect
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import account_dd as A  # noqa: E402

CAP = A.CAP


def capped(bars, src, names, t0, cap):
    groups = []
    for pri, k in enumerate(names):
        g = {}
        for t in src[k]:
            if t["e"] < t0:
                continue
            g.setdefault((t["e"], t["ep"]), []).append(t)
        for (e, ep), rows in g.items():
            a = bars.fill_idx(e, ep, rows[0]["D"])
            groups.append((a, pri, k, rows))
    groups.sort(key=lambda x: (x[0], x[1]))
    pos = np.zeros(bars.n, dtype=np.int32)
    took, skipped = [], []
    for a, pri, k, rows in groups:
        q = int(round(sum(t["q"] for t in rows)))
        if cap is not None and pos[a] + q > cap:
            skipped.append((k, rows))
            continue
        for t in rows:
            z = bars.fill_idx(t["x"], t["xp"], t["D"], a)
            if z > a:
                pos[a:z] += int(round(t["q"]))
        took.append((k, rows))
    return took, skipped, pos


def stats(bars, took, skipped, pos, t0):
    ts = bars.ts
    i0 = bisect.bisect_left(ts, t0)
    icut = bisect.bisect_left(ts, A.OOS)
    tr = [t for _, rows in took for t in rows]
    lo, hi, cl, r = bars.curves(tr)
    mA, jA = A.mdd_peak(lo, hi, i0)
    mC = A.mdd_closed(r, i0)
    w30, a30, v30 = A.from_start(bars, lo, cl, i0, bars.n, 30)
    base = cl[icut - 1]
    oA, _ = A.mdd_peak(lo - base, hi - base, icut)
    net = float(cl[-1]); oos = float(cl[-1] - base)
    sk_net = sum(t["net"] for _, rows in skipped for t in rows)
    sk_oos = sum(t["net"] for _, rows in skipped for t in rows if t["e"] >= A.OOS)
    by = {}
    for k, rows in skipped:
        by[k] = by.get(k, 0) + 1
    wins = [sum(t["net"] for t in rows) for _, rows in took]
    gp = sum(w for w in wins if w > 0); gl = -sum(w for w in wins if w < 0)
    return dict(n=len(took), skip=len(skipped), by=by, net=net, oos=oos, A=mA, Aat=ts[jA], C=mC, B=w30,
                Bat=ts[a30], oA=oA, sk_net=sk_net, sk_oos=sk_oos, mx=int(pos[i0:].max()), pf=gp / gl if gl else float("inf"),
                p20=float((v30 < -30000).mean() * 100))


def fmt(v):
    return f"{v:,.0f}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    min_path, out_md, out_csv = sys.argv[1:4]
    S = {k: A.single(k)[0] for k in A.REPORTS}
    P = {k: A.portfolio(A.PF_SIG[k], 1) for k in A.PF_SIG}
    bars = A.Bars(min_path, dt.datetime(2017, 1, 1))
    cases = [
        ("多方 L1＋L3＋L5（單支報表，2025-08-18 起）", S, ["L1", "L3", "L5"], dt.datetime(2025, 8, 18)),
        ("多方 L1＋L3＋L5（L1、L5 用投組報表，2020-12-21 起，參考）", {**S, "L1": P["L1"], "L5": P["L5"]}, ["L1", "L3", "L5"], dt.datetime(2020, 12, 21)),
        ("空方 L2＋L4＋L6（現在，2020-02-26 起）", S, ["L2", "L4", "L6"], dt.datetime(2020, 2, 26)),
        ("空方 L2＋L4＋L6＋S3_S（2020-02-26 起）", S, ["L2", "L4", "L6", "S3_S"], dt.datetime(2020, 2, 26)),
    ]
    L = ["# 帳戶同時持倉上限 4 口／6 口的效果（2026-11-23，推論）", "",
         "> Willy 11/23：「先算每個帳戶同時最多 4 口、6口的分別效果，然後作統計數據表格比較」。",
         "> 規則：帳上口數＋新單口數 > 上限，新單整筆不做；同分鐘依策略順序。口徑：微台每支 2 口、MC 口徑 ÷20、帳戶 150,000、上限 20% ＝ 30,000。",
         "> A＝從最高點（含持倉）；B＝從起始資金，30 個交易日最差；樣本外＝2026-10-05 起。",
         "> 程式：`scripts/research/account_dd_20261122/account_cap.py`（附 .txt）；核對：「不限」那一列＝ `account_dd_20261122.md` 的同組合。", ""]
    rows_csv = []
    for title, src, names, t0 in cases:
        L += [f"## {title}", "",
              "| 上限 | 最多同時 | 做的筆數 | 跳過 | 淨利 | 樣本外淨利 | A 從最高點 | 占 15 萬 | A 樣本外 | 只算平倉 | B 30 日最差 | B 30 日虧 >20% 機率 | 淨利÷A | 獲利因子 | 跳過的那些筆合計 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for cap in (None, 6, 4):
            took, sk, pos = capped(bars, src, names, t0, cap)
            s = stats(bars, took, sk, pos, t0)
            lab = "不限" if cap is None else f"{cap} 口"
            byt = "、".join(f"{k} {v}" for k, v in s["by"].items()) or "—"
            L.append(f"| {lab} | {s['mx']} | {s['n']} | {s['skip']}（{byt}） | {fmt(s['net'])} | {fmt(s['oos'])} | {fmt(s['A'])}（{s['Aat']:%Y-%m-%d}） | {-s['A'] / CAP * 100:.1f}% | {fmt(s['oA'])} | {fmt(s['C'])} | {fmt(s['B'])}（{-s['B'] / CAP * 100:.1f}%） | {s['p20']:.1f}% | {s['net'] / -s['A']:.2f} | {s['pf']:.2f} | {fmt(s['sk_net'])}（樣本外 {fmt(s['sk_oos'])}） |")
            rows_csv.append(dict(case=title, cap=lab, max_lots=s["mx"], trades=s["n"], skipped=s["skip"], net=round(s["net"]),
                                 oos=round(s["oos"]), dd_peak=round(s["A"]), dd_peak_oos=round(s["oA"]), dd_closed=round(s["C"]),
                                 dd_start30=round(s["B"]), p_start30_gt20=round(s["p20"], 2), net_over_dd=round(s["net"] / -s["A"], 3),
                                 pf=round(s["pf"], 3), skipped_net=round(s["sk_net"]), skipped_oos=round(s["sk_oos"])))
        L.append("")
    Path(out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_csv[0]))
        w.writeheader(); w.writerows(rows_csv)
    print("\n".join(L))


if __name__ == "__main__":
    main()
