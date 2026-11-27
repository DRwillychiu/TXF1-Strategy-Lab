"""S7 walk-forward 樣本外交易 vs L1–L6（MC 11/22 報表逐筆）：日損益相關性、急跌段覆蓋。推論。

急跌日（看結果前寫死）：日 K 收盤 3 日跌幅 ≤ −3%；急跌段 ＝ 急跌日起 5 個交易日。
S7 金額 ×2（大台 2 口，對齊 MC 口徑）；L1–L6 用報表 net_ntd（MC 口徑大台 2 口，含 MC 滑價）。

Usage:
  python -I -X utf8 scripts/research/s7_rebound_20261123/s7_vs_live.py "<TXF1 1 分鐘.txt>" docs/research/S7_rebound_20261123
"""
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.quotes.fast import load_minutes  # noqa: E402

FIX = ROOT / "tests/fixtures"
FILES = {"L1": "mc_L1_v110_20261122_trades.csv", "L2": "mc_L2_v110_20261122_trades.csv",
         "L3": "mc_L3_v110_20261122_trades.csv", "L4": "mc_L4_v110_20261122_trades.csv",
         "L5": "mc_L5_v110_20261122_trades.csv", "L6": "mc_L6_v100_20261122_trades.csv"}


def tday(s):
    """交易日：15:00 之後算下一天。"""
    d = np.datetime64(s[:10], "D")
    return d + 1 if s[11:16] >= "15:00" else d


def main(src, outdir):
    m = load_minutes(src)
    d = m.daily("mc")
    dd = (d.ts // 1440).astype("datetime64[D]")
    days = list(dd)
    idx = {x: i for i, x in enumerate(days)}
    ret3 = np.r_[[np.nan] * 3, d.c[3:] / d.c[:-3] - 1]
    crash = np.zeros(len(days), bool)
    for i in np.flatnonzero(ret3 <= -0.03):
        crash[i:i + 5] = True
    pnl = {}
    for k, f in FILES.items():
        v = np.zeros(len(days))
        first = None
        for r in csv.DictReader(open(FIX / f, encoding="utf-8")):
            t = tday(r["exit_dt"])
            first = first or tday(r["entry_dt"])
            if t in idx:
                v[idx[t]] += float(r["net_ntd"])
        pnl[k] = (v, idx.get(first, 0))
    v = np.zeros(len(days))
    first = None
    for r in csv.DictReader(open(Path(outdir) / "s7_wf_trades.csv", encoding="utf-8")):
        t = np.datetime64(r["exit"][:10], "D")
        first = first or idx.get(np.datetime64(r["entry"][:10], "D"))
        if t in idx:
            v[idx[t]] += 2 * float(r["net_ntd_1lot"])
    s7 = v
    L = ["| 對象 | 共同期間起 | 日損益相關係數 | 急跌段內 S7 淨利 | 急跌段內 對象淨利 | 急跌段外 S7 淨利 |", "|---|---|---|---|---|---|"]
    combos = {**{k: pnl[k] for k in FILES},
              "多方 L1+L3+L5": (pnl["L1"][0] + pnl["L3"][0] + pnl["L5"][0], pnl["L3"][1]),
              "L3": pnl["L3"]}
    for k, (vv, st) in combos.items():
        sl = slice(max(st, first), None)
        a, b, cr = s7[sl], vv[sl], crash[sl]
        both = (a != 0) | (b != 0)
        cor = np.corrcoef(a[both], b[both])[0, 1] if both.sum() > 2 else float("nan")
        L.append(f"| {k} | {days[sl.start]} | {cor:.3f} | {a[cr].sum():,.0f} | {b[cr].sum():,.0f} | {a[~cr].sum():,.0f} |")
    L.append(f"\n急跌段天數（2015 起）：{int(crash[first:].sum())}")
    out = "\n".join(L)
    (Path(outdir) / "s7_vs_live.md").write_text(out, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
