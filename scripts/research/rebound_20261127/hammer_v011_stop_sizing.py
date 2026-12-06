"""Hammer_Long v0.0.11｜停損問題有多大（只量化，不設計、不最佳化、不改參數）
專案規則：規則改動前，先用全歷史量化問題大小（最大浮盈／浮虧、實拿比例、回吐、逐年、依波動分段），再設計。
量四件事（凍結的 78 組逐筆，原始 1 分 K 重播；單位都換成 ATR＝進場前 60 分 K 14 根平均真實區間）：
  1. 最大不利變動（MAE）：賺錢的單和賠錢的單，持倉中最多被套多深。
  2. 收盤停損的超跌：只在 60 分 K 收盤檢查停損，實際出場價比停損線多賠多少。
  3. 賺錢中的回吐：浮盈曾到 ≥ 1 ATR、最後卻賠錢的單有幾組；最賺的 5 組實拿浮盈的幾成（右尾）。
  4. 時間：進場 1／2／3 小時後還在成本下的單，最後結果如何。
執行（在專案根目錄，約 20 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_stop_sizing.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：STOP_SIZING 完成：自我檢查通過
輸出：docs/research/rebound_20261127/HAMMER_V011_STOP_SIZING_20261204.md、inst_review/STOP_SIZING_trades.csv
口徑：每口點數（2 口合計另註）；扣滑價後的淨點；Python＝推論。
"""
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
WARM = pd.Timestamp("2020-01-30 16:01")

T = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time", "exit_time"])
LG = pd.read_csv(DOC / "hammer_v011/fix/final/exit_legs.csv", parse_dates=["entry_time", "time"])
chk72 = T[(T.entry_time.dt.year >= 2020) & (T.entry_time != WARM)]
assert len(T) == 78 and len(chk72) == 72 and chk72.net_pts.sum() == 9850, "凍結逐筆不是 78 組／72 組 9,850 點"

raw = pd.read_csv(sys.argv[1], skipinitialspace=True, header=0, usecols=range(6), names=["d", "t", "o", "h", "l", "c"])
ts = pd.to_datetime(raw.d + " " + raw.t.str[:8], format="%Y/%m/%d %H:%M:%S")
o, h, l, c = (raw[k].to_numpy(float) for k in "ohlc")
tsv = ts.to_numpy()

# 60 分 K 與 ATR14（日盤 :45 收、夜盤整點收）
hm = ts.dt.hour * 100 + ts.dt.minute
isday = ((hm >= 846) & (hm <= 1345)).to_numpy()
bucket = np.where(isday, ((ts - pd.Timedelta(minutes=45)).dt.ceil("h") + pd.Timedelta(minutes=45)).to_numpy(), ts.dt.ceil("h").to_numpy())
g = pd.DataFrame({"b": bucket, "h": h, "l": l, "c": c}).groupby("b", sort=True).agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
pc = g.c.shift(1)
tr = np.maximum(g.h, pc.fillna(g.h)) - np.minimum(g.l, pc.fillna(g.l))
atr = tr.rolling(14).mean()


def pos(t):
    return int(np.searchsorted(tsv, np.datetime64(t), side="left"))


rows = []
for r in T.itertuples():
    a, b = pos(r.entry_time), pos(r.exit_time)
    assert tsv[a] == np.datetime64(r.entry_time) and tsv[b] == np.datetime64(r.exit_time), "逐筆時間對不到 1 分 K"
    A = atr.asof(r.entry_time - pd.Timedelta(minutes=1))
    mae, mfe = l[a:b].min() - r.entry, h[a:b].max() - r.entry
    legs = LG[LG.entry_time == r.entry_time]
    cs = legs[legs.name == "HM_CloseStop"]
    over = float(((r.stop - cs.price) * cs.qty).sum()) if len(cs) else 0.0  # 2 口合計，比停損線多賠的點
    breach = l[a:b].min() < r.stop
    back = {}
    for lv in (0.5, 1.0):  # 浮盈先到 lv ATR 之後，有沒有再跌回成本下（從下一分鐘起算）
        hit = np.flatnonzero(h[a:b] - r.entry >= lv * A)
        back[lv] = np.nan if len(hit) == 0 else bool(hit[0] + 1 < b - a and l[a + hit[0] + 1:b].min() < r.entry)
    uw = {}
    for n in (1, 2, 3):
        tn = r.entry_time + pd.Timedelta(minutes=60 * n)
        if tn < r.exit_time:
            k = int(np.searchsorted(tsv, np.datetime64(tn), side="right")) - 1
            uw[n] = c[k] < r.entry
        else:
            uw[n] = np.nan  # 已經出場
    rows.append(dict(entry_time=r.entry_time, 年=r.entry_time.year, 期間="2026" if r.entry_time.year == 2026 else "2018–2025",
                     淨點2口=r.net_pts, 每口淨點=r.net_pts / 2, R=(r.net_pts / 2) / (r.entry - r.stop), ATR=A,
                     停損距離ATR=(r.entry - r.stop) / A, MAE點=mae, MFE點=mfe, MAE_ATR=mae / A, MFE_ATR=mfe / A,
                     收盤停損超跌2口=over, 收盤停損=len(cs) > 0, 盤中跌破停損線=breach, 持有分鐘=b - a,
                     浮盈到半ATR後跌回成本下=back[0.5], 浮盈到1ATR後跌回成本下=back[1.0], 一小時後在成本下=uw[1], 兩小時後在成本下=uw[2], 三小時後在成本下=uw[3]))
S = pd.DataFrame(rows)
assert S.ATR.notna().all() and (S.ATR > 0).all(), "有交易拿不到進場前的 ATR"

fmt = lambda v, n=2: "—" if pd.isna(v) else f"{v:,.{n}f}".replace("-", "−")
q = lambda s, p: s.quantile(p) if len(s) else float("nan")
L = ["# Hammer_Long v0.0.11｜停損問題有多大（2026-12-04，只量化、不設計）", "",
     "- 資料：凍結的 v0.0.11 逐筆（Python，2018 起 78 組），原始 1 分 K 重播；ATR＝進場前 60 分 K 14 根平均真實區間；MAE／MFE 以每口點數計，從進場到最後出場。",
     "- 這份只量問題大小，不挑參數；停損怎麼改要等研究協定確認後才跑。", ""]

# 1. MAE
L += ["## 一、持倉中最多被套多深（MAE，單位 ATR）", "", "| 期間 | 結果 | 組數 | 中位數 | 第 75 百分位 | 第 90 百分位 | 最深 | 停損距離中位數 |", "|---|---|---|---|---|---|---|---|"]
for per in ("2018–2025", "2026", "全部"):
    d = S if per == "全部" else S[S.期間 == per]
    for lab, m in (("賺錢", d.淨點2口 > 0), ("賠錢", d.淨點2口 <= 0)):
        x = d[m]
        L.append(f"| {per} | {lab} | {len(x)} | {fmt(q(x.MAE_ATR, .5))} | {fmt(q(x.MAE_ATR, .25))} | {fmt(q(x.MAE_ATR, .10))} | {fmt(x.MAE_ATR.min())} | {fmt(q(x.停損距離ATR, .5))} |")
win = S[S.淨點2口 > 0]
deep = S[S.MAE_ATR <= -1.5]
deep2 = S[S.MAE_ATR <= -2]
L += ["", f"- 賺錢的單裡，被套超過 1 ATR 的有 {(win.MAE_ATR <= -1).sum()}／{len(win)} 組；超過 1.5 ATR 的有 {(win.MAE_ATR <= -1.5).sum()} 組。",
      f"- 被套超過 1.5 ATR 的單共 {len(deep)} 組，最後賺錢 {(deep.淨點2口 > 0).sum()} 組、合計 {fmt(deep.淨點2口.sum(), 0)} 點（2 口）；"
      f"超過 2 ATR 的 {len(deep2)} 組、合計 {fmt(deep2.淨點2口.sum(), 0)} 點。", ""]

# 2. 收盤停損超跌
cs = S[S.收盤停損]
over_lot = cs.收盤停損超跌2口 / 2
loss_all = -S.loc[S.淨點2口 < 0, "淨點2口"].sum()
L += ["## 二、只在 60 分 K 收盤檢查停損，多賠多少", "",
      f"- 收盤停損出場 {len(cs)} 組；出場價比停損線多賠：每口中位數 {fmt(q(over_lot, .5), 0)} 點、最多 {fmt(over_lot.max(), 0)} 點；"
      f"合計 {fmt(cs.收盤停損超跌2口.sum(), 0)} 點（2 口），佔全部虧損 {fmt(100 * cs.收盤停損超跌2口.sum() / loss_all, 1)}%。",
      f"- 其中 2026：{(cs.期間 == '2026').sum()} 組、多賠 {fmt(cs.loc[cs.期間 == '2026', '收盤停損超跌2口'].sum(), 0)} 點；2018–2025：{(cs.期間 == '2018–2025').sum()} 組、多賠 {fmt(cs.loc[cs.期間 == '2018–2025', '收盤停損超跌2口'].sum(), 0)} 點。"]
rec = S[S.盤中跌破停損線 & ~S.收盤停損]
L += [f"- 反過來看：盤中跌破停損線、但 60 分收盤又站回去的 {len(rec)} 組，最後賺錢 {(rec.淨點2口 > 0).sum()} 組、合計 {fmt(rec.淨點2口.sum(), 0)} 點（2 口）。"
      "盤中一碰線就停損，這些單會被洗掉（之前的研究 HAMMER60_STOP 也看到同樣的事）。", ""]

# 3. 賺錢中的回吐與右尾
gb = S[(S.MFE_ATR >= 1) & (S.淨點2口 <= 0)]
top5 = S.sort_values("淨點2口", ascending=False).head(5)
L += ["## 三、賺錢中的回吐、右尾有多重要", "",
      f"- 浮盈曾到 ≥ 1 ATR、最後賠錢的單：{len(gb)} 組，合計 {fmt(gb.淨點2口.sum(), 0)} 點（2 口）。",
      f"- 浮盈曾到 ≥ 0.5 ATR、最後賠錢的單：{len(S[(S.MFE_ATR >= .5) & (S.淨點2口 <= 0)])} 組，合計 {fmt(S[(S.MFE_ATR >= .5) & (S.淨點2口 <= 0)].淨點2口.sum(), 0)} 點。",
      f"- 最賺的 5 組合計 {fmt(top5.淨點2口.sum(), 0)} 點＝全部 78 組淨利的 {fmt(100 * top5.淨點2口.sum() / S.淨點2口.sum(), 1)}%；"
      f"這 5 組的浮盈最高 {fmt(top5.MFE_ATR.min(), 1)}～{fmt(top5.MFE_ATR.max(), 1)} ATR，持倉中最多被套 {fmt(top5.MAE_ATR.min(), 2)} ATR。", "",
      "| 最賺的 5 組 | 2 口淨點 | MFE（ATR） | MAE（ATR） | 實拿 ÷ 每口最大浮盈 |", "|---|---|---|---|---|"]
L += [f"| {r.entry_time:%Y-%m-%d %H:%M} | {fmt(r.淨點2口, 0)} | {fmt(r.MFE_ATR, 1)} | {fmt(r.MAE_ATR, 2)} | {fmt(100 * r.每口淨點 / r.MFE點, 0)}% |" for r in top5.itertuples()]
L += ["", "| 浮盈先到 | 到過的組數 | 之後又跌回成本下 | 其中最後賺錢（保本會被洗掉） | 這些賺錢單合計 | 其中最後賠錢（保本可少賠） | 這些賠錢單合計 |", "|---|---|---|---|---|---|---|"]
for lv, col in ((0.5, "浮盈到半ATR後跌回成本下"), (1.0, "浮盈到1ATR後跌回成本下")):
    d = S[S[col].notna()]
    bk = d[d[col] == True]  # noqa: E712
    L.append(f"| {lv} ATR | {len(d)} | {len(bk)} | {(bk.淨點2口 > 0).sum()} | {fmt(bk.loc[bk.淨點2口 > 0, '淨點2口'].sum(), 0)} | "
             f"{(bk.淨點2口 <= 0).sum()} | {fmt(bk.loc[bk.淨點2口 <= 0, '淨點2口'].sum(), 0)} |")
L += ["- 保本可少賠的上限＝這些賠錢單的虧損（實際還要扣保本出場的滑價）；被洗掉的代價＝這些賺錢單的獲利。", ""]

# 4. 時間
L += ["## 四、進場後還在成本下，最後結果如何", "", "| 進場後 | 還持有的組數 | 在成本下 | 其中最後賺錢 | 在成本下的平均 R | 在成本上的平均 R |", "|---|---|---|---|---|---|"]
for n, col in ((1, "一小時後在成本下"), (2, "兩小時後在成本下"), (3, "三小時後在成本下")):
    d = S[S[col].notna()]
    u, ok = d[d[col] == True], d[d[col] == False]  # noqa: E712
    L.append(f"| {n} 小時 | {len(d)} | {len(u)} | {(u.淨點2口 > 0).sum()} | {fmt(u.R.mean())} | {fmt(ok.R.mean())} |")

checks = {"78 組都有 ATR 與 MAE／MFE": len(S) == 78 and S.MAE點.notna().all(),
          "MAE ≤ 0 ≤ MFE": (S.MAE點 <= 0).all() and (S.MFE點 >= 0).all(),
          "收盤停損出場的組都有超跌紀錄（≥ 0）": (cs.收盤停損超跌2口 >= 0).all()}
for k, v in checks.items():
    print(("通過｜" if v else "失敗｜") + k)
assert all(checks.values()), "自我檢查失敗，不寫檔"
(DOC / "HAMMER_V011_STOP_SIZING_20261204.md").write_text("\n".join(L) + "\n", encoding="utf-8")
S.to_csv(OUT / "STOP_SIZING_trades.csv", index=False, encoding="utf-8-sig")
print("\n".join(L))
shutil.copyfile(__file__, str(__file__) + ".txt")
print("STOP_SIZING 完成：自我檢查通過")
