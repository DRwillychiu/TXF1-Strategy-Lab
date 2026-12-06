"""L7_ReboundLong v0.0.12 凍結（Willy 12/5「換成 v0.0.12」）：固定 Python 對照引擎、產生凍結基準逐筆、和 MC 報表逐筆核對。
1. 檢查 v0.0.12 MC 程式與 v0.0.11 凍結檔的雜湊。
2. 把研究引擎 l7_exit_ref.py 逐位元組複製成 l7_v0012_ref.py（凍結專用；之後研究要改 l7_exit_ref.py 不會動到凍結）。
3. 用凍結參數（v0.0.11 的 13 個值＋保本 BEMode=1、BECheck=3、BEProfit=1）跑目前的 1 分 K 檔。
4. 和 MC 保本開報表（12/5 13:43，72 組、淨利 2,034,400）逐組核對；和 12/4 的 Python be1_60 逐筆核對。
5. 存凍結基準逐筆，印出所有凍結雜湊（寫凍結紀錄用）。
執行（任何資料夾都可以，約 1–2 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_v0012_freeze.py"
預期最後一行：L7_V0012_FREEZE 完成：…
輸出：docs/research/rebound_20261127/l7_v0012_forward/FREEZE_BASELINE_trades.csv、FREEZE_BASELINE_legs.csv
"""
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
SRC_ENGINE, ENGINE = HERE / "l7_exit_ref.py", HERE / "l7_v0012_ref.py"
MC_ON = DOC / "mc_reports/20261205_1343_BE60_BEon_1min_fixed.xls"
BE1_60 = DOC / "l7_exit/be1_60/trades.csv"
OUTDIR = DOC / "l7_v0012_forward"
TAG = "v0012_freeze/base"
PARAMS = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999,
              BEMode=1, BECheck=3, BEProfit=1)
PREFIX = {HERE / "Hammer_Long_v0.0.12.txt": "01161a2d", HERE / "Hammer_Long_v0.0.11_frozen.txt": "7352f152",
          HERE / "hammer_v011_ref.py": "8a13da44", HERE / "Hammer_Long_v0.0.11_BE60.txt": "38137a36"}
WARM = pd.Timestamp("2020-01-30 16:01")
OK = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


for p, pre in PREFIX.items():
    check(f"開始：{p.name} 雜湊", sha(p).startswith(pre), pre)

# 2. 凍結引擎：逐位元組複製（已存在就必須完全相同，不覆蓋）
if ENGINE.exists():
    check("凍結引擎已存在且和 l7_exit_ref.py 相同", ENGINE.read_bytes() == SRC_ENGINE.read_bytes(), sha(ENGINE)[:8])
else:
    shutil.copyfile(SRC_ENGINE, ENGINE)
    check("凍結引擎複製完成、逐位元組相同", ENGINE.read_bytes() == SRC_ENGINE.read_bytes(), sha(ENGINE)[:8])

# 3. 跑凍結參數
r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW), *[f"{k}={v}" for k, v in PARAMS.items()], f"tag={TAG}"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
check("引擎正常結束", r.returncode == 0, "" if r.returncode == 0 else r.stderr[-1500:])
zero = [int(x) for x in re.findall(r"持倉不為零：(\d+) 次", r.stdout)]
check("清倉、結算日、市價全出後都空手", len(zero) == 3 and sum(zero) == 0, zero)
check("停損出場都出清", "全部停損出場都出清：通過" in r.stdout)
run_dir = DOC / "l7_exit" / TAG
t = pd.read_csv(run_dir / "trades.csv", encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
legs = pd.read_csv(run_dir / "exit_legs.csv", encoding="utf-8-sig")

# 4a. 和 MC 保本開報表逐組
mc = pd.read_excel(MC_ON, sheet_name="交易明細", header=None).iloc[3:]
rows = [(pd.Timestamp(str(x[4])[:10] + " " + str(x[5])[:5]), float(x[8])) for x in mc.itertuples(index=False)
        if isinstance(x[2], str) and x[2].startswith("進入")]
g = pd.DataFrame(rows, columns=["entry_time", "money"]).groupby("entry_time", as_index=False).money.sum()
g["mc_pts"] = g.money / 200
py = t[t.entry_time >= "2020-01-01"][["entry_time", "net_pts"]]
m = g.merge(py, on="entry_time", how="outer", indicator=True)
both = m[m._merge == "both"]
only_py = list(m[m._merge == "right_only"].entry_time)
check("MC 72 組都在 Python 裡（只有 MC 有的＝0）", int((m._merge == "left_only").sum()) == 0 and len(g) == 72)
check("72 組每組點數和 MC 相同", len(both) == 72 and float((both.mc_pts - both.net_pts).abs().max()) < 1e-9)
check("只有 Python 有的＝已知暖機單 2020-01-30 16:01", only_py == [WARM], only_py)
check("MC 淨利 2,034,400＝Python 同 72 組合計 × 200", abs(g.money.sum() - 2_034_400) < 1e-6
      and abs(both.net_pts.sum() * 200 - 2_034_400) < 1e-6)

# 4b. 和 12/4 Python be1_60 逐筆（同一段資料）
b = pd.read_csv(BE1_60, encoding="utf-8-sig", parse_dates=["entry_time", "exit_time"])
COLS = ["entry_time", "exit_time", "exits", "net_pts"]
common = t[t.entry_time <= b.entry_time.max()][COLS].reset_index(drop=True)
check("和 12/4 be1_60 逐筆相同（進出場時間、出場方式、點數）", common.equals(b[COLS].reset_index(drop=True)), f"{len(b)} 組")
last_bar = pd.read_csv(RAW, skipinitialspace=True, usecols=[0, 1]).iloc[-1]

# 5. 存凍結基準
OUTDIR.mkdir(parents=True, exist_ok=True)
base_t, base_l = OUTDIR / "FREEZE_BASELINE_trades.csv", OUTDIR / "FREEZE_BASELINE_legs.csv"
for src, dst in ((run_dir / "trades.csv", base_t), (run_dir / "exit_legs.csv", base_l)):
    if dst.exists():
        check(f"凍結基準 {dst.name} 已存在且內容相同（不覆蓋）", dst.read_bytes() == src.read_bytes())
    else:
        shutil.copyfile(src, dst)
        check(f"凍結基準 {dst.name} 寫入", dst.read_bytes() == src.read_bytes())

for p, pre in PREFIX.items():
    check(f"結束：{p.name} 雜湊", sha(p).startswith(pre), pre)
shutil.copyfile(__file__, str(__file__) + ".txt")
shutil.copyfile(ENGINE, str(ENGINE) + ".txt")
print("\n### 凍結雜湊（SHA-256）")
for p in (HERE / "Hammer_Long_v0.0.12.txt", ENGINE, base_t, base_l, RAW):
    print(f"- {p.name}：{sha(p)}")
print(f"- 資料最後一根：{last_bar.iloc[0]} {str(last_bar.iloc[1])[:5]}；全部 {len(t)} 組（含 2020 前與暖機單），2020 起 {len(py)} 組")
print(f"L7_V0012_FREEZE 完成：檢查 {len(OK)} 項全過")
