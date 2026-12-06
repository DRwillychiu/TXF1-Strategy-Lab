"""Hammer_Long v0.0.10 最佳化後的檢查：
  1. D 階段（停損停利）選出的值，和「出場維持原值」用同一種算法比分數（原值不在 D 的格子上，補跑它的鄰居）。
  2. B 階段選到格子邊緣（WickMult 1.0），往外再多看 0.5、0.75。
  3. 放量與跌幅在候選參數下重看一次。
  4. 候選參數（A、B、C 三階段定案＋出場維持原值）的拆解：分年、分月、日夜盤、扣掉前幾大、最大虧損、抓到幾根大反彈。
先跑：hammer_v010_opt.py、hammer_v009_missed.py
執行（在專案根目錄，約 30 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v010_opt_check.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：OPT_CHECK 完成：補跑 28 組，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V010_OPT_CHECK_20261203.csv、hammer_v010/optcheck/<設定>/
口徑：2 口、扣滑價每口每邊 5 點、點數；2025–2026。
"""
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v010_ref.py"
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]
CAND = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0, WaveLen=5,
            TrendLen=40, TrendShift=7, TrendMode=4)
JOBS = [("candidate", {}),
        ("exit_StopFrac0.3", dict(StopFrac=0.3)), ("exit_StopFrac0.4", dict(StopFrac=0.4)),
        ("exit_MALen4", dict(MALen=4)), ("exit_MALen6", dict(MALen=6)),
        ("exit_TargetLen4", dict(TargetLen=4)), ("exit_TargetLen6", dict(TargetLen=6)),
        ("wick0.5", dict(WickMult=0.5)), ("wick0.75", dict(WickMult=0.75))]
# 4. 放量與跌幅在候選參數下重看一次（A 階段當時的鄰居有正有負，確認換成候選的形狀與趨勢後是不是一片）
JOBS += [(f"reA_L{vl}_M{vm}", dict(VolLen=vl, VolMult=vm)) for vl in (10, 20, 30) for vm in (1.0, 1.25, 1.5, 1.75, 2.0)]
JOBS += [(f"reA_D{d}", dict(FadeDropPct=d)) for d in (0.2, 0.25, 0.35, 0.4)]


def run(job):
    name, par = job
    args = [f"{k}={v}" for k, v in {**CAND, **par}.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=optcheck/{name}"],
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode


with ThreadPoolExecutor(max_workers=6) as ex:
    rcs = list(ex.map(run, JOBS))


def load(name):
    t = pd.read_csv(DOC / f"hammer_v010/optcheck/{name}/trades.csv", parse_dates=["entry_time", "exit_time"])
    return t[t.entry_time.dt.year >= 2025].reset_index(drop=True), t


def st(s):
    gp, gl = s[s > 0].sum(), -s[s < 0].sum()
    eq = s.cumsum()
    return dict(組數=len(s), 勝率=round(100 * (s > 0).mean(), 1), 點數=round(s.sum(), 0), 每組平均=round(s.mean(), 1),
                PF=round(gp / gl, 2) if gl > 0 else None, 扣最大一筆=round(s.sum() - s.max(), 0),
                最大回撤=round(float((eq.cummax().clip(lower=0) - eq).max()), 0))


rows = []
for name, par in JOBS:
    t, _ = load(name)
    rows.append({"設定": name, **st(t.net_pts)})
df = pd.DataFrame(rows)
df.to_csv(DOC / "HAMMER_V010_OPT_CHECK_20261203.csv", index=False, encoding="utf-8-sig")
print(df.to_string(index=False))
ex_scores = df[df["設定"].str.startswith("exit_") | (df["設定"] == "candidate")]["扣最大一筆"]
print(f"出場維持原值的分數（自己＋6 個鄰居的扣最大一筆中位數）：{statistics.median(ex_scores)}；D 階段選出的分數：見 OPT 輸出")

t, full = load("candidate")
s = t.net_pts
print("== 候選參數拆解 ==")
print("分年：", t.groupby(t.entry_time.dt.year).net_pts.agg(["count", "sum"]).round(0).to_dict("index"))
print("2020-2024：", st(full.net_pts[(full.entry_time.dt.year >= 2020) & (full.entry_time.dt.year <= 2024)]))
print("2020-2024 分年：", full[(full.entry_time.dt.year >= 2020) & (full.entry_time.dt.year <= 2024)].groupby(
    full.entry_time.dt.year).net_pts.agg(["count", "sum"]).round(0).to_dict("index"))
m = t.groupby(t.entry_time.dt.strftime("%Y-%m")).net_pts.agg(["count", "sum"]).round(0)
print("分月：\n", m.T.to_string())
print("賺錢月份", int((m["sum"] > 0).sum()), "／", len(m))
night = ~t.entry_time.dt.hour.between(8, 13)
print("日盤：", st(s[~night]), "\n夜盤：", st(s[night]))
srt = s.sort_values(ascending=False).reset_index(drop=True)
for k in (1, 3, 5):
    print(f"扣掉最大 {k} 筆後：{s.sum() - srt[:k].sum():.0f}")
print("最大 5 筆：", t.sort_values("net_pts", ascending=False).head(5)[["entry_time", "net_pts"]].to_dict("records"))
print("最慘 5 筆：", t.sort_values("net_pts").head(5)[["entry_time", "exits", "net_pts"]].to_dict("records"))
nov = t.entry_time >= "2026-11-01"
print("2026/11：", int(nov.sum()), "組", s[nov].sum(), "；其餘", s[~nov].sum())
lose = (s <= 0).astype(int)
run_len = mx = 0
for v in lose:
    run_len = run_len + 1 if v else 0
    mx = max(mx, run_len)
print("最長連續虧損組數：", mx)
big = pd.read_csv(DOC / "HAMMER_V009_MISSED_20261203.csv", parse_dates=["買進時間"])
hit = t[t.entry_time.isin(set(big["買進時間"]))]
print("抓到大反彈：", len(hit), "根／", len(big), "；這幾筆實際賺", hit.net_pts.sum())
print("出場方式：", t.exits.str.replace(r"x\d", "", regex=True).value_counts().to_dict())
print(f"OPT_CHECK 完成：補跑 {len(JOBS)} 組，{sum(rc != 0 for rc in rcs)} 組失敗")
