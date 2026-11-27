"""alloc.py 的資料準備段（逐筆交易列 ROWS），給 lifecycle_now.py 共用。內容和 alloc.py 前半完全相同。"""
import csv
import datetime as dt
import heapq
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tearsheet_20261126"))
import ts_engine as E  # noqa: E402

sys.path.insert(0, str(E.ROOT / "scripts/research/s16_v1260_port"))
from extract_mc_trades import load, trades as mc_trades_of  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.types.mctime import mc_date_to_date  # noqa: E402

OUT = HERE / "out"
NAMES = ["L1", "L3", "L5", "L2", "L4", "L6", "S3_S"]
CAP = 3_000_000
D_MAX = 0.20 * CAP
GAMMA = 2.0
N_MAX = 20
OOS_YEARS = [2022, 2023, 2024, 2025, 2026]
B_GRID = [round(0.0005 * j, 4) for j in range(1, 61)]          # 0.05% … 3.00%
S3S_XLS = E.ROOT / "docs/ops/S3S_rerun_20261120/MC_S3S_scan1_55_20261121.xls"


def mi(s: str) -> int:
    return int(np.datetime64(s.replace(" ", "T"), "m").astype(np.int64))


# ---------- 資料 ----------
m_all = fast.load_minutes(E.DATA)
days = m_all.daily().to_list()
d_ts = np.array([mi(dt.datetime.combine(mc_date_to_date(b.mc_date), dt.time(b.mc_time // 100, b.mc_time % 100)).strftime("%Y-%m-%d %H:%M"))
                 for b in days])
hi_, lo_, cl_ = (np.array([getattr(b, k) for b in days]) for k in ("high", "low", "close"))
tr_ = np.maximum(hi_[1:] - lo_[1:], np.maximum(abs(hi_[1:] - cl_[:-1]), abs(lo_[1:] - cl_[:-1])))
ATR = np.full(len(days), np.nan)
for i in range(20, len(days)):
    ATR[i] = tr_[i - 20:i].mean()
V = ATR / cl_ * 100
REG = np.full(len(days), -1)                    # 0 低 1 中 2 高；只用過去 750 日
for i in range(770, len(days)):
    w = V[i - 750:i]
    r = float((w <= V[i]).mean())
    REG[i] = 0 if r <= 1 / 3 else 1 if r <= 2 / 3 else 2
REG_NAME = ["低", "中", "高"]

i0 = int(np.searchsorted(m_all.ts, mi("2017-01-01 00:00")))
TS, H, L, C = m_all.ts[i0:], m_all.h[i0:], m_all.l[i0:], m_all.c[i0:]
N = len(TS)


def span(name, e_dt, e_px, x_dt, x_px):
    P = E.PERIOD[name]
    e, x = mi(e_dt), mi(x_dt)
    lo, hi = np.searchsorted(TS, e - P, "right"), np.searchsorted(TS, e, "right")
    hit = np.nonzero((L[lo:hi] <= e_px) & (H[lo:hi] >= e_px))[0]
    s = lo + (int(hit[0]) if len(hit) else 0)
    lo2, hi2 = max(s, np.searchsorted(TS, x - P, "right")), np.searchsorted(TS, x, "right")
    hit = np.nonzero((L[lo2:hi2] <= x_px) & (H[lo2:hi2] >= x_px))[0]
    en = lo2 + int(hit[0]) if len(hit) else max(hi2 - 1, s)
    return int(s), int(min(max(en, s), N - 1))


def read(name):
    if name == "S3_S":
        return [(t["entry_dt"], float(t["entry_px"]), t["exit_dt"], float(t["exit_px"]), int(t["qty"]), float(t["net_ntd"]))
                for t in mc_trades_of(load(str(S3S_XLS)))]
    f = E.OUT / ("trades_L1_from2017.csv" if name == "L1" else f"trades_{name}_base.csv")
    return [(r["entry_dt"], float(r["entry_px"]), r["exit_dt"], float(r["exit_px"]), int(float(r["qty"])), float(r["net_ntd"]))
            for r in csv.DictReader(f.open(encoding="utf-8"))]


ROWS = []
for name in NAMES:
    for e_dt, e_px, x_dt, x_px, q, net in read(name):
        j = int(np.searchsorted(d_ts, mi(e_dt), "right") - 1)
        s, e = span(name, e_dt, e_px, x_dt, x_px)
        ROWS.append({"st": name, "entry": e_dt, "exit": x_dt, "ey": int(e_dt[:4]), "xy_ts": mi(x_dt), "s": s, "e": e, "dir": E.DIR[name],
                     "px": e_px, "q": q, "net": net, "p": net / (q * 200.0), "A": float(ATR[j]), "reg": int(REG[j])})
ROWS.sort(key=lambda r: (r["s"], r["e"]))
for r in ROWS:
    r["u"] = r["p"] / r["A"]


