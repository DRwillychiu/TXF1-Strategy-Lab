"""L5 逐年的好壞是不是大盤漂移：逐年比較「L5 進場後 465 分鐘走勢」和「同濾網任一 15 分 K 進場後 465 分鐘走勢」（日 ATR 倍數，未扣成本）。
Usage: python -X utf8 scripts/research/l5_opt_20261126/l5_beta_by_year.py
"""
import csv, sys, datetime as dt
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tearsheet_20261126"))
import ts_engine as E  # noqa
from txfcore.quotes import fast  # noqa
from txfcore.types.mctime import mc_date_to_date  # noqa
def mi(s): return int(np.datetime64(s.replace(" ", "T"), "m").astype(np.int64))
def stamp(b): return mi(dt.datetime.combine(mc_date_to_date(b.mc_date), dt.time(b.mc_time // 100, b.mc_time % 100)).strftime("%Y-%m-%d %H:%M"))
m = fast.load_minutes(E.DATA); TS, C = m.ts, m.c
D = m.daily().to_list(); W = m.weekly().to_list()
dts = np.array([stamp(b) for b in D]); wts = np.array([stamp(b) for b in W])
dh, dl, dc = (np.array([getattr(b, k) for b in D]) for k in ("high", "low", "close")); wc = np.array([b.close for b in W])
tr = np.maximum(dh[1:] - dl[1:], np.maximum(abs(dh[1:] - dc[:-1]), abs(dl[1:] - dc[:-1])))
ATR = np.full(len(D), np.nan)
for i in range(20, len(D)): ATR[i] = tr[i - 20:i].mean()
def ma(x, n, i): return x[i - n + 1:i + 1].mean() if i >= n - 1 else np.nan
yr_of = lambda t: int(str(np.datetime64(int(t), "m"))[:4])
base = {}
for i in range(int(np.searchsorted(TS, mi("2018-03-01 00:00"))), len(TS) - 1500, 15):
    t = TS[i]; j = int(np.searchsorted(dts, t, "right") - 1); w = int(np.searchsorted(wts, t, "right") - 1)
    if (dc[j] > ma(dc, 60, j)) and (wc[w] > ma(wc, 20, w)) and (wc[w] > ma(wc, 60, w)):
        base.setdefault(yr_of(t), []).append((C[i + 465] - C[i]) / ATR[j])
l5 = {}
for t in csv.DictReader((HERE / "out/l5_trades_u.csv").open(encoding="utf-8")):
    e = mi(t["entry"]); s = int(np.searchsorted(TS, e - 15, "right"))
    l5.setdefault(int(t["entry"][:4]), []).append((C[min(s + 465, len(C) - 1)] - float(t["px"])) / float(t["A"]))
print(f"{'年':>5s}{'L5筆':>6s}{'L5平均':>9s}{'對照平均':>10s}{'差':>8s}{'濾網成立比例':>13s}")
tot_bars = {}
for i in range(int(np.searchsorted(TS, mi("2018-03-01 00:00"))), len(TS) - 1500, 15):
    tot_bars[yr_of(TS[i])] = tot_bars.get(yr_of(TS[i]), 0) + 1
xs, ys = [], []
for y in range(2018, 2027):
    a = np.mean(l5.get(y, [np.nan])); b = np.mean(base.get(y, [np.nan])); share = len(base.get(y, [])) / tot_bars.get(y, 1)
    xs.append(b); ys.append(a)
    print(f"{y:>5d}{len(l5.get(y, [])):>6d}{a:>9.3f}{b:>10.3f}{a-b:>8.3f}{share:>13.1%}")
print(f"\n逐年 L5 平均 和 對照平均 的相關係數：{np.corrcoef(xs, ys)[0,1]:.2f}（9 個年度）")
