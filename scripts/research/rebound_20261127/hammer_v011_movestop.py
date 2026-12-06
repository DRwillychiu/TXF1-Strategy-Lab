"""Hammer_Long v0.0.11：拿掉「第 2 根移動停損」（MoveBar 2 → 9999）會不會讓虧損放大？
比較 v0.0.11（不用移動停損）和「v0.0.11 但保留移動停損」（12/3 逐步表第 6 步），2018-2026 全部資料逐筆看。
執行（在專案根目錄，約 30 秒；需先跑過 hammer_v011_daysteps.py）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_movestop.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：MOVESTOP 完成：自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V011_MOVESTOP_20261203.md、.csv
定義：
- 移動停損「啟動」＝持倉第 2 根 60 分 K 盤中最低 ≤ 停損價、收盤 > 停損價（程式 MoveBar 條件）；
  啟動後停損改成「第 2 根最低 − 3 點」，而且變成盤中碰到就出的停損單。
- 最大浮動虧損（每口）＝進場到出場之間 1 分 K 最低價 − 進場價。
- 收盤停損的超跌＝停損價 − 實際出場價（每口），代表「只看 60 分收盤」多賠的部分。
口徑：2 口加總、扣滑價每口每邊 5 點、單位點。
"""
import math
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]
WARM = pd.Timestamp("2020-01-30 16:01")


def load(tag):
    t = pd.read_csv(DOC / f"hammer_v011/days/{tag}/trades.csv", parse_dates=["entry_time", "exit_time"])
    return t[t.entry_time != WARM].sort_values("entry_time").reset_index(drop=True)


A = load("step6")      # 保留移動停損（MoveBar 2）
B = load("step7")      # v0.0.11（MoveBar 9999）

df = pd.read_csv(DATA, skipinitialspace=True)
df.columns = [c.strip("<>") for c in df.columns]
df.index = pd.to_datetime(df.Date + " " + df.Time.str[:5], format="%Y/%m/%d %H:%M")
df = df[["Open", "High", "Low", "Close"]].astype(float)


def bar_end(ts):
    """這一分鐘屬於哪一根 60 分 K（MC 時段範本：日盤 09:45…13:45、夜盤整點）的收盤時間。"""
    m = ts.hour * 60 + ts.minute
    if 526 <= m <= 825:                               # 08:46–13:45
        return ts.normalize() + pd.Timedelta(minutes=min(585 + 60 * math.ceil((m - 585) / 60), 825))
    if m % 60 == 0:
        return ts
    return ts.floor("h") + pd.Timedelta(hours=1)


rows = []
for t in B.itertuples():
    b1 = bar_end(t.entry_time)
    b2 = b1 + pd.Timedelta(hours=1)
    seg = df.loc[t.entry_time:t.exit_time]
    mae = seg.Low.min() - t.entry
    armed = False
    if t.exit_time > b2 + pd.Timedelta(minutes=1):
        w = df.loc[b1 + pd.Timedelta(minutes=1):b2]
        if len(w):
            armed = bool(w.Low.min() <= t.stop and w.Close.iloc[-1] > t.stop)
    rows.append(dict(entry_time=t.entry_time, armed=armed, mae_per_lot=mae, net_v011=t.net_pts, exits_v011=t.exits))
R = pd.DataFrame(rows)
R = R.merge(A[["entry_time", "net_pts", "exits"]].rename(columns={"net_pts": "net_keep", "exits": "exits_keep"}),
            on="entry_time", how="outer")
diff = R[(R.net_v011 != R.net_keep) | (R.exits_v011 != R.exits_keep)]


def mae_of(t):
    out = []
    for r in t.itertuples():
        out.append(df.loc[r.entry_time:r.exit_time].Low.min() - r.entry)
    return pd.Series(out)


maeA, maeB = mae_of(A), mae_of(B)

# 收盤停損的超跌（全部 2 口都在收盤停損出場的組）
cs = B[B.exits == "HM_CloseStopx2"].copy()
cs["exit_px"] = cs.entry + cs.gross_pts / 2
cs["overshoot"] = cs.stop - cs.exit_px

fmt = lambda v: f"{v:,.0f}".replace("-", "−")
lines = ["# Hammer_Long v0.0.11｜拿掉第 2 根移動停損，會不會讓虧損放大（2026-12-03）", "",
         "比較：v0.0.11（不用移動停損）對「v0.0.11 但保留移動停損」，2018-01 到 2026-12-03 全部資料，2 口加總、扣滑價、單位點。", "",
         "## 一、歷史上影響了幾筆", "",
         f"- v0.0.11 共 {len(B)} 組（2018 起）；移動停損會啟動的只有 {int(R.armed.sum())} 組（第 2 根盤中破停損、收盤又收回）。",
         f"- 兩個版本結果不同的組：{len(diff)} 組。", "",
         "| 進場時間 | 保留移動停損：出場 | 點數 | v0.0.11：出場 | 點數 | 差 |", "|---|---|---|---|---|---|"]
for r in diff.itertuples():
    lines.append(f"| {r.entry_time:%Y-%m-%d %H:%M} | {r.exits_keep} | {fmt(r.net_keep)} | {r.exits_v011} | {fmt(r.net_v011)} | "
                 f"{fmt(r.net_v011 - r.net_keep)} |")
lines += ["", "移動停損有啟動的組（v0.0.11 的結果）：", "",
          "| 進場時間 | v0.0.11 出場 | 點數 | 保留移動停損時點數 | 每口最大浮動虧損 |", "|---|---|---|---|---|"]
for r in R[R.armed].itertuples():
    lines.append(f"| {r.entry_time:%Y-%m-%d %H:%M} | {r.exits_v011} | {fmt(r.net_v011)} | {fmt(r.net_keep)} | {fmt(r.mae_per_lot)} |")
lines += ["", "## 二、虧損有沒有放大", "",
          "| 指標 | 保留移動停損 | v0.0.11（拿掉） |", "|---|---|---|",
          f"| 合計點數（2018 起） | {fmt(A.net_pts.sum())} | {fmt(B.net_pts.sum())} |",
          f"| 最大一筆虧損 | {fmt(A.net_pts.min())} | {fmt(B.net_pts.min())} |",
          f"| 虧損組數 | {int((A.net_pts <= 0).sum())} | {int((B.net_pts <= 0).sum())} |",
          f"| 虧損組合計 | {fmt(A.net_pts[A.net_pts <= 0].sum())} | {fmt(B.net_pts[B.net_pts <= 0].sum())} |",
          f"| 每口最大浮動虧損（最差一組） | {fmt(maeA.min())} | {fmt(maeB.min())} |",
          f"| 每口最大浮動虧損 ≤ −300 點的組數 | {int((maeA <= -300).sum())} | {int((maeB <= -300).sum())} |",
          "", "## 三、真正的虧損放大來源：停損只看 60 分收盤（兩個版本都一樣）", "",
          f"- 收盤停損全出的 {len(cs)} 組：每口實際出場價比停損價多跌 中位數 {fmt(cs.overshoot.median())} 點、最多 {fmt(cs.overshoot.max())} 點。",
          f"- 最多那一組：{cs.loc[cs.overshoot.idxmax(), 'entry_time']:%Y-%m-%d %H:%M}，停損 {fmt(cs.loc[cs.overshoot.idxmax(), 'stop'])}、"
          f"出場 {fmt(cs.loc[cs.overshoot.idxmax(), 'exit_px'])}、這組 {fmt(cs.loc[cs.overshoot.idxmax(), 'net_pts'])} 點。", ""]
(DOC / "HAMMER_V011_MOVESTOP_20261203.md").write_text("\n".join(lines), encoding="utf-8")
R.to_csv(DOC / "HAMMER_V011_MOVESTOP_20261203.csv", index=False, encoding="utf-8-sig")
print("\n".join(lines))
checks = [len(B) == len(A), round(B[B.entry_time >= "2020-01-01"].net_pts.sum()) == 9850,
          round(A[A.entry_time >= "2020-01-01"].net_pts.sum()) == 9591]
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks), f"自我檢查失敗：{checks}"
print("MOVESTOP 完成：自我檢查全部通過")
