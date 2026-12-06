"""考題草稿用的樣本內粗估：45K、多頭（前一交易日）、第 2 段以後的反彈確認（sequence.py triggers_45.csv）。
粗估口徑（考題程式會用 1 分 K 重算）：進場＝確認那分鐘收盤＋5 點滑價；成功＝+D1/2 限價（0 滑價）；
失敗＝跌破低點停損（距離＋5 點滑價）；逾時（none）不計入粗估、另列筆數。成本＝TMF 手續費＋稅（cost_pts − 10）。
執行：python -I -X utf8 scripts/research/rebound_20261127/exam45_prep.py docs/research/rebound_20261127
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step4_backtest import cost_pts  # noqa: E402

base = Path(sys.argv[1])
t = pd.read_csv(base / "seq_out" / "triggers_45.csv", encoding="utf-8-sig")
c = t[(t.regime == "多頭") & (t.legs >= 2)].copy()
c["p0"] = c.dist_low_pts / (c.dist_low_pts + c.D1_pts / 2)
c["per"] = np.where(c.year <= 2024, "2018–24", "2025–26")
SL = 5
fee = cost_pts("TMF", 20000, 20000) - 10
c["pnl"] = np.where(c.result == "success", c.D1_pts / 2 - SL, np.where(c.result == "fail", -(c.dist_low_pts + 2 * SL), np.nan)) - fee
for g, d in list(c.groupby("per")) + [("全部", c)]:
    r = d[d.result != "none"]
    print(g, "筆數", len(d), "逾時", int((d.result == "none").sum()), "成功率", round((r.result == "success").mean(), 3), "基準", round(r.p0.mean(), 3),
          "多出", round(((r.result == "success").mean() - r.p0.mean()) * 100, 1), "粗估每筆", round(r.pnl.mean(), 1), "t", round(r.pnl.mean() / r.pnl.std() * np.sqrt(len(r)), 2),
          "最大虧", round(r.pnl.min(), 1), "D1中位", round(d.D1_pts.median(), 1), "距離中位", round(d.dist_low_pts.median(), 1), "每年", round(len(d) / d.year.nunique(), 1))
print("手續費＋稅（點）", round(fee, 2))
