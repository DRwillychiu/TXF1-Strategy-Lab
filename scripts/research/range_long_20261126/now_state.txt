"""最新資料（合併檔最後一根）下，L3 的三個門口大約在哪：日線（收盤 > MA20 或 > MA60）、60 分趨勢（收盤 > MA12）、60 分 16 根箱子。
近似檢查，不是 L3 引擎本身（L3 的箱子要「收縮成立」才算，正式以 MC 圖為準）。
Usage: python -X utf8 scripts/research/range_long_20261126/now_state.py
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.quotes import fast  # noqa: E402

M = fast.load_minutes(ROOT / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt")
EP = np.datetime64("1970-01-01T00:00")
f = lambda t: str(EP + np.timedelta64(int(t), "m")).replace("T", " ")
D = M.daily("last")
H60 = M.bars(60)
print("資料最後一分鐘：", f(M.ts[-1]), "收盤", M.c[-1])
c = D.c
print(f"日線最後一根 {f(D.ts[-1])} 收 {c[-1]:.0f}｜MA20 {c[-20:].mean():.0f}｜MA60 {c[-60:].mean():.0f}｜"
      f"日線門口（> MA20 或 > MA60）：{'開' if (c[-1] > c[-20:].mean() or c[-1] > c[-60:].mean()) else '關'}")
hc = H60.c
print(f"60 分最後一根 {f(H60.ts[-1])} 收 {hc[-1]:.0f}｜MA12 {hc[-12:].mean():.0f}｜60 分趨勢門口：{'開' if hc[-1] > hc[-12:].mean() else '關'}")
top, btm = H60.h[-16:].max(), H60.l[-16:].min()
print(f"最近 16 根 60 分 K：高 {top:.0f}、低 {btm:.0f}、寬 {top - btm:.0f} 點；收盤在箱內位置 {(hc[-1] - btm) / (top - btm):.0%}")
