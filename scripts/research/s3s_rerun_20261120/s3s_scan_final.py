"""S3_S 進場掃描候選的最終判定（標準：docs/ops/S3S_rerun_20261120/MC_scan_sheet_S3S_entry_20261121.md「最終判定」6 條，看結果前寫死）。
Usage: python -I -X utf8 scripts/research/s3s_rerun_20261120/s3s_scan_final.py <v1.9.7 報表.xls> <候選報表.xls> <六支投組報表.xls> <S3_S 候選 trades 輸出.csv> [組合比門檻，預設 13.33]
口徑：微台 2 口（MC 大台 2 口 ÷20）。MC 數字是實證；逐年、增減筆的拆解是計算。
"""
import collections
import csv
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from s3s_eval import tr_of, daily_of, portfolio_daily, curve  # noqa: E402

CUT = dt.datetime(2026, 7, 26)


def stats(T):
    eq = pk = mdd = 0.0
    for t in sorted(T, key=lambda t: t["x"]):
        eq += t["net"]; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    return dict(n=len(T), net=eq, mdd=mdd, worst=min(t["net"] for t in T),
                a=sum(t["net"] for t in T if t["e"] < CUT), b=sum(t["net"] for t in T if t["e"] >= CUT),
                y22=sum(t["net"] for t in T if t["e"].year == 2022))


def port_ratio(S, P):
    end = max(P)
    comb = dict(P)
    for k, v in daily_of(S).items():
        if k <= end:
            comb[k] = comb.get(k, 0.0) + v
    n, m = curve(comb)
    return n, m, n / m


def main():
    bp, cp, pp, out_csv = sys.argv[1:5]
    thr = float(sys.argv[5]) if len(sys.argv) > 5 else 13.33
    B, C = tr_of(bp), tr_of(cp)
    P = portfolio_daily(pp)
    sb, sc = stats(B), stats(C)
    nb, mb, rb = port_ratio(B, P)
    nc, mc, rc = port_ratio(C, P)
    print("| 項目 | 基準 | 候選 |\n|---|---|---|")
    for k, lab in (("n", "筆數"), ("net", "淨利"), ("mdd", "最深回落（平倉）"), ("worst", "單筆最大虧"),
                   ("a", "優化期（至 7/25）"), ("b", "樣本外（7/26 起）"), ("y22", "2022")):
        print(f"| {lab} | {sb[k]:,.0f} | {sc[k]:,.0f} |")
    print(f"| 七支組合 淨利／最深回落 | {nb:,.0f}／{mb:,.0f} | {nc:,.0f}／{mc:,.0f} |")
    print(f"| 七支組合 淨利÷最深回落 | {rb:.2f} | {rc:.2f} |")
    c = [("1 淨利 ≥ 基準 × 1.10", sc["net"] >= 1.10 * sb["net"]),
         ("2 最深回落 ≤ 基準", sc["mdd"] <= sb["mdd"]),
         ("3 單筆最大虧不比基準差", sc["worst"] >= sb["worst"]),
         ("4a 優化期 ≥ 基準", sc["a"] >= sb["a"]),
         ("4b 樣本外 ≥ 基準 × 0.9", sc["b"] >= 0.9 * sb["b"]),
         ("5 2022 ≥ 基準 − 2,000", sc["y22"] >= sb["y22"] - 2000),
         (f"6 組合淨利÷最深回落 ≥ {thr:.2f}", rc >= thr)]
    print("\n| 條件 | 判定 |\n|---|---|")
    for lab, ok in c:
        print(f"| {lab} | {'✓' if ok else '✗'} |")
    print(f"\n全部通過：{all(ok for _, ok in c)}")

    # 逐年
    yb, yc = collections.defaultdict(float), collections.defaultdict(float)
    nb_, nc_ = collections.Counter(), collections.Counter()
    for t in B: yb[t["e"].year] += t["net"]; nb_[t["e"].year] += 1
    for t in C: yc[t["e"].year] += t["net"]; nc_[t["e"].year] += 1
    print("\n| 年 | 基準 筆／淨利 | 候選 筆／淨利 | 差 |\n|---|---|---|---|")
    for y in sorted(set(yb) | set(yc)):
        print(f"| {y} | {nb_[y]}／{yb[y]:,.0f} | {nc_[y]}／{yc[y]:,.0f} | {yc[y] - yb[y]:+,.0f} |")

    # 增減筆（以進場時間＋進場價比）
    key = lambda t: (t["entry_dt"], t["entry_px"])
    kb, kc = {key(t): t for t in B}, {key(t): t for t in C}
    same = [k for k in kc if k in kb]
    chg = [k for k in same if (kb[k]["exit_dt"], kb[k]["exit_px"]) != (kc[k]["exit_dt"], kc[k]["exit_px"])]
    add = sorted(k for k in kc if k not in kb)
    gone = sorted(k for k in kb if k not in kc)
    print(f"\n相同進場 {len(same)} 筆（其中出場不同 {len(chg)} 筆，差 {sum(kc[k]['net'] - kb[k]['net'] for k in chg):+,.0f}）；"
          f"新增 {len(add)} 筆合計 {sum(kc[k]['net'] for k in add):+,.0f}；消失 {len(gone)} 筆合計 {sum(kb[k]['net'] for k in gone):+,.0f}")
    print("\n新增：")
    for k in add:
        t = kc[k]; print(f"  {t['entry_dt']} {t['entry_label']} → {t['exit_dt']} {t['exit_label']} {t['net']:+,.0f}")
    print("消失：")
    for k in gone:
        t = kb[k]; print(f"  {t['entry_dt']} {t['entry_label']} → {t['exit_dt']} {t['exit_label']} {t['net']:+,.0f}")
    print("出場不同：")
    for k in chg:
        print(f"  {k[0]}：{kb[k]['exit_dt']} {kb[k]['exit_label']} {kb[k]['net']:+,.0f} → {kc[k]['exit_dt']} {kc[k]['exit_label']} {kc[k]['net']:+,.0f}")

    # 給 margin_overlap.py 用的逐筆 CSV（欄位同 extract_mc_trades 輸出）
    f = ["no", "entry_dt", "entry_label", "entry_px", "exit_dt", "exit_label", "exit_px", "qty", "net_ntd"]
    with open(out_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=f, extrasaction="ignore"); w.writeheader(); w.writerows(C)


if __name__ == "__main__":
    main()
