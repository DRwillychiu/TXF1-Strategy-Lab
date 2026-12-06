"""Hammer_Long v0.0.11 策略邏輯文件用的實測數字：出場方式、日夜盤、持倉時間（MC 等價逐筆）。
執行（在專案根目錄，約 2 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_logic_stats.py
預期最後一行：LOGIC_STATS 完成：72 組（2020 起）；自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V011_LOGIC_STATS_20261203.md
口徑：2 口加總、扣滑價每口每邊 5 點、單位點；拿掉 MC 暖機沒有的 2020-01-30 16:01 那一組。
"""
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
t = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time", "exit_time"])
t = t[(t.entry_time >= "2020-01-01") & (t.entry_time != pd.Timestamp("2020-01-30 16:01"))].reset_index(drop=True)
t["hold_min"] = (t.exit_time - t.entry_time).dt.total_seconds() / 60
hm = t.entry_time.dt.hour * 60 + t.entry_time.dt.minute
t["盤別"] = ((hm >= 8 * 60 + 45) & (hm <= 13 * 60 + 45)).map({True: "日盤", False: "夜盤"})
NAMES = {"HM_CloseStop": "收盤破停損", "HM_LowBreak": "收盤破前一根低點", "HM_MAHalf": "站上 5 均線出 1 口",
         "HM_Target": "第 2 口到目標價", "HM_Flat": "收盤前清倉", "HM_Invalid": "進場即無效"}


def label(s):
    out = s
    for k, v in NAMES.items():
        out = out.replace(k, v)
    return out.replace("x1", "×1").replace("x2", "×2").replace("+", "＋")


lines = ["# Hammer_Long v0.0.11｜邏輯文件用的實測數字（2026-12-03）", "",
         "口徑：MC 等價逐筆（和 Willy 12/3 的 MC 報表 72 組相同）、2 口加總、扣滑價、單位點。", ""]
for pname, a in [("2020–2026", "2020-01-01"), ("2025–2026", "2025-01-01")]:
    d = t[t.entry_time >= a]
    g = d.groupby(d.exits.map(label)).net_pts.agg(["count", "sum", "mean"]).sort_values("count", ascending=False)
    lines += [f"## 出場方式（{pname}，{len(d)} 組）", "", "| 出場方式 | 組數 | 合計點數 | 每組平均 |", "|---|---|---|---|"]
    lines += [f"| {k} | {int(r['count'])} | {r['sum']:,.0f} | {r['mean']:,.1f} |".replace("-", "−") for k, r in g.iterrows()]
    s = d.groupby("盤別").net_pts.agg(["count", "sum"])
    lines += ["", f"日夜盤（{pname}）：" + "；".join(f"{k} {int(r['count'])} 組、{r['sum']:,.0f} 點".replace("-", "−") for k, r in s.iterrows())]
    w, l_ = d[d.net_pts > 0].hold_min, d[d.net_pts <= 0].hold_min
    lines += [f"持倉時間中位數（{pname}）：賺錢組 {w.median():.0f} 分、賠錢組 {l_.median():.0f} 分", ""]
(DOC / "HAMMER_V011_LOGIC_STATS_20261203.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
checks = [len(t) == 72, round(t.net_pts.sum()) == 9850, int((t.entry_time >= "2025-01-01").sum()) == 33]
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks), f"自我檢查失敗：{checks}"
print(f"LOGIC_STATS 完成：{len(t)} 組（2020 起）；自我檢查全部通過")
