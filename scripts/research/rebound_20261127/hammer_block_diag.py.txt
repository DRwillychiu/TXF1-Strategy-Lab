"""診斷 Hammer_Long v0.0.2 只在 2025-26 有交易：重現它的 60 分 K 組法（連續 60 根 1 分 K，缺一分鐘就歸零），
和「依時鐘時段組 60 分 K」比較每年能組出幾根 60 分 K。只讀資料。
執行：python -I -X utf8 scripts/research/rebound_20261127/hammer_block_diag.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

df = pd.read_csv(Path(sys.argv[1]), skipinitialspace=True, usecols=[0, 1])
df.columns = ["d", "t"]
ts = pd.to_datetime(df.d + " " + df.t.str[:5], format="%Y/%m/%d %H:%M")
ts = ts[ts >= "2010-01-01"].reset_index(drop=True)
hhmm = (ts.dt.hour * 100 + ts.dt.minute).values
key = (ts.astype("int64") // 60_000_000_000).values
yr = ts.dt.year.values
day = (hhmm >= 846) & (hhmm <= 1345)
# v0.0.2 組法
gap = np.r_[False, np.diff(key) != 1]
send = (hhmm == 1345) | (hhmm == 500)
cnt, made = 0, np.zeros(len(key), bool)
for i in range(len(key)):
    if gap[i]:
        cnt = 0
    cnt += 1
    if cnt == 60:
        made[i] = True
        cnt = 0
    if send[i]:
        cnt = 0
# 時鐘時段組法：日盤 08:46 起每 60 分、夜盤 15:01 起每 60 分
mins = (hhmm // 100) * 60 + hhmm % 100
sidx = np.where(day, mins - 525, np.where(hhmm >= 1501, mins - 900, 540 + mins))
sess_start = np.r_[True, np.diff(key) > 60]
sess_id = np.cumsum(sess_start)
slot = (sidx - 1) // 60
bk = sess_id * 100 + slot
clock_blocks = pd.Series(yr).groupby(bk).first()
full = pd.Series(np.ones(len(bk))).groupby(bk).sum()
out = pd.DataFrame({
    "一分K列數": pd.Series(yr).value_counts().sort_index(),
    "缺分鐘次數": pd.Series(yr[gap & ~sess_start]).value_counts().sort_index(),
    "v002組出60分K": pd.Series(yr[made]).value_counts().sort_index(),
    "時鐘時段60分K": clock_blocks.value_counts().sort_index(),
    "其中60分鐘齊全": clock_blocks[full.values == 60].value_counts().sort_index(),
}).fillna(0).astype(int)
out["v002組出比例"] = (out["v002組出60分K"] / out["時鐘時段60分K"]).round(3)
print(out.to_string())
