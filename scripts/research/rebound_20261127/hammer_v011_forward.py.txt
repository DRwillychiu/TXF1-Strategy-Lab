"""Hammer_Long v0.0.11 前瞻追蹤：用凍結的程式與參數跑最新資料，記錄 2026-12-04 起的每一組，並照開跑前定好的標準判定。
標準（Willy 12/3 21:4x 確認「前瞻追蹤要照這個標準開始」，寫在 HAMMER_V011_FREEZE_20261203.md）：
  期中檢查＝前瞻滿 10 組；正式判定＝滿 20 組或 2027-06-30（先到者）；
  通過＝合計 > 0、勝率 ≥ 50%、獲利因子 ≥ 1.5、平倉後 MDD ≤ 1,638 點；
  立即停止＝任何一筆虧損大於 1,092 點，或 MDD 大於 2,322 點；不通過不改參數。
執行（在專案根目錄，約 15 秒；每次匯出新的 1 分 K 後跑一次）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_forward.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：FORWARD 完成：前瞻 N 組；狀態 …
測試用（不寫正式帳本）：在最後加 start=2026-11-01
輸出（正式）：docs/research/rebound_20261127/hammer_forward/FORWARD_LEDGER.csv（每一組）、
             FORWARD_STATUS.md（目前判定）、FORWARD_RUNS.csv（每次執行一列，只增不改）
口徑：2 口加總、扣滑價每口每邊 5 點、單位點；大台 1 點 200 元。Python 數字＝推論，MC 報表核對後才算證據。
"""
import csv
import hashlib
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DOC = ROOT / "docs/research/rebound_20261127"
REF = HERE / "hammer_v011_ref.py"
DATA = sys.argv[1]
OPT = dict(a.split("=", 1) for a in sys.argv[2:])
START = pd.Timestamp(OPT.get("start", "2026-12-04"))
TEST = "start" in OPT
FROZEN = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999)
HASHES = {HERE / "Hammer_Long_v0.0.11_frozen.txt": "7352f15228c9e1a302f6a4d7e27bcfc6f0b4614aa3429c9dc91f6b40125d7d91",
          REF: "8a13da44c1924af19393dca3663e42f34fb053143b7756e774d909c954e1a15e"}
FREEZE_DAY = pd.Timestamp("2026-12-04")
WARM = pd.Timestamp("2020-01-30 16:01")
MID_N, FINAL_N, FINAL_DATE = 10, 20, pd.Timestamp("2027-06-30")
MAX_LOSS, MDD_PASS, MDD_STOP = -1092, 1638, 2322
OUTDIR = DOC / "hammer_forward" / (f"test_{START:%Y%m%d}" if TEST else "")
OUTDIR.mkdir(parents=True, exist_ok=True)

# 1. 凍結檢查：程式有被改就停
for f, h in HASHES.items():
    got = hashlib.sha256(f.read_bytes()).hexdigest()
    assert got == h, f"凍結的檔案被改過：{f.name}（{got}）。凍結期間不准改，停止。"

# 2. 用凍結參數跑最新資料
tag = "forward/test" if TEST else "forward/latest"
r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *[f"{k}={v}" for k, v in FROZEN.items()], f"tag={tag}"],
                   capture_output=True, text=True, encoding="utf-8")
assert r.returncode == 0, f"回測執行失敗：{r.stderr[-500:]}"
t = pd.read_csv(DOC / f"hammer_v011/{tag}/trades.csv", parse_dates=["entry_time", "exit_time"])
t = t[t.entry_time != WARM].sort_values("entry_time").reset_index(drop=True)

# 3. 歷史一致：凍結日之前的逐筆要和凍結時完全相同（新匯出的資料若改了歷史，就不能信）
base = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time"])
base = base[(base.entry_time != WARM)]
cols = ["entry_time", "net_pts"]
old_new = t[t.entry_time < FREEZE_DAY][cols].reset_index(drop=True)
old_base = base[base.entry_time < FREEZE_DAY][cols].reset_index(drop=True)
hist_ok = old_new.equals(old_base)
assert hist_ok, "新資料跑出來的 12/3 以前逐筆和凍結時不同：資料檔的歷史變了，先查資料，停止。"

df = pd.read_csv(DATA, skipinitialspace=True, usecols=[0, 1])
last_bar = f"{df.iloc[-1, 0]} {str(df.iloc[-1, 1])[:5]}"

# 4. 前瞻逐筆
f = t[t.entry_time >= START].reset_index(drop=True)
f["cum_pts"] = f.net_pts.cumsum()
f["money_big2"] = f.net_pts * 200
f.to_csv(OUTDIR / "FORWARD_LEDGER.csv", index=False, encoding="utf-8-sig")

# 5. 判定
n = len(f)
s = f.net_pts
tot = float(s.sum()) if n else 0.0
win = round(100 * (s > 0).mean(), 1) if n else 0.0
gl = -s[s < 0].sum()
pf = round(s[s > 0].sum() / gl, 2) if gl > 0 else (99.0 if n else 0.0)
eq = s.cumsum()
mdd = float((eq.cummax().clip(lower=0) - eq).max()) if n else 0.0
worst = float(s.min()) if n else 0.0
today = pd.Timestamp(datetime.now().date())
stop = worst < MAX_LOSS or mdd > MDD_STOP
passed = tot > 0 and win >= 50 and pf >= 1.5 and mdd <= MDD_PASS
if stop:
    state = "立即停止（觸發停止條件）"
elif n >= FINAL_N or today >= FINAL_DATE:
    state = "正式判定：通過" if passed else "正式判定：不通過"
elif n >= MID_N:
    state = f"期中檢查：{'符合' if passed else '不符合'}通過標準（還沒到正式判定）"
else:
    state = f"追蹤中（{n}／{MID_N} 組到期中檢查）"
fmt = lambda v: f"{v:,.0f}".replace("-", "−")
lines = [f"# Hammer_Long v0.0.11｜前瞻追蹤狀態（{'測試' if TEST else '正式'}）", "",
         f"**{state}：前瞻 {n} 組、合計 {fmt(tot)} 點（大台 2 口 {fmt(tot * 200)} 元）。**", "",
         f"- 前瞻起日 {START:%Y-%m-%d}；資料最後一根 {last_bar}；執行時間 {datetime.now():%Y-%m-%d %H:%M}",
         "- 凍結檢查：程式與參數未改（雜湊相符）；12/3 以前的逐筆和凍結時相同", "",
         "| 指標 | 目前 | 通過標準 | 停止條件 |", "|---|---|---|---|",
         f"| 組數 | {n} | 期中 {MID_N}、正式 {FINAL_N}（或 2027-06-30） | — |",
         f"| 合計點數 | {fmt(tot)} | > 0 | — |",
         f"| 勝率 % | {win} | ≥ 50 | — |",
         f"| 獲利因子 | {pf} | ≥ 1.5 | — |",
         f"| 平倉後 MDD 點 | {fmt(mdd)} | ≤ {MDD_PASS:,} | > {MDD_STOP:,} |",
         f"| 最大一筆虧損點 | {fmt(worst)} | — | 小於 −1,092 |", "",
         "## 前瞻逐筆", "", "| 進場時間 | 進場價 | 出場時間 | 出場方式 | 點數 | 累計 |", "|---|---|---|---|---|---|"]
lines += [f"| {r.entry_time:%Y-%m-%d %H:%M} | {fmt(r.entry)} | {r.exit_time:%Y-%m-%d %H:%M} | {r.exits} | {fmt(r.net_pts)} | {fmt(r.cum_pts)} |"
          for r in f.itertuples()]
if n == 0:
    lines.append("| （還沒有前瞻交易） | | | | | |")
lines += ["", "Python 數字＝推論；Willy 跑 MC 報表後用 `hammer_v009_mc_compare.py` 對逐筆，對上才算證據。"]
(OUTDIR / "FORWARD_STATUS.md").write_text("\n".join(lines), encoding="utf-8")
runs = OUTDIR / "FORWARD_RUNS.csv"
new = not runs.exists()
with runs.open("a", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    if new:
        w.writerow(["執行時間", "資料最後一根", "前瞻組數", "合計點數", "勝率", "獲利因子", "MDD", "最大虧損", "狀態"])
    w.writerow([f"{datetime.now():%Y-%m-%d %H:%M:%S}", last_bar, n, tot, win, pf, mdd, worst, state])
print("\n".join(lines))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"FORWARD 完成：前瞻 {n} 組；狀態 {state}")
