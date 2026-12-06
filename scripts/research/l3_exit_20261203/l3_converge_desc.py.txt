"""L3：進場前箱體有沒有「收斂」（高點一路變低），停利碰得到嗎？（2026-12-03，只描述，不提新規則）

Willy 12/3：「如果今天盤整格局在走收斂型態，絕對不會有走回高點的機會」
收斂程度＝進場前最近 N 分鐘（N＝240、480 根 1 分 K，跨盤照算）的最高價，落在箱體哪裡：
  (近期高點 − 箱底) ÷ (箱頂 − 箱底)；1＝近期還碰過箱頂（沒收斂）、越小＝高點越低（越收斂）。
只用進場那根 15 分 K 開始以前的 1 分 K。箱頂箱底＝進場時鎖住的值（l3_anatomy_trades.csv）。
用法：python -I scripts/research/l3_exit_20261203/l3_converge_desc.py
輸出：螢幕＋out/l3_converge_desc_output.txt
"""
from __future__ import annotations

import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from txfcore.quotes import fast  # noqa: E402

DATA = ROOT / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt"
BINS = [(0.0, 0.6, "< 60%（明顯收斂）"), (0.6, 0.8, "60–80%"), (0.8, 0.95, "80–95%"), (0.95, 9.0, "≥ 95%（近期碰過箱頂）")]


def em(s):
    d = dt.datetime.strptime(s, "%Y-%m-%d %H:%M")
    return (d.date() - dt.date(1970, 1, 1)).days * 1440 + d.hour * 60 + d.minute


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    M = fast.load_minutes(DATA)
    rows = [r for r in csv.DictReader((HERE / "out/l3_anatomy_trades.csv").open(encoding="utf-8"))
            if r["exit"] <= "2026-11-21 05:00"]
    assert len(rows) == 524
    for N in (240, 480):
        P(f"\n## 進場前最近 {N} 根 1 分 K（約 {N // 60} 小時交易時間）的高點，在箱體的位置")
        P("位置                    筆數  碰停利  停利率  箱體結束  停損  淨合計(點)  每筆   2017-21淨  2022-26淨")
        data = []
        for r in rows:
            e0 = em(r["entry"]) - 15                                   # 進場那根 15 分 K 開始
            i = int(np.searchsorted(M.ts, e0, "right"))                # 只用 ts ≤ e0 的 1 分 K
            hi = float(M.h[max(0, i - N):i].max())
            btm, top = float(r["box_btm"]), float(r["box_top"])
            data.append(((hi - btm) / (top - btm), r))
        for a, b, name in BINS:
            g = [r for x, r in data if a <= x < b]
            if not g:
                continue
            n = len(g)
            tp = sum(1 for r in g if r["exit_label"] == "CL_TP")
            bx = sum(1 for r in g if r["exit_label"] == "CL_BreakExit")
            sl = sum(1 for r in g if r["exit_label"] in ("CL_SL", "Stop Loss"))
            net = sum(float(r["net_pts"]) for r in g)
            h1 = sum(float(r["net_pts"]) for r in g if int(r["year"]) <= 2021)
            h2 = sum(float(r["net_pts"]) for r in g if int(r["year"]) >= 2022)
            P(f"{name:22s} {n:4d} {tp:6d} {tp / n:7.0%} {bx:8d} {sl:5d} {net:10.0f} {net / n:6.1f} {h1:10.0f} {h2:10.0f}")
        xs = np.array([x for x, _ in data])
        P(f"中位位置 {np.median(xs):.2f}；< 80% 的有 {int((xs < 0.8).sum())} 筆")
    (HERE / "out/l3_converge_desc_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
