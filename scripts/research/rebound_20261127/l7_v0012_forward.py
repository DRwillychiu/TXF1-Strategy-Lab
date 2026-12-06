"""L7_ReboundLong v0.0.12 前瞻追蹤（Willy 12/5「換成 v0.0.12」；取代 hammer_v011_forward.py，舊帳本保留不再更新）。
用凍結的 Python 引擎 l7_v0012_ref.py＋凍結參數跑最新 1 分 K，記錄 2026-12-05 凍結後的每一組，照開跑前定好的標準判定。
標準沿用 v0.0.11（Willy 12/3「前瞻追蹤要照這個標準開始」；12/5 改版時通過標準照舊）：
  期中檢查＝前瞻滿 10 組；正式判定＝滿 20 組或 2027-06-30（先到者）；
  通過＝合計 > 0、勝率 ≥ 50%、獲利因子 ≥ 1.5、平倉後 MDD ≤ 1,638 點；
  立即停止＝任何一筆虧損大於 1,092 點，或 MDD 大於 2,322 點；不通過不改參數。
  （v0.0.12 的 MC 基準：最大一筆虧損 −1,092 點、平倉後 MDD 1,092 點、MC 盤中最大策略虧損 464,400 元＝2,322 點，和 v0.0.11 相同，所以門檻數字不變。）
執行（任何資料夾都可以，約 30 秒；每次匯出新的 1 分 K 後跑一次）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_v0012_forward.py" "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：FORWARD_V0012 完成：前瞻 N 組；狀態 …
測試用（不寫正式帳本）：在最後加 start=2026-10-01
輸出（正式）：docs/research/rebound_20261127/l7_v0012_forward/FORWARD_LEDGER.csv（每一組）、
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
REF = HERE / "l7_v0012_ref.py"
BASE_DIR = DOC / "l7_v0012_forward"
BASE = BASE_DIR / "FREEZE_BASELINE_trades.csv"
DATA = sys.argv[1]
OPT = dict(a.split("=", 1) for a in sys.argv[2:])
START = pd.Timestamp(OPT.get("start", "2026-12-05"))
TEST = "start" in OPT
PARAMS = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999,
              BEMode=1, BECheck=3, BEProfit=1)
HASHES = {HERE / "Hammer_Long_v0.0.12.txt": "01161a2da4e26df419cf017a024ec10a69c50686efc6353a0d24b72288b475e7",
          REF: "b6c462094e8aeedcf2e34641970e477913628544d8d4144e65952ead46e65e93",
          BASE: "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21"}
FREEZE_DAY = pd.Timestamp("2026-12-05")
WARM = pd.Timestamp("2020-01-30 16:01")
MID_N, FINAL_N, FINAL_DATE = 10, 20, pd.Timestamp("2027-06-30")
MAX_LOSS, MDD_PASS, MDD_STOP = -1092, 1638, 2322
OUTDIR = BASE_DIR / (f"test_{START:%Y%m%d}" if TEST else "")
OUTDIR.mkdir(parents=True, exist_ok=True)

# 1. 凍結檢查：程式、引擎、基準逐筆有被改就停
for f, h in HASHES.items():
    got = hashlib.sha256(f.read_bytes()).hexdigest()
    assert got == h, f"凍結的檔案被改過：{f.name}（{got}）。凍結期間不准改，停止。"

# 2. 用凍結參數跑最新資料
tag = "v0012_forward/test" if TEST else "v0012_forward/latest"
r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *[f"{k}={v}" for k, v in PARAMS.items()], f"tag={tag}"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
assert r.returncode == 0, f"回測執行失敗：{r.stderr[-500:]}"
assert "全部停損出場都出清：通過" in r.stdout, "引擎自我檢查沒過（停損出場沒出清），停止。"
t = pd.read_csv(DOC / f"l7_exit/{tag}/trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
t = t[t.entry_time != WARM].sort_values("entry_time").reset_index(drop=True)

# 3. 歷史一致：凍結日之前的逐筆要和凍結基準完全相同（新匯出的資料若改了歷史，就不能信）
base = pd.read_csv(BASE, encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
base = base[base.entry_time != WARM]
cols = ["entry_time", "exit_time", "exits", "net_pts"]
old_new = t[t.entry_time < FREEZE_DAY][cols].reset_index(drop=True)
old_base = base[base.entry_time < FREEZE_DAY][cols].reset_index(drop=True)
assert old_new.equals(old_base), "新資料跑出來的凍結日以前逐筆和凍結基準不同：資料檔的歷史變了，先查資料，停止。"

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
fmt = lambda v: f"{v:,.0f}".replace("-", "−")  # noqa: E731
lines = [f"# L7_ReboundLong v0.0.12｜前瞻追蹤狀態（{'測試' if TEST else '正式'}）", "",
         f"**{state}：前瞻 {n} 組、合計 {fmt(tot)} 點（大台 2 口 {fmt(tot * 200)} 元）。**", "",
         f"- 前瞻起日 {START:%Y-%m-%d}；資料最後一根 {last_bar}；執行時間 {datetime.now():%Y-%m-%d %H:%M}",
         "- 凍結檢查：程式、引擎、基準逐筆都沒改（雜湊相符）；凍結日以前的逐筆和凍結基準相同", "",
         "| 指標 | 目前 | 通過標準 | 停止條件 |", "|---|---|---|---|",
         f"| 組數 | {n} | 期中 {MID_N}、正式 {FINAL_N}（或 2027-06-30） | — |",
         f"| 合計點數 | {fmt(tot)} | > 0 | — |",
         f"| 勝率 % | {win} | ≥ 50 | — |",
         f"| 獲利因子 | {pf} | ≥ 1.5 | — |",
         f"| 平倉後 MDD 點 | {fmt(mdd)} | ≤ {MDD_PASS:,} | > {MDD_STOP:,} |",
         f"| 最大一筆虧損點 | {fmt(worst)} | — | 小於 −1,092 |", "",
         "## 前瞻逐筆", "", "| 進場時間 | 進場價 | 出場時間 | 出場方式 | 點數 | 累計 |", "|---|---|---|---|---|---|"]
lines += [f"| {x.entry_time:%Y-%m-%d %H:%M} | {fmt(x.entry)} | {x.exit_time:%Y-%m-%d %H:%M} | {x.exits} | {fmt(x.net_pts)} | {fmt(x.cum_pts)} |"
          for x in f.itertuples()]
if n == 0:
    lines.append("| （還沒有前瞻交易） | | | | | |")
lines += ["", "Python 數字＝推論；Willy 跑 MC 報表（訊號 Hammer_Long_v0.0.12）後對逐筆，對上才算證據。"]
(OUTDIR / "FORWARD_STATUS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
runs = OUTDIR / "FORWARD_RUNS.csv"
new = not runs.exists()
with runs.open("a", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    if new:
        w.writerow(["執行時間", "資料最後一根", "前瞻組數", "合計點數", "勝率", "獲利因子", "MDD", "最大虧損", "狀態"])
    w.writerow([f"{datetime.now():%Y-%m-%d %H:%M:%S}", last_bar, n, tot, win, pf, mdd, worst, state])
print("\n".join(lines))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"FORWARD_V0012 完成：前瞻 {n} 組；狀態 {state}")
