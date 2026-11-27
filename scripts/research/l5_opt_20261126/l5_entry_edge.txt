"""L5 進場點有沒有優勢：L5 每筆進場後 k 分鐘的走勢（日 ATR 倍數），
對照「同樣日線＋週線濾網、同樣時段（日盤／夜盤）下，任一 15 分 K 收盤進場」。附 t 值。
濾網只用已收盤的日 K、週 K（和 L5 讀 Data2/Data3 的 close[0] 相同口徑）。
Usage: python -X utf8 scripts/research/l5_opt_20261126/l5_entry_edge.py
"""
import csv, json, sys, datetime as dt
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
def ok(t):
    j = int(np.searchsorted(dts, t, "right") - 1); w = int(np.searchsorted(wts, t, "right") - 1)
    return j, (dc[j] > ma(dc, 60, j)) and (wc[w] > ma(wc, 20, w)) and (wc[w] > ma(wc, 60, w))
def sess(t):
    x = int(t) % 1440; hh = x // 60 * 100 + x % 60
    return "日盤" if 845 < hh <= 1345 else "夜盤"

tr_l5 = list(csv.DictReader((HERE / "out/l5_trades_u.csv").open(encoding="utf-8")))
HZ = [15, 60, 240, 465, 1440]
L5 = {s: {k: [] for k in HZ} for s in ("日盤", "夜盤", "全部")}
filt_ok = 0
for t in tr_l5:
    e = mi(t["entry"]); si = int(np.searchsorted(TS, e - 15, "right")); px = float(t["px"]); A = float(t["A"])
    j, f = ok(e); filt_ok += f
    for k in HZ:
        v = (C[min(si + k, len(C) - 1)] - px) / A
        L5[t["sess"]][k].append(v); L5["全部"][k].append(v)
B = {s: {k: [] for k in HZ} for s in ("日盤", "夜盤", "全部")}
i0 = int(np.searchsorted(TS, mi(tr_l5[0]["entry"])))
for i in range(i0, len(TS) - 1500, 15):
    j, f = ok(TS[i])
    if not f: continue
    s = sess(TS[i])
    for k in HZ:
        v = (C[i + k] - C[i]) / ATR[j]; B[s][k].append(v); B["全部"][k].append(v)
print(f"L5 進場 {len(tr_l5)} 筆，其中當下日線＋週線濾網成立 {filt_ok} 筆（核對口徑用）")
out = []
for s in ("全部", "夜盤", "日盤"):
    print(f"\n## {s}（L5 {len(L5[s][15])} 筆；對照 {len(B[s][15])} 根）")
    print(f"{'分鐘':>6s}{'L5平均':>9s}{'對照平均':>10s}{'差':>8s}{'t值':>7s}")
    for k in HZ:
        a = np.array(L5[s][k]); b = np.array(B[s][k])
        se = a.std(ddof=1) / np.sqrt(len(a)); tval = (a.mean() - b.mean()) / se
        out.append({"sess": s, "min": k, "l5": round(float(a.mean()), 4), "base": round(float(b.mean()), 4), "t": round(float(tval), 2)})
        print(f"{k:>6d}{a.mean():>9.3f}{b.mean():>10.3f}{a.mean()-b.mean():>8.3f}{tval:>7.2f}")
print("\n|t| < 2 ＝ 和隨便進場分不出差別")
(HERE / "out/l5_entry_edge.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
