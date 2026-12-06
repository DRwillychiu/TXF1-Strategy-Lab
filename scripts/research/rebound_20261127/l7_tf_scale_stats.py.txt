"""L7 換週期的尺度與成本（Willy 12/5「每個操作週期絕對也會有對應的搶反彈策略…進出場參數絕對也必須要跟著調整」）。
只做描述統計，不是策略試驗：從 1 分 K 組 15／30／60 分 K（盤別開盤起算，和引擎同切法），算每根 K 的振幅與報酬波動，
以及 v0.0.12 的 0.3% 門檻、每口來回 10 點成本，在各週期等於幾根「正常 K 棒」。
執行（任何資料夾都可以，約 30 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_tf_scale_stats.py"
預期最後一行：L7_TF_SCALE 完成
輸出：docs/research/rebound_20261127/l7_tf/TF_SCALE_STATS.csv
"""
import hashlib
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
assert hashlib.sha256(RAW.read_bytes()).hexdigest().startswith("a98f8d44"), "資料不是 v0.0.12 凍結那一份"
d = pd.read_csv(RAW, skipinitialspace=True, usecols=[0, 1, 2, 3, 4, 5])
d.columns = [c.strip("<>") for c in d.columns]
ts = pd.to_datetime(d.Date + " " + d.Time.str[:5], format="%Y/%m/%d %H:%M")
mod = ts.dt.hour * 60 + ts.dt.minute
day = (mod > 525) & (mod <= 825)
el = np.where(day, mod - 525, (mod - 900) % 1440)
sess = (ts.diff().dt.total_seconds().fillna(1e9) > 3600).cumsum()
rows = []
for tf in (15, 30, 60):
    key = sess.to_numpy() * 1000 + (el - 1) // tf
    g = pd.DataFrame({"k": key, "t": ts, "o": d.Open, "h": d.High, "l": d.Low, "c": d.Close}).groupby("k", sort=False)
    b = pd.DataFrame({"t": g.t.last(), "o": g.o.first(), "h": g.h.max(), "l": g.l.min(), "c": g.c.last()})
    b["rng"] = b.h - b.l
    b["rng_pct"] = 100 * b.rng / b.c
    b["ret_pct"] = 100 * b.c.pct_change()
    for pname, m in (("2025–2026", b.t >= "2025-01-01"), ("2018–2024", b.t < "2025-01-01")):
        x = b[m]
        rows.append(dict(tf=tf, period=pname, bars=len(x), rng_pts_med=x.rng.median(), rng_pct_med=x.rng_pct.median(),
                         ret_sd_pct=x.ret_pct.std(), wick03_in_bars=0.3 / x.rng_pct.median(),
                         cost10_share_pct=100 * 10 / x.rng.median()))
S = pd.DataFrame(rows)
for pname in ("2025–2026", "2018–2024"):
    s60 = S[(S.period == pname) & (S.tf == 60)].iloc[0]
    S.loc[S.period == pname, "rng_vs60"] = S[S.period == pname].rng_pct_med / s60.rng_pct_med
    S.loc[S.period == pname, "sd_vs60"] = S[S.period == pname].ret_sd_pct / s60.ret_sd_pct
S["sqrt_rule"] = np.sqrt(S.tf / 60)
S.to_csv(DOC / "l7_tf/TF_SCALE_STATS.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 250)
print(S.round(3).to_string(index=False))
shutil.copyfile(__file__, str(__file__) + ".txt")
print("L7_TF_SCALE 完成")
