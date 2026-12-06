"""MC 報表 對 Python 對照版：逐組、逐筆出場比對（進場時間、進場價、出場名稱、出場時間、出場價、口數）。
執行（在專案根目錄）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v009_mc_compare.py "<MC報表.xls>" "<Python 輸出資料夾>" [start=2020-01-01] [out=<差異檔.csv>]
  start＝MC 圖表資料的起始日（MC 只載入 2020 起，Python 是 2018 起；起始日之前的 Python 交易不比）
  例：... "C:/Users/WILLY CHIU/Downloads/TXF1  Hammer_Long_v0.0.1 策略回測績效報告_v0.0.9_KEYMODE0.xls" docs/research/rebound_20261127/hammer_v009/mc_key0
預期最後一行：MC_COMPARE 通過（N 組、M 筆出場全部相同）  或  MC_COMPARE 不通過（列出差異）
只讀 MC 報表與 Python 輸出，不改任何檔案；有差異時另存差異檔。
"""
import sys
from pathlib import Path

import pandas as pd

mc_file, py_dir = Path(sys.argv[1]), Path(sys.argv[2])
out, start = None, None
for a in sys.argv[3:]:
    if a.startswith("out="):
        out = Path(a[4:])
    if a.startswith("start="):
        start = pd.Timestamp(a[6:])


def merge(legs):
    m = {}
    for n, w, p, q in legs:
        m[(n, w, p)] = m.get((n, w, p), 0) + q
    return sorted([(n, w, p, q) for (n, w, p), q in m.items()], key=lambda z: (z[1], z[0]))


# ---------- MC ----------
t = pd.read_excel(mc_file, sheet_name="交易明細", header=None).iloc[3:]
mc, cur = {}, None
for r in t.itertuples(index=False):
    if not isinstance(r[2], str):
        continue
    when = pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5])
    if r[2].startswith("進入"):
        cur = mc.setdefault(when, dict(price=float(r[6]), qty=0, legs=[]))
        cur["qty"] += int(r[7])
        if cur["price"] != float(r[6]):
            sys.exit(f"MC 同一進場時間出現不同價格：{when}")
    else:
        cur["legs"].append((str(r[3]), when, float(r[6]), int(r[7])))

# ---------- Python ----------
py = {}
try:
    tr = pd.read_csv(py_dir / "trades.csv", encoding="utf-8-sig", parse_dates=["entry_time"])
    lg = pd.read_csv(py_dir / "exit_legs.csv", encoding="utf-8-sig", parse_dates=["entry_time", "time"])
except pd.errors.EmptyDataError:
    tr, lg = pd.DataFrame(), pd.DataFrame()
for r in tr.itertuples():
    py[r.entry_time] = dict(price=float(r.entry), qty=0, legs=[])
for r in lg.itertuples():
    py[r.entry_time]["legs"].append((str(r.name), r.time, float(r.price), int(r.qty)))
for g in py.values():
    g["qty"] = sum(q for *_, q in g["legs"])
if start is not None:
    skipped = sum(k < start for k in py)
    py = {k: g for k, g in py.items() if k >= start}
    print(f"起始日 {start:%Y-%m-%d} 之前的 Python 交易 {skipped} 組不比（MC 沒有載入那段資料）")
for d in (mc, py):
    for g in d.values():
        g["legs"] = merge(g["legs"])

# ---------- 比對 ----------
diffs = []
for k in sorted(set(mc) | set(py)):
    a, b = mc.get(k), py.get(k)
    if a is None:
        diffs.append((k, "只有 Python 有這一組", "", f"進場價 {b['price']:.0f}"))
        continue
    if b is None:
        diffs.append((k, "只有 MC 有這一組", f"進場價 {a['price']:.0f}", ""))
        continue
    if a["price"] != b["price"]:
        diffs.append((k, "進場價不同", a["price"], b["price"]))
    if a["qty"] != b["qty"]:
        diffs.append((k, "進場口數不同", a["qty"], b["qty"]))
    if a["legs"] != b["legs"]:
        diffs.append((k, "出場不同", " / ".join(f"{n} {w:%m-%d %H:%M} {p:.0f} x{q}" for n, w, p, q in a["legs"]),
                      " / ".join(f"{n} {w:%m-%d %H:%M} {p:.0f} x{q}" for n, w, p, q in b["legs"])))

n_mc, n_py = len(mc), len(py)
l_mc, l_py = sum(len(g["legs"]) for g in mc.values()), sum(len(g["legs"]) for g in py.values())
first, last = (min(mc), max(mc)) if mc else (None, None)
print(f"MC：{n_mc} 組、{l_mc} 筆出場（{first} ～ {last}）")
print(f"Python：{n_py} 組、{l_py} 筆出場")
for y0, label in ((2020, "2020 起"), (2025, "2025–2026")):
    print(f"  {label}：MC {sum(k.year >= y0 for k in mc)} 組／Python {sum(k.year >= y0 for k in py)} 組")
if diffs:
    df = pd.DataFrame(diffs, columns=["進場時間", "差異", "MC", "Python"])
    print(df.to_string(index=False))
    if out:
        df.to_csv(out, index=False, encoding="utf-8-sig")
        print("差異另存：", out)
    print(f"MC_COMPARE 不通過（{len(diffs)} 項差異）")
    sys.exit(1)
print(f"MC_COMPARE 通過（{n_mc} 組、{l_mc} 筆出場全部相同）")
