"""檢查 range_long.py 的出場模擬有沒有偏差：隨便進場、對稱停利停損（±W），勝率應接近 50%、期望值接近「漂移 − 成本」。
也量跳空停損（開盤價低於停損）造成的額外損失、以及近月換約日的跳動。
Usage: python -X utf8 scripts/research/range_long_20261126/sanity_baseline.py
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import range_long as R  # noqa: E402  （會先跑完主程式；只為了重用資料與 first_exit）

rng = np.random.default_rng(7)
lo = int(np.searchsorted(R.TS, R.START))
for W, tmax in ((100, 3 * 1440), (300, 14 * 1440), (600, 14 * 1440)):
    res, gap = [], []
    for i in rng.integers(lo, len(R.TS) - 30000, 4000):
        e = float(R.C[i])
        x, k, why = R.first_exit(int(i), e, e + W, e - W, tmax)
        res.append((x - e, why))
        if why == "sl":
            gap.append((e - W) - x)
    pnl = np.array([r[0] for r in res])
    print(f"W=L={W}：勝率(碰停利) {np.mean([r[1] == 'tp' for r in res]):.1%}，停損 {np.mean([r[1] == 'sl' for r in res]):.1%}，"
          f"時間 {np.mean([r[1] == 'time' for r in res]):.1%}，每筆平均 {pnl.mean():+.1f} 點（未扣成本），停損時跳空多賠平均 {np.mean(gap):.1f} 點")
# 1 分 K 之間最大的跳動
d = np.diff(R.C)
big = np.argsort(np.abs(d))[-8:]
for j in big:
    print("大跳動", str(R.EPOCH + np.timedelta64(int(R.TS[j]), "m")), "→", str(R.EPOCH + np.timedelta64(int(R.TS[j + 1]), "m")), f"{d[j]:+.0f}")
