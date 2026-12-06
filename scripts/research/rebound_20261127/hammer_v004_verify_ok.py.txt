"""Hammer_Long v0.0.4「照做」項目的獨立驗證（不引用 hammer_v004_ref.py 的任何程式）。
做法：自己從 1 分 K 重組 60 分 K、自己算每個條件，再拿「實際成交」逐筆核對，正反兩個方向都查：
  正向＝每一筆成交都符合規則；反向＝規則該觸發的地方都有成交、不該觸發的地方沒有成交。
成交來源二選一：
  mc  ＝ MC 策略回測績效報告 .xls 的「交易明細」（Willy 自己跑的報表）
  ref ＝ hammer_v004_ref.py 輸出的 trades.csv＋exit_legs.csv（用來驗參數改值）
執行（在專案根目錄）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v004_verify_ok.py mc "<1分K檔>" "<MC報表.xls>" start=2020-01-01
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v004_verify_ok.py ref "<1分K檔>" docs/research/rebound_20261127/hammer_v004/<tag> WickMult=3
預期最後一行：VERIFY 全部通過（0 項不通過）
輸出：docs/research/rebound_20261127/hammer_v004/verify_ok/<tag>/ 的 per_trade.csv、held_bars.csv、unentered_signals.csv
"""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

P = dict(EntryQty=2, WaveLen=5, FadeDropPct=0.37632523647990723, TrendLen=20, TrendShift=5, TrendMode=0,
         VolLen=14, VolMult=1.5, CandleColor=2, WickMult=2.0, UpperMaxRatio=1.0, MinBody=1.0, MaxLowerWick=0.0,
         StopFrac=0.3333333, StopMode=0, LowBreakFrom=2, MoveBar=2, BlockMinutes=60, start="", tag="")
mode, min_file, src = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
for a in sys.argv[4:]:
    k, v = a.split("=", 1)
    P[k] = v if isinstance(P[k], str) else float(v) if isinstance(P[k], float) else int(v)
tag = P["tag"] or (mode if mode == "mc" else src.name)
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/research/rebound_20261127/hammer_v004/verify_ok" / tag
OUT.mkdir(parents=True, exist_ok=True)

# ---------- 1 分 K ----------
df = pd.read_csv(min_file, skipinitialspace=True)
df.columns = [c.strip("<>") for c in df.columns]
df["ts"] = pd.to_datetime(df.Date + " " + df.Time.str[:5], format="%Y/%m/%d %H:%M")
if P["start"]:
    df = df[df.ts >= pd.Timestamp(P["start"])]
mod = df.ts.dt.hour * 60 + df.ts.dt.minute
x = np.where((mod > 525) & (mod <= 825), mod - 525, np.where(mod > 900, mod - 900, np.where(mod <= 300, mod + 540, -1)))
outside = int((x < 0).sum())
df = df[x > 0].reset_index(drop=True)
x = x[x > 0]
BM = P["BlockMinutes"]
df["end"] = df.ts + pd.to_timedelta(np.ceil(x / BM) * BM - x, unit="m")
TS = df.ts.to_numpy()
O1, L1 = df.Open.to_numpy(float), df.Low.to_numpy(float)

# ---------- 自己重組的週期 K（Data2） ----------
b = df.groupby("end", sort=True).agg(o=("Open", "first"), h=("High", "max"), l=("Low", "min"),
                                     c=("Close", "last"), v=("TotalVolume", "sum")).reset_index()
b["body"] = (b.c - b.o).abs()
b["lower"] = b[["o", "c"]].min(axis=1) - b.l
b["upper"] = b.h - b[["o", "c"]].max(axis=1)
b["c1"], b["cw"] = b.c.shift(1), b.c.shift(P["WaveLen"])
b["down"] = b.c1 < b.cw
b["drop"] = 100 * (b.cw - b.c1) / b.cw
tn = b.c.shift(1).rolling(P["TrendLen"]).sum()
b["trend_now"], b["trend_old"] = tn, tn.shift(P["TrendShift"])
b["trend_ok"] = (P["TrendMode"] == 2) | ((P["TrendMode"] == 0) & (b.trend_now <= b.trend_old)) | (
    (P["TrendMode"] == 1) & (b.trend_now > b.trend_old))
b["volratio"] = b.v / b.v.shift(1).rolling(P["VolLen"]).median()
b["color_ok"] = True if P["CandleColor"] == 0 else (b.c > b.o) if P["CandleColor"] == 1 else (b.c < b.o)
b["ok_body"] = b.body >= P["MinBody"]
b["ok_lower"] = b.lower >= P["WickMult"] * b.body
b["ok_upper"] = b.upper <= P["UpperMaxRatio"] * b.body
b["ok_maxwick"] = (P["MaxLowerWick"] <= 0) | (b.lower <= P["MaxLowerWick"])
b["hammer"] = b.ok_body & b.color_ok & b.ok_lower & b.ok_upper & b.ok_maxwick
b["raw"] = b.down & (b["drop"] > P["FadeDropPct"]) & b.trend_ok & b.hammer & (b.volratio >= P["VolMult"])
b["stop"] = np.trunc(b[["o", "c"]].min(axis=1) - b.lower * P["StopFrac"])
b["seen"] = np.searchsorted(TS, b.end.to_numpy(), "left")  # 第一根時間 >= 這根收盤的 1 分 K
emod = b.end.dt.hour * 60 + b.end.dt.minute
b["last_of_session"] = emod.isin([825, 300])
b["run"] = (b.down & ~b.down.shift(1, fill_value=False)).cumsum()  # 連續下跌條件成立的同一段＝同一波
WARM = max(P["TrendLen"] + P["TrendShift"], P["VolLen"], P["WaveLen"]) + 2
END = b.end.to_numpy()
NB = len(b)

# ---------- 實際成交 ----------
groups = {}  # entry_ts -> dict(price, qty, legs=[(name, ts, price, qty)])
if mode == "mc":
    t = pd.read_excel(src, sheet_name="交易明細", header=None).iloc[3:]
    cur = None
    for r in t.itertuples(index=False):
        if not isinstance(r[2], str):
            continue
        when = pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5])
        if r[2].startswith("進入"):
            cur = groups.setdefault(when, dict(price=float(r[6]), qty=0, legs=[]))
            cur["qty"] += int(r[7])
            if cur["price"] != float(r[6]):
                sys.exit("同一進場時間出現不同價格")
        else:
            cur["legs"].append((r[3], when, float(r[6]), int(r[7])))
else:
    tr = pd.read_csv(src / "trades.csv", encoding="utf-8-sig", parse_dates=["entry_time"])
    lg = pd.read_csv(src / "exit_legs.csv", encoding="utf-8-sig", parse_dates=["entry_time", "time"])
    for r in tr.itertuples():
        groups[r.entry_time] = dict(price=float(r.entry), qty=0, legs=[])
    for r in lg.itertuples():
        g = groups[r.entry_time]
        g["legs"].append((r.name, r.time, float(r.price), int(r.qty)))
    for g in groups.values():
        g["qty"] = sum(q for *_, q in g["legs"])
for g in groups.values():  # 同名同時間合併
    m = {}
    for n, w, p, q in g["legs"]:
        key = (n, w, p)
        m[key] = m.get(key, 0) + q
    g["legs"] = sorted([(n, w, p, q) for (n, w, p), q in m.items()], key=lambda z: z[1])

# ---------- 逐筆核對 ----------
checks = {}  # 項目 -> [檢查次數, 不通過次數, 說明]


def chk(key, ok, note=""):
    c = checks.setdefault(key, [0, 0, []])
    c[0] += 1
    if not ok:
        c[1] += 1
        c[2].append(note)


for key in ("A3 槌子：實體下限", "A3 槌子：上引線 ≤ 倍數×實體", "A4 下引線 ≥ 倍數×實體", "F9 下引線不超過上限",
            "A6 進場時間＝訊號 K 收盤後下一根 1 分 K", "A6 進場價＝該 1 分 K 開盤", "A6 進場口數",
            "C1 停損價算式（收盤停損成交反推）", "C2 第1根收盤≤停損→全出", "C3 第2根收盤≤停損→全出",
            "C2/C3 反向：第1、2根收盤>停損就沒有收盤停損單", "B2 第2根起收盤≤前一根最低→全出",
            "B2 反向：沒破前低就沒有破前低單／第1根不檢查", "D1 第2根盤中破、收盤收回→停損改第2根最低",
            "D1 反向：沒改停損就沒有盤中停損單", "F6 收盤才停損（盤中破、收盤收回時不出場）",
            "F3 訊號 K 全部符合下引線倍數", "F4 訊號 K 全部符合趨勢設定", "進場 K 是獨立重算的完整訊號"):
    checks[key] = [0, 0, []]

rows, held_rows, cross = [], [], []
ent_sig = {}
for et, g in sorted(groups.items()):
    sig = int(np.searchsorted(END, np.datetime64(et), "left")) - 1
    s = b.iloc[sig]
    ent_sig[sig] = et
    tagt = str(et)
    chk("進場 K 是獨立重算的完整訊號", bool(s.raw), tagt)
    chk("A3 槌子：實體下限", bool(s.ok_body), tagt)
    chk("A3 槌子：上引線 ≤ 倍數×實體", bool(s.ok_upper), tagt)
    chk("A4 下引線 ≥ 倍數×實體", bool(s.ok_lower), tagt)
    chk("F3 訊號 K 全部符合下引線倍數", s.lower >= P["WickMult"] * s.body, tagt)
    chk("F4 訊號 K 全部符合趨勢設定", bool(s.trend_ok), tagt)
    chk("F9 下引線不超過上限", bool(s.ok_maxwick), tagt)
    ei = int(s.seen) + 1
    chk("A6 進場時間＝訊號 K 收盤後下一根 1 分 K", TS[ei] == np.datetime64(et), tagt)
    chk("A6 進場價＝該 1 分 K 開盤", O1[ei] == g["price"], tagt)
    chk("A6 進場口數", g["qty"] == P["EntryQty"], tagt)
    legs = g["legs"]
    final = max(w for _, w, _, _ in legs)
    names = "+".join(f"{n}x{q}" for n, _, _, q in legs)
    stop = float(s.stop)
    active, moved, moved_from, matched = stop, False, None, 0
    invalid = any(n == "HM_Invalid" for n, *_ in legs)
    pierce_hold = 0
    j = sig + 1
    while not invalid and j < NB and END[j] < np.datetime64(final):
        k = j - sig
        h = b.iloc[j]
        si = int(h.seen)
        smod = pd.Timestamp(TS[si]).hour * 60 + pd.Timestamp(TS[si]).minute
        fill_ts = pd.Timestamp(TS[si + 1])
        at = [(n, p, q) for n, w, p, q in legs if w == fill_ts]
        remain = g["qty"] - sum(q for _, w, _, q in legs if w < fill_ts)
        in_flat = (819 <= smod <= 825) or (294 <= smod <= 300)
        gap = (TS[si] - TS[si - 1]) / np.timedelta64(1, "m") > 60  # 這根 K 要到下一盤第一分鐘才看得到（例：結算日 13:30 收盤）
        verdict = "續抱"
        if in_flat or gap:
            verdict = "跨盤才看到，下一盤開盤清倉" if gap else "清倉時段"
            if gap:
                chk("發現：持倉跨盤（清倉時段沒有 K 棒）", any(n == "HM_Flat" and q == remain for n, p, q in at),
                    f"{tagt} 沒有清掉")
                cross.append(f"{tagt} → {fill_ts} 才清倉")
        elif h.c <= active:
            verdict = "收盤停損"
            ok = any(n == "HM_CloseStop" and q == remain and p == O1[si + 1] for n, p, q in at)
            matched += ok
            chk({1: "C2 第1根收盤≤停損→全出", 2: "C3 第2根收盤≤停損→全出"}.get(k, "C4 第3根以後收盤≤停損→全出（原文沒寫）"),
                ok, f"{tagt} 第{k}根")
            chk("C1 停損價算式（收盤停損成交反推）", ok, f"{tagt} 第{k}根")
        else:
            if k <= 2:
                chk("C2/C3 反向：第1、2根收盤>停損就沒有收盤停損單", not any(n == "HM_CloseStop" for n, _, _ in at),
                    f"{tagt} 第{k}根")
            if k >= P["LowBreakFrom"] and h.c <= b.l.iloc[j - 1]:
                verdict = "破前低"
                ok = any(n == "HM_LowBreak" and q == remain and p == O1[si + 1] for n, p, q in at)
                matched += ok
                chk("B2 第2根起收盤≤前一根最低→全出", ok, f"{tagt} 第{k}根")
            else:
                chk("B2 反向：沒破前低就沒有破前低單／第1根不檢查", not any(n == "HM_LowBreak" for n, _, _ in at),
                    f"{tagt} 第{k}根")
                if h.l <= stop and h.c > stop:
                    pierce_hold += 1
                    chk("F6 收盤才停損（盤中破、收盤收回時不出場）", True)
                if k == P["MoveBar"] and h.l <= stop and h.c > stop:
                    active, moved, moved_from = float(h.l), True, si + 1
                    verdict = f"停損改到 {active:.0f}"
        held_rows.append(dict(entry=et, bar_no=k, bar_end=h.end, o=h.o, h=h.h, l=h.l, c=h.c, prev_low=b.l.iloc[j - 1],
                              stop_before=stop if not moved or verdict.startswith("停損改") else active,
                              verdict=verdict, exits_next_min="+".join(f"{n}x{q}@{p:.0f}" for n, p, q in at)))
        j += 1
    n_cs = sum(1 for n, *_ in legs if n in ("HM_CloseStop", "HM_LowBreak"))
    if n_cs != matched:
        chk("收盤停損／破前低單都有對應到規則", False, f"{tagt} 有 {n_cs} 筆、對到 {matched} 筆")
    else:
        chk("收盤停損／破前低單都有對應到規則", True)
    stop_legs = [(w, p, q) for n, w, p, q in legs if n == "HM_Stop"]
    d1 = ""
    if moved:
        f_i = int(np.searchsorted(TS, np.datetime64(final), "left"))
        hit = [i for i in range(moved_from, f_i + 1) if L1[i] <= active]
        if hit:
            i = hit[0]
            remain = g["qty"] - sum(q for _, w, _, q in legs if w < pd.Timestamp(TS[i]))
            ok = any(w == pd.Timestamp(TS[i]) and p == min(O1[i], active) and q == remain for w, p, q in stop_legs)
            d1 = f"改到 {active:.0f}，{pd.Timestamp(TS[i])} 觸價"
        else:
            ok = not stop_legs
            d1 = f"改到 {active:.0f}，之後沒觸價"
        chk("D1 第2根盤中破、收盤收回→停損改第2根最低", ok, f"{tagt} {d1}")
    elif P["StopMode"] == 0:
        chk("D1 反向：沒改停損就沒有盤中停損單", not stop_legs, tagt)
    rows.append(dict(entry=et, sig_bar_end=s.end, o=s.o, h=s.h, l=s.l, c=s.c, body=s.body, lower=s.lower, upper=s.upper,
                     lower_div_body=round(s.lower / s.body, 2) if s.body else math.nan,
                     upper_div_body=round(s.upper / s.body, 2) if s.body else math.nan,
                     stop=stop, entry_price=g["price"], min_open=O1[ei], exits=names, final_exit=final,
                     intrabar_pierce_but_held=pierce_hold, d1=d1))

# ---------- 反向：有訊號卻沒進場的，都要有理由 ----------
un = []
sig_runs = {int(b.run.iloc[sg]): sg for sg in sorted(ent_sig, reverse=True)}
spans = [(np.datetime64(et), np.datetime64(max(w for _, w, _, _ in g["legs"]))) for et, g in groups.items()]
for i in np.flatnonzero(b.raw.to_numpy()):
    if i in ent_sig:
        continue
    e = END[i]
    why = ""
    if i < WARM:
        why = "資料開頭暖機"
    elif b.last_of_session.iloc[i]:
        why = "每盤最後一根（H3）"
    elif any(a <= e < z for a, z in spans):
        why = "當時有持倉"
    elif any(b.run.iloc[sg] == b.run.iloc[i] and sg < i for sg in ent_sig):
        why = "同一波已進場過（B3）"
    un.append(dict(bar_end=b.end.iloc[i], reason=why or "沒有理由"))
    chk("反向：有訊號沒進場的都有理由", bool(why), str(b.end.iloc[i]))

pd.DataFrame(rows).to_csv(OUT / "per_trade.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(held_rows).to_csv(OUT / "held_bars.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(un).to_csv(OUT / "unentered_signals.csv", index=False, encoding="utf-8-sig")

print(f"來源：{mode}｜{src.name}｜1 分 K {len(df):,} 根（時段外剔除 {outside}）｜重組 K {NB:,} 根｜進場 {len(groups)} 組")
print("參數：", {k: v for k, v in P.items() if k not in ("start", "tag")})
bad = 0
for k, (n, f, notes) in checks.items():
    state = "沒有案例" if n == 0 else "通過" if f == 0 else "不通過"
    bad += f > 0
    print(f"{state}｜{k}｜檢查 {n} 次、不符 {f} 次" + ("｜" + "；".join(notes[:5]) if f else ""))
r = pd.DataFrame(un)
if len(r):
    print("有訊號沒進場：", r.reason.value_counts().to_dict())
if cross:
    print("持倉跨盤：", "；".join(cross))
print("輸出：", OUT)
print(f"VERIFY {'全部通過' if bad == 0 else '有不通過'}（{bad} 項不通過）")
sys.exit(1 if bad else 0)
