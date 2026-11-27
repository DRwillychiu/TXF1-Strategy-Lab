"""L5 降為模擬後的資金需求：各組合「每支 1 口微台」的歷史最大回撤（1 分 K 逐分鐘計），
口數規則 n = floor(資金 × 20% ÷ 2 ÷ 回撤1口) → 每支 2 口需要 20 × 回撤1口。
Usage: python -X utf8 scripts/research/l5_opt_20261126/funding_no_l5.py
"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alloc_20261126"))
import alloc_rows as R  # noqa: E402

def dd_1lot(names):
    realized = np.zeros(R.N); openp = np.zeros(R.N)
    for r in R.ROWS:
        if r["st"] not in names:
            continue
        amt = r["net"] / 40.0                       # 大台 2 口 → 微台 1 口
        realized[r["e"]] += amt
        if r["e"] > r["s"]:
            openp[r["s"]:r["e"]] += r["dir"] * (R.C[r["s"]:r["e"]] - r["px"]) * 10.0 * (r["q"] / 2.0)
    eq = np.cumsum(realized) + openp
    pk = np.maximum.accumulate(np.maximum(eq, 0.0))
    k = int(np.argmax(pk - eq)); dd = float((pk - eq)[k])
    return dd, str(R.TS[k].astype("datetime64[m]")).replace("T", " ")

SETS = {
    "七支（含 L5、S3_S，舊口徑）": ["L1", "L3", "L5", "L2", "L4", "L6", "S3_S"],
    "六支上架（含 L5，舊口徑）": ["L1", "L3", "L5", "L2", "L4", "L6"],
    "五支上架（L5 降模擬）": ["L1", "L3", "L2", "L4", "L6"],
    "五支＋S3_S": ["L1", "L3", "L2", "L4", "L6", "S3_S"],
    "多方帳戶 L1+L3": ["L1", "L3"],
    "空方帳戶 L2+L4+L6": ["L2", "L4", "L6"],
    "空方帳戶＋S3_S": ["L2", "L4", "L6", "S3_S"],
}
CUR = 300_000
res = {}
for k, v in SETS.items():
    dd, t = dd_1lot(v)
    need = 20 * dd
    res[k] = (dd, need)
    print(f"{k:22s} 1口回撤 {dd:>10,.0f}（谷底 {t}）  每支2口需要 {need:>11,.0f}  現有30萬再補 {max(need-CUR,0):>11,.0f}  2口時歷史回撤/30萬 {2*dd/CUR:6.1%}")
five = res["五支上架（L5 降模擬）"]; lo = res["多方帳戶 L1+L3"]; sh = res["空方帳戶 L2+L4+L6"]
share = lo[0] / (lo[0] + sh[0])
print(f"\n五支共用額度按各自回撤比例拆：多方 {five[1]*share:,.0f}／空方 {five[1]*(1-share):,.0f}（多方比重 {share:.1%}）")
print(f"兩帳戶各自獨立：多方 {lo[1]:,.0f}＋空方 {sh[1]:,.0f}＝{lo[1]+sh[1]:,.0f}")
