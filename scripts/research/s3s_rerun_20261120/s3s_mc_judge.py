"""用 MC 報表（不是 Python 重播）重算 S3_S 出場優化的通過條件。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_mc_judge.py <現行 MC 報表.xls> <新版 MC 報表.xls>
條件：docs/ops/S3S_rerun_20261120/S3S_exit_opt_criteria_20261121.md（條件 2 已依 Willy 11/21 改為「不比現行差」）
"""
import datetime as dt, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402
CUT = dt.datetime(2026, 7, 26)
def stats(p):
    T = trades(load(p)); eq = pk = mdd = 0.0
    for t in sorted(T, key=lambda t: t["exit_dt"]):
        eq += t["net_ntd"] / 20; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    e = lambda t: dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M")
    return dict(n=len(T), net=eq, mdd=mdd, worst=min(t["net_ntd"] for t in T) / 20,
                a=sum(t["net_ntd"] for t in T if e(t) < CUT) / 20, b=sum(t["net_ntd"] for t in T if e(t) >= CUT) / 20,
                y22=sum(t["net_ntd"] for t in T if e(t).year == 2022) / 20)
B, N = stats(sys.argv[1]), stats(sys.argv[2])
c = [("1 淨利 ≥ 現行", N["net"] >= B["net"]), ("2 單筆最大虧不比現行差", N["worst"] >= B["worst"]), ("3 最深回落 ≤ 現行", N["mdd"] <= B["mdd"]),
     ("4a 優化期 ≥ 現行 × 0.9", N["a"] >= 0.9 * B["a"]), ("4b 樣本外 ≥ 現行 × 0.9", N["b"] >= 0.9 * B["b"]), ("6 2022 ≥ 現行 − 2,000", N["y22"] >= B["y22"] - 2000)]
print("| 項目 | 現行 v1.9.6 | v1.9.7（停損上限 1.5%） |\n|---|---|---|")
for k, lab in (("n", "筆數"), ("net", "淨利"), ("mdd", "最深回落"), ("worst", "單筆最大虧"), ("a", "優化期（至 7/25）"), ("b", "樣本外（7/26 起）"), ("y22", "2022")):
    print(f"| {lab} | {B[k]:,.0f} | {N[k]:,.0f} |")
print("\n| 條件 | 判定 |\n|---|---|")
for lab, ok in c: print(f"| {lab} | {'✓' if ok else '✗'} |")
print(f"\n全部通過：{all(ok for _, ok in c)}（條件 5 高原由 Python 重播判定：1.25～2.0 淨利都 ≥ 現行）")
