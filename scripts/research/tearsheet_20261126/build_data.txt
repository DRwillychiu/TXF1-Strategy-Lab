"""合併 1 分 K：舊匯出檔快取（到 2026-11-21 05:00）＋新匯出檔快取（補到 11/25）。原檔不動，另存合併檔。
Usage: python -X utf8 scripts/research/tearsheet_20261126/build_data.py
輸出：.cache/quotes_merged/TXF1_1min_merged_20261125.txt（MC 匯出格式）＋重疊段比對結果。
"""
import glob
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
files = sorted(glob.glob(str(ROOT / ".cache/quotes/*.npz")), key=lambda f: np.load(f)["ts"][0])
old, new = (np.load(f) for f in files)
K = ("ts", "o", "h", "l", "c", "v")
ot, nt = old["ts"], new["ts"]
print("old", ot[0].astype("datetime64[m]"), "->", ot[-1].astype("datetime64[m]"), len(ot))
print("new", nt[0].astype("datetime64[m]"), "->", nt[-1].astype("datetime64[m]"), len(nt))
# 重疊段（新檔起點～舊檔終點）逐根比對
om = (ot >= nt[0]); nm = (nt <= ot[-1])
same_ts = np.array_equal(ot[om], nt[nm])
print("overlap rows old/new:", om.sum(), nm.sum(), "same timestamps:", same_ts)
if same_ts:
    for k in K[1:5]:
        d = np.abs(old[k][om] - new[k][nm]); print(f"  {k}: differing rows {int((d > 0).sum())}, max diff {d.max():.0f}")
else:
    a, b = set(ot[om].tolist()), set(nt[nm].tolist())
    print("  only in old:", len(a - b), "only in new:", len(b - a))
add = nt > ot[-1]
m = {k: np.concatenate([old[k], new[k][add]]) for k in K}
assert (np.diff(m["ts"]) > 0).all()
print("merged rows", len(m["ts"]), "appended", int(add.sum()), "last", m["ts"][-1].astype("datetime64[m]"))
out = ROOT / ".cache/quotes_merged"; out.mkdir(parents=True, exist_ok=True)
p = out / "TXF1_1min_merged_20261125.txt"
dt = m["ts"].astype("datetime64[m]")
Y = dt.astype("datetime64[Y]").astype(int) + 1970
M = dt.astype("datetime64[M]").astype(int) % 12 + 1
D = (dt.astype("datetime64[D]") - dt.astype("datetime64[M]")).astype(int) + 1
mod = m["ts"] % 1440
with open(p, "w", encoding="ascii", newline="\r\n") as f:
    f.write("<Date>, <Time>, <Open>, <High>, <Low>, <Close>, <UpVolume>, <DownVolume>, <TotalVolume>, <UpTicks>, <DownTicks>, <TotalTicks>\n")
    for i in range(len(dt)):
        f.write(f"{Y[i]}/{M[i]}/{D[i]},{mod[i]//60:02d}:{mod[i]%60:02d}:00.000,{m['o'][i]:.0f},{m['h'][i]:.0f},{m['l'][i]:.0f},{m['c'][i]:.0f},0,0,{m['v'][i]:.0f},0,0,0\n")
print("wrote", p, p.stat().st_size)
