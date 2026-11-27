"""MC 11/22 報表答案卷共用工具（本週承諾 L1–L6 轉 Python；標準 docs/ops/py_port_20261123/PY_PORT_criteria_20261123.md）。

答案卷由 `scripts/research/s16_v1260_port/extract_mc_trades.py` 從 MC 報表轉出（原報表不動）：
  tests/fixtures/mc_<策略>_v110_20261122_trades.csv、..._settings.txt（L6 是 v100）。
"""
from __future__ import annotations

import csv
from pathlib import Path

FIX = Path(__file__).resolve().parent / "fixtures"


def mc_trades(name: str) -> list[dict]:
    return list(csv.DictReader((FIX / f"mc_{name}_20261122_trades.csv").open(encoding="utf-8")))


def mc_settings(name: str) -> dict:
    out = {}
    for line in (FIX / f"mc_{name}_20261122_settings.txt").read_text(encoding="utf-8").splitlines():
        k, _, v = line.partition("\t")
        out[k.strip()] = v.strip()
    return out


def mc_param_vector(name: str) -> list[float]:
    """設定頁「策略參數」：依 .pla input 順序的數值向量（true/false 轉 1/0）。"""
    vals = [v.strip() for v in mc_settings(name)["策略參數"].strip("()").split(",")]
    return [float(v.lower() == "true") if v.lower() in ("true", "false") else float(v) for v in vals]


def diff_rows(py: list[tuple], mc: list[dict], label_alias: dict | None = None) -> list[str]:
    """py：(entry_dt, entry_label, entry_px, exit_dt, exit_label, exit_px, qty, net_ntd)。
    逐筆比對，回傳不同處（空 ＝ 完全相同）。價格容差 0.5 點、淨利容差 1 元。"""
    alias = label_alias or {}
    bad = []
    if len(py) != len(mc):
        bad.append(f"筆數 Python {len(py)} ≠ MC {len(mc)}")
    for i, (p, m) in enumerate(zip(py, mc), 1):
        ok = (p[0] == m["entry_dt"] and p[1] == m["entry_label"] and abs(p[2] - float(m["entry_px"])) < 0.5
              and p[3] == m["exit_dt"] and alias.get(p[4], p[4]) == m["exit_label"]
              and abs(p[5] - float(m["exit_px"])) < 0.5 and abs(p[6] - float(m["qty"])) < 1e-9
              and abs(p[7] - float(m["net_ntd"])) < 1)
        if not ok:
            bad.append(f"第 {i} 筆 Python {p} ≠ MC {tuple(m.values())}")
    return bad
