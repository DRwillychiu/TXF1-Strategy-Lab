"""S1 格點的毛利（未扣成本）與平均成本，樣本內、樣本外各一次；只呼叫 plunge_backtest 的函式，不改規則。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_gross.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/plunge_out
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plunge_backtest as B  # noqa: E402
from step4_backtest import cost_pts  # noqa: E402


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    res = {}
    for tag, s, e in (("IS", "2018-01-01", "2023-12-31"), ("OOS", "2024-01-01", "2026-11-25")):
        start, end = dt.date.fromisoformat(s), dt.date.fromisoformat(e)
        dates, P, V, night_open, last_real = B.load(src, start, end)
        sigs = B.s1_signals(dates, P, V, start)
        cells = {}
        for (w, k), sg in sigs.items():
            for h in B.S1_GRID["h"]:
                tr = B.s1_trades(sg, P, dates, h)
                if tr:
                    gross = np.array([t["exit"] - t["entry"] for t in tr])
                    cost = np.array([cost_pts("TXF", t["entry"], t["exit"]) for t in tr])
                    cells[str((w, k, h))] = {"n": len(tr), "gross_mean": float(gross.mean()),
                                             "gross_t": float(gross.mean() / (gross.std(ddof=1) / np.sqrt(len(gross)))),
                                             "cost_mean": float(cost.mean())}
        res[tag] = cells
    (out / "plunge_S1_gross.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for tag, cells in res.items():
        print(tag, {c: (v["n"], round(v["gross_mean"], 1), round(v["gross_t"], 2), round(v["cost_mean"], 1)) for c, v in cells.items()})


if __name__ == "__main__":
    main()
