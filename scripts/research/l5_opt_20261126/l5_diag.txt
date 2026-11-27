"""L5 拆解：虧在哪裡（腿、出場、時段、同箱重複進場、波動），以及進場點本身有沒有優勢。
單位 u ＝ 每口淨損益（點）÷ 進場時已收盤的日 ATR(20)。成本 MC 口徑（已含在 net）。
輸入：體檢的 L5 逐筆（trades_L5_base.csv，2018-03 起；2024-12-16 前是 Python 推論）＋合併 1 分 K。
Usage: python -X utf8 scripts/research/l5_opt_20261126/l5_diag.py
"""
import csv, json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tearsheet_20261126"))
import ts_engine as E  # noqa
from txfcore.quotes import fast  # noqa
from txfcore.types.mctime import mc_date_to_date  # noqa
import datetime as dt

def mi(s): return int(np.datetime64(s.replace(" ", "T"), "m").astype(np.int64))
m = fast.load_minutes(E.DATA)
TS, H, L, C = m.ts, m.h, m.l, m.c
days = m.daily().to_list()
dts = np.array([mi(dt.datetime.combine(mc_date_to_date(b.mc_date), dt.time(b.mc_time // 100, b.mc_time % 100)).strftime("%Y-%m-%d %H:%M")) for b in days])
dh, dl, dc = (np.array([getattr(b, k) for b in days]) for k in ("high", "low", "close"))
tr = np.maximum(dh[1:] - dl[1:], np.maximum(abs(dh[1:] - dc[:-1]), abs(dl[1:] - dc[:-1])))
ATR = np.full(len(days), np.nan)
for i in range(20, len(days)): ATR[i] = tr[i - 20:i].mean()
V = ATR / dc * 100
REG = np.full(len(days), -1)
for i in range(770, len(days)):
    r = float((V[i - 750:i] <= V[i]).mean()); REG[i] = 0 if r <= 1/3 else 1 if r <= 2/3 else 2
MA60 = np.full(len(days), np.nan)
for i in range(59, len(days)): MA60[i] = dc[i - 59:i + 1].mean()

# ---- 交易（同一筆進場的分批列合併） ----
rows = list(csv.DictReader((E.OUT / "trades_L5_base.csv").open(encoding="utf-8")))
T = {}
for r in rows:
    k = (r["entry_dt"], r["entry_label"])
    t = T.setdefault(k, {"entry": r["entry_dt"], "leg": "Bot" if r["entry_label"].endswith("Bot") else "Mid",
                         "px": float(r["entry_px"]), "net": 0.0, "exits": [], "last": r["exit_dt"]})
    t["net"] += float(r["net_ntd"]); t["exits"].append(r["exit_label"].replace("_Bot", "").replace("_Mid", ""))
    t["last"] = max(t["last"], r["exit_dt"])
TR = sorted(T.values(), key=lambda t: t["entry"])
for t in TR:
    j = int(np.searchsorted(dts, mi(t["entry"]), "right") - 1)
    t["A"], t["reg"], t["V"] = float(ATR[j]), int(REG[j]), float(V[j])
    t["p"] = t["net"] / 400.0                       # 2 口大台 → 每口點數
    t["u"] = t["p"] / t["A"]
    t["y"] = int(t["entry"][:4])
    hh = int(t["entry"][11:13]) * 100 + int(t["entry"][14:16])
    t["sess"] = "日盤" if 845 < hh <= 1345 else "夜盤"
    t["exit"] = t["exits"][-1] if len(t["exits"]) == 1 else "分批→" + t["exits"][-1]
    s = int(np.searchsorted(TS, mi(t["entry"]) - 15, "right")); e = int(np.searchsorted(TS, mi(t["last"]), "right"))
    t["mfe"] = (H[s:e].max() - t["px"]) / t["A"]; t["mae"] = (t["px"] - L[s:e].min()) / t["A"]
    t["si"] = s
# 同箱重複進場：同一腿、同一價、10 天內 → 同一個箱子
prev = {}
for t in TR:
    key = (t["leg"], round(t["px"], 1)); d0 = mi(t["entry"])
    if key in prev and d0 - prev[key][0] < 10 * 1440:
        t["nth"] = prev[key][1] + 1
    else:
        t["nth"] = 1
    prev[key] = (d0, t["nth"])

def grp(f, label):
    g = defaultdict(list)
    for t in TR: g[f(t)].append(t)
    out = []
    print(f"\n## {label}")
    print(f"{'組':18s}{'筆':>5s}{'u合計':>8s}{'u平均':>8s}{'勝率':>7s}{'淨利(大台2口)':>15s}")
    for k in sorted(g, key=str):
        us = [t["u"] for t in g[k]]
        o = {"k": str(k), "n": len(us), "u_sum": round(sum(us), 2), "u_mean": round(float(np.mean(us)), 3),
             "win": round(float(np.mean([u > 0 for u in us])), 3), "net": round(sum(t["net"] for t in g[k]))}
        out.append(o)
        print(f"{str(k):18s}{o['n']:>5d}{o['u_sum']:>8.2f}{o['u_mean']:>8.3f}{o['win']:>7.1%}{o['net']:>15,}")
    return out

R = {"n_trades": len(TR), "u_sum": round(sum(t["u"] for t in TR), 2), "net": round(sum(t["net"] for t in TR))}
print(f"L5 交易 {R['n_trades']} 筆（分批合併後），u 合計 {R['u_sum']}，淨利 {R['net']:,}")
R["by_year"] = grp(lambda t: t["y"], "逐年")
R["by_leg"] = grp(lambda t: t["leg"], "腿（Bot 箱底、Mid 中線）")
R["by_exit"] = grp(lambda t: t["exit"], "最後出場方式")
R["by_sess"] = grp(lambda t: t["sess"], "進場時段")
R["by_nth"] = grp(lambda t: min(t["nth"], 4), "同一箱第幾次進場（4＝4 次以上）")
R["by_reg"] = grp(lambda t: ["未定", "低", "中", "高"][t["reg"] + 1], "波動狀態（過去 750 日排名）")
R["by_leg_year"] = grp(lambda t: f"{t['leg']}-{t['y']}", "腿×年")

# ---- 進場點本身：進場後 k 分鐘的走勢（ATR 倍數）對照「同樣濾網下任一 15 分 K 進場」 ----
HZ = [15, 60, 240, 465, 1440]
def fwd(si, px, A, k): return (C[min(si + k, len(C) - 1)] - px) / A
ent = {k: [fwd(t["si"], t["px"], t["A"], k) for t in TR] for k in HZ}
# 對照組：2018-03 以後每根 15 分 K 收盤，且前一日收盤 > 日 MA60（L5 的日線濾網；週線濾網未加，對照組較寬）
i0 = int(np.searchsorted(TS, mi(TR[0]["entry"])))
base = {k: [] for k in HZ}
for i in range(i0, len(TS) - 1500, 15):
    j = int(np.searchsorted(dts, TS[i], "right") - 1)
    if not (dc[j] > MA60[j]): continue
    for k in HZ: base[k].append((C[i + k] - C[i]) / ATR[j])
print("\n## 進場後走勢（ATR 倍數，未扣成本）：L5 進場 vs 同日線濾網下隨便進場")
print(f"{'分鐘':>6s}{'L5平均':>9s}{'對照平均':>10s}{'差':>8s}{'L5筆':>6s}{'對照筆':>8s}")
R["fwd"] = []
for k in HZ:
    a, b = float(np.mean(ent[k])), float(np.mean(base[k]))
    R["fwd"].append({"min": k, "l5": round(a, 3), "base": round(b, 3)})
    print(f"{k:>6d}{a:>9.3f}{b:>10.3f}{a-b:>8.3f}{len(ent[k]):>6d}{len(base[k]):>8d}")
cost = 10 / np.mean([t["A"] for t in TR])
print(f"來回成本 10 點 ≈ {cost:.3f} 個日 ATR（以 L5 進場時平均 ATR 計）")

# ---- 出場效率 ----
print("\n## 浮盈與浮虧（ATR 倍數）")
mfe = np.array([t["mfe"] for t in TR]); mae = np.array([t["mae"] for t in TR]); u = np.array([t["u"] for t in TR])
for lab, mask in (("賺錢單", u > 0), ("虧錢單", u <= 0)):
    print(f"{lab}: {mask.sum()} 筆，MFE 中位 {np.median(mfe[mask]):.2f}、MAE 中位 {np.median(mae[mask]):.2f}、u 中位 {np.median(u[mask]):.3f}")
lose_was_up = int(((u <= 0) & (mfe >= 0.5)).sum())
print(f"虧錢單中曾經浮盈 ≥ 0.5 ATR 的：{lose_was_up} 筆，這些的 u 合計 {u[(u<=0)&(mfe>=0.5)].sum():.2f}")
R["lose_was_up_05"] = lose_was_up
(HERE / "out/l5_diag.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
with (HERE / "out/l5_trades_u.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f); w.writerow(["entry", "leg", "px", "net", "p", "A", "u", "reg", "sess", "exit", "nth", "mfe", "mae"])
    for t in TR: w.writerow([t["entry"], t["leg"], t["px"], round(t["net"]), round(t["p"], 1), round(t["A"], 1), round(t["u"], 3), t["reg"], t["sess"], t["exit"], t["nth"], round(t["mfe"], 3), round(t["mae"], 3)])
