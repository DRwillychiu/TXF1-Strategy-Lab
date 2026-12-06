"""L7_ReboundLong｜停損研究開跑前：防線①（盤中 ATR 安全網）的壓力測試標準做不做得到（只算風險，不算任何候選的損益）。
協定第三節（12/4 草稿）：把 2018 年以來開到收跌幅最大的 5 根 60 分 K 放進持倉中，單筆最大虧損 ≤ 本金 10%；k＝1.5、2、2.5 都要符合。
這裡只回答：在不同 ATR 口徑下，安全網 k × ATR 換成「大台 2 口／本金 200 萬」是本金的幾 %。
  1. 5 根最大跌幅 60 分 K：在那根開盤進場，安全網＝進場價 − k × 當時 ATR%（或現在 ATR%），
     照 1 分 K 路徑找第一次碰到安全網的那分鐘，成交＝min(該分鐘開盤, 安全網) − 20 點；換算到現在指數。
  2. L7 實際 78 組進場當下（凍結 v0.0.11）：k × 訊號 ATR 是本金的幾 %（只看風險距離，不看損益）。
執行（在專案根目錄，約 10 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_stop_stress_feasibility.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：STRESS_FEASIBILITY 完成
輸出：docs/research/rebound_20261127/l7_stop/STRESS_FEASIBILITY_20261204.csv（印出摘要）
"""
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "l7_stop"
OUT.mkdir(parents=True, exist_ok=True)
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
PT, CAP, LOTS, SLIP_IN, SLIP_NET = 200, 2_000_000, 2, 5.0, 20.0
KS = (1.5, 2.0, 2.5)

df = pd.read_csv(RAW, skipinitialspace=True, usecols=range(9))
df.columns = [c.strip("<> ") for c in df.columns]
ud = pd.Index(df.Date.unique())
dmap = pd.Series(pd.to_datetime(ud, format="%Y/%m/%d"), index=ud)
MOD = (df.Time.str.slice(0, 2).astype(np.int64) * 60 + df.Time.str.slice(3, 5).astype(np.int64)).to_numpy()
TS = (df.Date.map(dmap) + pd.to_timedelta(MOD, unit="m")).to_numpy()
O, H, L, C = (df[c].to_numpy(float) for c in ("Open", "High", "Low", "Close"))
N = len(O)
TSI = TS.astype("datetime64[m]").astype(np.int64)
SESS = np.cumsum(np.diff(TSI, prepend=TSI[0]) > 60)
in_day = (MOD > 525) & (MOD <= 825)
el = np.where(in_day, MOD - 525, np.where(MOD > 900, MOD - 900, MOD + 1440 - 900))
key = SESS * 100 + (el - 1) // 60
st = np.flatnonzero(np.r_[True, np.diff(key) != 0])
en = np.r_[st[1:] - 1, N - 1]
bO, bH, bL, bC = O[st], np.maximum.reduceat(H, st), np.minimum.reduceat(L, st), C[en]
TR = np.r_[np.nan, np.maximum(bH[1:], bC[:-1]) - np.minimum(bL[1:], bC[:-1])]
ATR = pd.Series(TR).rolling(14).mean().to_numpy()          # 含該根
NOW_PX = float(C[-1])
ATR_NOW_PCT = float(ATR[-1] / bC[-1])                      # 最後一根已收盤 60 分 K 的 ATR14 ÷ 收盤
oc = 100 * (bO - bC) / bO
top = np.argsort(-np.nan_to_num(oc, nan=-1e9))[:5]


def cap_pct(pts_per_lot):
    return 100 * pts_per_lot * LOTS * PT / CAP


rows = []
for k_ in top:
    a, b = st[k_], en[k_]
    entry = bO[k_]
    atr_then = ATR[k_ - 1] / bC[k_ - 1]                    # 進場（該根開盤）前已知的 ATR%
    base = dict(K棒結束=str(pd.Timestamp(TS[b])), 開到收跌幅pct=oc[k_], 當時ATRpct=100 * atr_then, 現在ATRpct=100 * ATR_NOW_PCT,
                無安全網_本金pct=cap_pct((oc[k_] / 100) * NOW_PX + SLIP_IN + 5))
    for src, ap in (("當時ATR", atr_then), ("現在ATR", ATR_NOW_PCT)):
        for k in KS:
            net = np.floor(entry * (1 - k * ap))
            hit = np.flatnonzero(L[a + 1:b + 1] <= net)
            if len(hit):
                j = a + 1 + hit[0]
                loss = entry - (min(O[j], net) - SLIP_NET) + SLIP_IN
            else:
                loss = entry - bC[k_] + SLIP_IN + 5
            base[f"{src}_k{k}_本金pct"] = cap_pct(loss / entry * NOW_PX)
    rows.append(base)
S = pd.DataFrame(rows)

Q = pd.read_csv(DOC / "inst_review/L7_QA_trades.csv", parse_dates=["entry_time"])
ent = []
for per, g in (("2018–2025", Q[Q.年 <= 2025]), ("2026", Q[Q.年 == 2026])):
    d = dict(期間=per, 組數=len(g), ATR點中位數=float(g.ATR.median()))
    for k in KS:
        x = cap_pct(k * g.ATR + SLIP_IN + SLIP_NET)
        d[f"k{k}_本金pct_中位數"] = float(x.median())
        d[f"k{k}_本金pct_最大"] = float(x.max())
        d[f"k{k}_超過10pct組數"] = int((x > 10).sum())
    ent.append(d)
E = pd.DataFrame(ent)
S.to_csv(OUT / "STRESS_FEASIBILITY_20261204.csv", index=False, encoding="utf-8-sig")
E.to_csv(OUT / "STRESS_FEASIBILITY_ENTRIES_20261204.csv", index=False, encoding="utf-8-sig")
shutil.copyfile(__file__, str(__file__) + ".txt")
pd.set_option("display.width", 250)
print(f"現在指數 {NOW_PX:,.0f}；現在 60 分 ATR14＝{ATR[-1]:.0f} 點（{100 * ATR_NOW_PCT:.2f}%）")
print(S.round(2).T.to_string())
print(E.round(2).T.to_string())
print("STRESS_FEASIBILITY 完成")
