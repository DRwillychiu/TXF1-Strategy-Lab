"""L7_ReboundLong｜出場描述表（Willy 12/4 三項的第 1、2 項）：第一口獲利後保本、停損改用 1 分 K。
只做描述，不判定、不鎖標準；Willy 看完再決定哪一種要寫進 MC。判斷期間 2025–2026，2018–2025 只列參考。
引擎：l7_exit_ref.py（新輸入全關＝v0.0.11）。凍結的 hammer_v011_ref.py、Hammer_Long_v0.0.11_frozen.txt 不動。
執行（在專案根目錄，約 5–10 分鐘，最多 4 個引擎同時跑）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_exit_run.py
預期最後一行：L7_EXIT 完成：…
輸出：docs/research/rebound_20261127/l7_exit/（各做法逐筆、table_be.csv、table_stop.csv、changed_trades.csv）
"""
import hashlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

T0 = time.time()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "docs/research/rebound_20261127/l7_exit"
OUT.mkdir(parents=True, exist_ok=True)
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
ENGINE = HERE / "l7_exit_ref.py"
REF = ROOT / "docs/research/rebound_20261127/l7_stop/regress/trades.csv"   # 12/4 停損研究的原版（＝v0.0.11 逐筆）
FROZEN_HASH = {"Hammer_Long_v0.0.11_frozen.txt": "7352f15228c9e1a302f6a4d7e27bcfc6f0b4614aa3429c9dc91f6b40125d7d91",
               "hammer_v011_ref.py": "8a13da44c1924af19393dca3663e42f34fb053143b7756e774d909c954e1a15e"}
FROZEN = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999)
MAXP = 4
OK = []


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


for f, h in FROZEN_HASH.items():
    check(f"開跑前：凍結檔 {f} 雜湊不變", sha(HERE / f) == h, h[:8])

# 第 1 項：保本（第一口均線出場、出場價 > 進場價之後才啟動）
BE = {"be1_s": ("第二口停在進場價｜盤中碰到就出", dict(BEMode=1, BECheck=2)),
      "be1_c": ("第二口停在進場價｜1 分 K 收盤破就出", dict(BEMode=1, BECheck=1)),
      "be1_60": ("第二口停在進場價｜60 分 K 收盤破就出", dict(BEMode=1, BECheck=3)),
      "beW_s": ("整組不賠（第二口最多吐回第一口賺的）｜盤中碰到就出", dict(BEMode=2, BECheck=2)),
      "beW_c": ("整組不賠（第二口最多吐回第一口賺的）｜1 分 K 收盤破就出", dict(BEMode=2, BECheck=1)),
      "beW_60": ("整組不賠（第二口最多吐回第一口賺的）｜60 分 K 收盤破就出", dict(BEMode=2, BECheck=3))}
# 第 2 項：停損改用 1 分 K（取代 60 分 K 收盤停損）
ST = {"st_tf1": ("現在的停損線｜1 分 K 收盤破就出", dict(StopTF=1)),
      "st_stp": ("現在的停損線｜盤中碰到就出", dict(StopMode=1)),
      "st_low_tf1": ("槌子最低點｜1 分 K 收盤破就出", dict(StopTF=1, StopFrac=1.0)),
      "st_low_stp": ("槌子最低點｜盤中碰到就出", dict(StopMode=1, StopFrac=1.0))}
# 對帳：新保本輸入不管賺賠都啟動時，要和舊輸入 BE2（12/4 早上的「盤中保本單 A」）逐筆相同
VAL = {"val_new": dict(BEMode=1, BECheck=2, BEProfit=0), "val_old": dict(BE2=1)}
RUNS = {"regress": {}, **{k: v[1] for k, v in BE.items()}, **{k: v[1] for k, v in ST.items()}, **VAL}

t = time.time()
items = list(RUNS.items())
for s0 in range(0, len(items), MAXP):
    procs = {tag: subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW),
                                    *[f"{a}={b}" for a, b in dict(FROZEN, **prm).items()], f"tag={tag}"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
             for tag, prm in items[s0:s0 + MAXP]}
    for tag, p in procs.items():
        so, se = p.communicate()
        check(f"引擎 {tag} 正常結束", p.returncode == 0, "" if p.returncode == 0 else se[-1500:])
        zero = [int(x) for x in re.findall(r"持倉不為零：(\d+) 次", so)]
        check(f"引擎 {tag}：清倉、結算日、市價全出後都空手", len(zero) == 3 and sum(zero) == 0, zero)
        check(f"引擎 {tag}：停損出場都出清", "全部停損出場都出清：通過" in so)
print(f"{len(RUNS)} 次引擎 {time.time() - t:.0f} 秒", flush=True)

COLS = ["entry_time", "exit_time", "exits", "net_pts"]
TR = {tag: pd.read_csv(OUT / tag / "trades.csv", encoding="utf-8-sig") for tag in RUNS}
ref = pd.read_csv(REF, encoding="utf-8-sig")
check("新輸入全關＝v0.0.11（78 組逐筆）", TR["regress"][COLS].equals(ref[COLS]), f"{len(TR['regress'])} 組")
a = TR["val_new"][COLS].copy()
a["exits"] = a.exits.str.replace("HM_BEs", "HM_BE", regex=False)
check("保本新輸入（不管賺賠）＝舊輸入 BE2（逐筆）", a.equals(TR["val_old"][COLS]), f"{len(a)} 組")

orig = TR["regress"].set_index("entry_time").net_pts
top5 = orig.nlargest(5)
yr = lambda s: pd.to_datetime(pd.Series(s.index, index=s.index)).dt.year  # noqa: E731


def n0(x):
    return "無" if pd.isna(x) else f"{x:,.0f}".replace("-", "−")


def row(tag, label):
    v = TR[tag].set_index("entry_time").net_pts
    y_o, y_v = yr(orig), yr(v)
    o26, v26 = orig[y_o >= 2025], v[y_v >= 2025]
    both = o26.index.intersection(v26.index)
    changed = sorted(set(both[(o26[both] - v26[both]).abs().to_numpy() > 1e-9]) | set(o26.index.symmetric_difference(v26.index)))
    keep5 = sum(v.get(k, 0.0) for k in top5.index)
    return dict(做法=label, 組數=len(v26), 淨點=v26.sum(), 變化=100 * (v26.sum() - o26.sum()) / o26.sum(),
                動到組數=len(changed), 最賺5組=keep5, 最大單筆虧損=v26.min(),
                參考_2018_2025=v[y_v <= 2025].sum(),
                tag=tag, changed=changed)


def table(spec, name):
    rows = [row("regress", "原版 v0.0.11（60 分 K 收盤停損、沒有保本）")] + [row(k, lab) for k, (lab, _) in spec.items()]
    df = pd.DataFrame(rows)
    df.drop(columns=["changed"]).to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig")
    print(f"\n### {name}（2025–2026 進場；點數＝大台 2 口、扣滑價每口每邊 5 點）")
    print("| 做法 | 2025–26 淨點 | 變化 | 動到幾組 | 最賺 5 組合計 | 最大單筆虧損 | 2018–25 淨點（參考） |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        chg = "—" if r["tag"] == "regress" else f"（{r['變化']:+.1f}%）".replace("-", "−")
        print(f"| {r['做法']} | {n0(r['淨點'])} | {chg} | {r['動到組數'] if r['tag'] != 'regress' else '—'} | "
              f"{n0(r['最賺5組'])} | {n0(r['最大單筆虧損'])} | {n0(r['參考_2018_2025'])} |")
    return rows


rows_be = table(BE, "table_be")
rows_st = table(ST, "table_stop")

ch = []
for r in rows_be[1:] + rows_st[1:]:
    v = TR[r["tag"]].set_index("entry_time")
    for k in r["changed"]:
        ch.append(dict(做法=r["做法"], 進場時間=k, 原版淨點=orig.get(k, float("nan")), 新淨點=v.net_pts.get(k, float("nan")),
                       原版出場=TR["regress"].set_index("entry_time").exits.get(k, "（沒有這組）"), 新出場=v.exits.get(k, "（沒有這組）")))
chdf = pd.DataFrame(ch)
chdf.to_csv(OUT / "changed_trades.csv", index=False, encoding="utf-8-sig")
print("\n### 2025–2026 被動到的組（前後淨點）")
for lab, g in chdf.groupby("做法", sort=False):
    print(f"- {lab}：" + "；".join(f"{k[:16]} {n0(a)}→{n0(b)}" for k, a, b in zip(g.進場時間, g.原版淨點, g.新淨點)))
print("\n最賺 5 組（原版）：" + "；".join(f"{k[:16]} {n0(x)}" for k, x in top5.items()))

for f, h in FROZEN_HASH.items():
    check(f"跑完：凍結檔 {f} 雜湊不變", sha(HERE / f) == h, h[:8])
for f in (ENGINE, Path(__file__).resolve()):
    shutil.copyfile(f, str(f) + ".txt")
print(f"引擎 SHA {sha(ENGINE)[:8]}｜資料 SHA {sha(RAW)[:8]}｜檢查 {len(OK)} 項全過｜{time.time() - T0:.0f} 秒")
print("L7_EXIT 完成：輸出", OUT)
