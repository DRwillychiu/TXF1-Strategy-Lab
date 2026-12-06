"""交易規則 vs 隨機挑同樣天數（樣本內、樣本外），以及「每天都買」「下跌日買」的基準。

只讀 step4_out/step4_{IS,OOS}_days.csv，不重算回測。b̂ 用樣本內估計值（−0.5377746857964883）。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/step4_rule_vs_random.py docs/research/rebound_20261127/step4_out
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import step4_backtest as S  # noqa: E402

B_HAT_IS = -0.5377746857964883


def main():
    out = Path(sys.argv[1])
    res = {}
    for tag in ("IS", "OOS"):
        rows = list(csv.DictReader((out / f"step4_{tag}_days.csv").open(encoding="utf-8-sig")))
        ok = [r for r in rows if r["settle"] == "False" and r["has_night"] == "True" and r["exit_2100"]
              and r["D"] not in ("", "nan") and float(r["A"]) > 0]
        cost = np.array([S.cost_pts("TXF", float(r["p1344"]), float(r["exit_2100"])) for r in ok])
        net = np.array([float(r["exit_2100"]) - float(r["p1344"]) for r in ok]) - cost
        D = np.array([float(r["D"]) for r in ok])
        sel = B_HAT_IS * D >= cost
        rule = net[sel]
        rng = np.random.default_rng(S.SEED)
        draws = np.array([net[rng.choice(len(net), int(sel.sum()), replace=False)].mean() for _ in range(10000)])
        down = net[np.array([float(r["r"]) < 0 for r in ok])]

        def t(x):
            return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))
        res[tag] = {"all_days_n": len(net), "all_days_mean_net": round(float(net.mean()), 1), "all_days_t": round(t(net), 2),
                    "rule_n": int(sel.sum()), "rule_mean_net": round(float(rule.mean()), 1) if sel.sum() else None,
                    "rule_minus_all": round(float(rule.mean() - net.mean()), 1) if sel.sum() else None,
                    "random_same_n_p_ge": round(float((draws >= rule.mean()).mean()), 3) if sel.sum() else None,
                    "down_days_n": len(down), "down_days_mean_net": round(float(down.mean()), 1), "down_days_t": round(t(down), 2)}
    (out / "rule_vs_random.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
