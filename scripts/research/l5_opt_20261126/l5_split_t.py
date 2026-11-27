"""K0（現行 L5）前後兩段各自的 t 值：每筆 u，和進場後 465 分鐘走勢對同濾網對照組。
Usage: python -X utf8 scripts/research/l5_opt_20261126/l5_split_t.py（需先跑 l5_candidates.py）
"""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.argv = [sys.argv[0]]
import importlib.util
spec = importlib.util.spec_from_file_location("c", HERE / "l5_candidates.py")
# 不重跑整支：只重用對照組與交易整理函式
src = (HERE / "l5_candidates.py").read_text(encoding="utf-8").split("feed = E.Feed")[0]
g = {"__file__": str(HERE / "l5_candidates.py"), "__name__": "x"}
exec(compile(src, "l5_candidates_head", "exec"), g)
import csv
rows = [(r["entry_dt"], r["entry_label"], r["entry_px"], r["exit_dt"], r["exit_label"], r["exit_px"], r["qty"], r["net_ntd"])
        for r in csv.DictReader((g["E"].OUT / "trades_L5_cand_K0.csv").open(encoding="utf-8"))]
tr_ = g["trades_of"](rows)
for lab, f in (("2018–2021", lambda t: t["y"] <= 2021), ("2022–2026", lambda t: t["y"] >= 2022), ("全期", lambda t: True)):
    s = [t for t in tr_ if f(t)]
    u = np.array([t["u"] for t in s]); fw = np.array([t["fwd"] for t in s]); bm = np.mean([g["BM"][t["sess"]] for t in s])
    print(f"{lab}: {len(s)} 筆  u 平均 {u.mean():+.4f} t={u.mean()/(u.std(ddof=1)/np.sqrt(len(u))):+.2f}   "
          f"465分走勢 {fw.mean():+.4f} 對照 {bm:+.4f} t={(fw.mean()-bm)/(fw.std(ddof=1)/np.sqrt(len(fw))):+.2f}")
