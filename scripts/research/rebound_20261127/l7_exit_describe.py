"""L7_ReboundLong｜出場描述（Willy 12/4 三項）：只量問題大小，不改策略、不算試驗。
A. 第 2 項（停損改 1 分 K）：2025–2026 每組在原版持倉中，1 分 K 收盤跌破停損線幾次、連續幾分鐘、最深多少（ATR）。
B. 第 3 項（訊號降週期）：等 60 分 K 收盤才進場，進場前反彈已經走掉多少。
C. 第 1 項（保本）：第一口獲利出場的組，整組最後還賠錢的有幾組；兩組例子。
D. 保本的實戰用途（Willy 12/4「保本的意義在哪?實戰用途?」）：第一口出場那一刻第二口還有多少風險、
   第二口後來怎麼出場、盤中跌回進場價幾組。C、D 要先跑 l7_exit_run.py（讀 l7_exit/regress、be1_*）。
對象：凍結 v0.0.11 的 78 組（12/4 停損研究原版逐筆＝v0.0.11）。
  最低點＝訊號 60 分 K（進場前 60 分鐘）的 1 分 K 最低價；最高點＝進場到最後出場之間的 1 分 K 最高價。
  進場前已反彈＝進場價 − 最低點；整段反彈＝最高點 − 最低點；已走掉比例＝進場前已反彈 ÷ 整段反彈。
執行（在專案根目錄，約 30 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_exit_describe.py
輸出：docs/research/rebound_20261127/l7_exit/break_pattern.csv、tf_wait.csv
"""
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
TR = ROOT / "docs/research/rebound_20261127/l7_stop/regress/trades.csv"
OUT = ROOT / "docs/research/rebound_20261127/l7_exit"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(RAW, skipinitialspace=True)
df.columns = [c.strip("<>") for c in df.columns]
df.index = pd.to_datetime(df.Date + " " + df.Time.str[:5], format="%Y/%m/%d %H:%M")
tr = pd.read_csv(TR, encoding="utf-8-sig")
rows, late = [], 0
for t in tr.itertuples():
    et, xt = pd.Timestamp(t.entry_time), pd.Timestamp(t.exit_time)
    sig = df.loc[et - pd.Timedelta(minutes=60): et - pd.Timedelta(minutes=1)]
    if abs(sig.Close.iloc[-1] - t.sig_close) > 1e-9:          # 60 分 K 最後一分鐘缺、晚一分鐘才看到
        sig = df.loc[et - pd.Timedelta(minutes=61): et - pd.Timedelta(minutes=2)]
        late += 1
    assert abs(sig.Close.iloc[-1] - t.sig_close) < 1e-9, (t.entry_time, "訊號 K 對不上")
    assert abs(df.loc[et, "Open"] - t.entry) < 1e-9, (t.entry_time, "進場價對不上")
    low, t_low = sig.Low.min(), sig.Low.idxmin()
    hi = df.loc[et:xt, "High"].max()
    rows.append(dict(entry_time=t.entry_time, year=et.year, entry=t.entry, low=low, low_time=str(t_low)[:16],
                     min_low_to_entry=int((et - t_low).total_seconds() // 60), before=t.entry - low, total=hi - low,
                     share=(t.entry - low) / (hi - low) if hi > low else float("nan"), net_pts=t.net_pts))
r = pd.DataFrame(rows)
r.to_csv(OUT / "tf_wait.csv", index=False, encoding="utf-8-sig")
print(f"78 組逐筆核對：訊號 K 收盤、進場價全部對上（晚一分鐘的 60 分 K {late} 組）")
for name, s in (("2025–2026", r[r.year >= 2025]), ("全部", r)):
    print(f"{name}：{len(s)} 組｜進場前已反彈（每口）中位數 {s.before.median():.0f} 點｜"
          f"佔整段反彈中位數 {100 * s.share.median():.0f}%｜最低點到進場中位數 {s.min_low_to_entry.median():.0f} 分鐘")
top = r.nlargest(5, "net_pts")
print("最賺 5 組：" + "；".join(f"{a[:16]} 最低 {b[11:]}、進場前已反彈 {c:.0f} 點（{100 * d:.0f}%）"
                               for a, b, c, d in zip(top.entry_time, top.low_time, top.before, top.share)))

# ---- A. 停損線被 1 分 K 收盤跌破的樣子（原版持倉期間：進場後下一分鐘到出場前一分鐘）----
chg = pd.read_csv(OUT / "changed_trades.csv", encoding="utf-8-sig")
hit = set(chg[chg.做法 == "現在的停損線｜1 分 K 收盤破就出"].進場時間)
br = []
for t in tr[pd.to_datetime(tr.entry_time).dt.year >= 2025].itertuples():
    et, xt = pd.Timestamp(t.entry_time), pd.Timestamp(t.exit_time)
    w = df.loc[et + pd.Timedelta(minutes=1): xt - pd.Timedelta(minutes=1)]
    below = (w.Close <= t.stop).to_numpy()
    run = best = 0
    for b in below:
        run = run + 1 if b else 0
        best = max(best, run)
    first = int(below.argmax()) + 1 if below.any() else None
    br.append(dict(entry_time=t.entry_time, net_pts=t.net_pts, stop=t.stop, atr=t.atr, n_below=int(below.sum()),
                   first_below_min=first, longest_run_min=best, depth_atr=(t.stop - w.Low.min()) / t.atr if len(w) else float("nan"),
                   changed_by_1m_stop=t.entry_time in hit))
b = pd.DataFrame(br)
b.to_csv(OUT / "break_pattern.csv", index=False, encoding="utf-8-sig")
x = b[b.n_below > 0]
print()
print(f"A. 2025–2026 共 {len(b)} 組；持倉中 1 分 K 收盤曾跌破停損線 {len(x)} 組（最後賺 {(x.net_pts > 0).sum()}、賠 {(x.net_pts <= 0).sum()}）")
for lab, g in (("最後賺錢", x[x.net_pts > 0]), ("最後賠錢", x[x.net_pts <= 0])):
    print(f"  {lab} {len(g)} 組：跌破後最長連續收在線下 中位數 {g.longest_run_min.median():.0f} 分（最短 {g.longest_run_min.min()}、最長 {g.longest_run_min.max()}）；"
          f"最深 中位數 {g.depth_atr.median():.2f} ATR（最淺 {g.depth_atr.min():.2f}、最深 {g.depth_atr.max():.2f}）")
for t in x[x.net_pts > 0].sort_values("net_pts", ascending=False).itertuples():
    print(f"  賺錢單 {t.entry_time[:16]} 淨 {t.net_pts:,.0f}：進場後 {t.first_below_min} 分第一次收破、最長連續 {t.longest_run_min} 分、最深 {t.depth_atr:.2f} ATR")

# ---- C. 保本（第 1 項）：2025–2026 第一口獲利出場、會啟動保本的組，整組最後還賠錢的有幾組；兩組例子 ----
E = OUT
lg0 = pd.read_csv(E / "regress" / "exit_legs.csv", encoding="utf-8-sig")
t0 = pd.read_csv(E / "regress" / "trades.csv", encoding="utf-8-sig").set_index("entry_time")
h = lg0[lg0.name == "HM_MAHalf"].set_index("entry_time")
act = [k for k in h.index if pd.Timestamp(k).year >= 2025 and h.price[k] > t0.entry[k]]
print()
print(f"C. 2025–2026 共 {int((pd.to_datetime(t0.index).year >= 2025).sum())} 組；第一口獲利出場（會啟動保本）{len(act)} 組")
OPT = [("regress", "原版（沒有保本）"), ("be1_s", "進場價｜盤中碰到"), ("be1_c", "進場價｜1 分 K 收盤"), ("be1_60", "進場價｜60 分 K 收盤"),
       ("beW_s", "整組不賠｜盤中碰到"), ("beW_c", "整組不賠｜1 分 K 收盤"), ("beW_60", "整組不賠｜60 分 K 收盤")]
for tag, lab in OPT:
    v = pd.read_csv(E / tag / "trades.csv", encoding="utf-8-sig").set_index("entry_time").net_pts.reindex(act)
    print(f"  {lab}：這 {len(act)} 組合計 {v.sum():,.0f} 點；整組最後還賠錢 {(v < 0).sum()} 組（最多賠 {min(0, v.min()):,.0f} 點）")
for k in ("2026-10-15 17:01:00", "2026-11-16 21:01:00"):
    e, p1 = t0.entry[k], h.price[k]
    rest = lg0[(lg0.entry_time == k) & (lg0.name != "HM_MAHalf")]
    w = df.loc[pd.Timestamp(h.time[k]): pd.Timestamp(rest.time.iloc[-1]) - pd.Timedelta(minutes=1)]
    nets = {lab: pd.read_csv(E / tag / "trades.csv", encoding="utf-8-sig").set_index("entry_time").net_pts.get(k) for tag, lab in OPT}
    print(f"  例 {k[:16]}：進場 {e:,.0f}｜第一口 {str(h.time[k])[11:16]} 出在 {p1:,.0f}（每口 +{p1 - e:,.0f}）｜保本價：進場價 {e:,.0f}、整組不賠 {2 * e - p1:,.0f}"
          f"｜第二口原本 {str(rest.time.iloc[-1])[5:16]} {rest.name.iloc[-1]} 出在 {rest.price.iloc[-1]:,.0f}，之前最低 {w.Low.min():,.0f}")
    print("     各做法整組淨點：" + "；".join(f"{a} {b:,.0f}" for a, b in nets.items()))

# ---- D. 保本的實戰用途：第一口獲利出場那一刻，第二口還有多少風險；第二口後來怎麼出場；盤中跌回進場價幾組 ----
NM = {"HM_Target": "打到目標", "HM_LowBreak": "跌破前一根低點", "HM_CloseStop": "收盤停損", "HM_Flat": "收盤清倉", "HM_Invalid": "失效"}
f0 = lambda x: f"{x:,.0f}".replace("-", "−")  # noqa: E731
b60 = pd.read_csv(E / "be1_60" / "trades.csv", encoding="utf-8-sig").set_index("entry_time").net_pts
act_all = [k for k in h.index if h.price[k] > t0.entry[k]]
print()
print("D. 保本的實戰用途（每口＝點數、未扣滑價；整組淨點＝2 口、扣滑價每口每邊 5 點）")
print(f"  保本（進場價＋60 分 K 收盤）和原版的組差異：原版有、保本沒有 {len(set(t0.index) - set(b60.index))} 組；保本有、原版沒有 {len(set(b60.index) - set(t0.index))} 組")
for lab, keys in (("2025–2026", act), ("全部 2018–2026（參考）", act_all)):
    rs = []
    for k in keys:
        e, p1, stp = t0.entry[k], h.price[k], t0.stop[k]
        r2 = lg0[(lg0.entry_time == k) & (lg0.name != "HM_MAHalf")].iloc[-1]
        w = df.loc[pd.Timestamp(h.time[k]): pd.Timestamp(r2["time"]) - pd.Timedelta(minutes=1)]
        rs.append(dict(k=k, lock1=p1 - e, risk2=e - stp, out2=r2["name"], leg2=r2["price"] - e,
                       flip=(p1 - e) + (stp - e) - 20 < 0, touch=bool((w.Low <= e).any()), c1=bool((w.Close <= e).any()),
                       net=t0.net_pts[k], net60=b60.get(k, float("nan"))))
    d = pd.DataFrame(rs)
    print(f"  {lab}：第一口獲利出場 {len(d)} 組")
    print(f"    第一口賺（每口）中位數 {f0(d.lock1.median())}（{f0(d.lock1.min())}～{f0(d.lock1.max())}）；"
          f"第二口離停損線（每口）中位數 {f0(d.risk2.median())}（{f0(d.risk2.min())}～{f0(d.risk2.max())}）")
    print(f"    第二口離停損線比第一口賺的多：{int((d.risk2 > d.lock1).sum())} 組；第二口剛好停在停損線、扣滑價後整組變賠：{int(d.flip.sum())} 組")
    print(f"    整組最後賠錢：原版 {int((d.net < 0).sum())} 組；保本（進場價＋60 分 K 收盤）{int((d.net60 < 0).sum())} 組")
    for a, g in d.groupby("out2"):
        print(f"    第二口原版 {NM.get(a, a)}：{len(g)} 組，出在進場價之上 {int((g.leg2 > 0).sum())} 組，合計（每口）{f0(g.leg2.sum())}")
    print(f"    第二口最後沒賺（出在進場價或以下）：{int((d.leg2 <= 0).sum())} 組：" + "、".join(k[:16] for k in d.k[d.leg2 <= 0]))
    print(f"    第一口合計（每口）{f0(d.lock1.sum())}；第二口合計（每口）{f0(d.leg2.sum())}")
    tt = d[d.touch]
    print(f"    第一口出場後，第二口盤中跌回進場價 {len(tt)} 組（1 分 K 收盤在進場價以下 {int(d.c1.sum())} 組）；"
          f"這 {len(tt)} 組最後打到目標 {int((tt.out2 == 'HM_Target').sum())} 組、第二口最後賺錢 {int((tt.leg2 > 0).sum())} 組")
    chg = d[d.net60.isna() | ((d.net - d.net60).abs() > 1e-9)]
    print("    保本（進場價＋60 分 K 收盤）動到：" + ("；".join(f"{a[:16]} {f0(b)}→{f0(c)}" for a, b, c in zip(chg.k, chg.net, chg.net60)) or "無"))
shutil.copyfile(__file__, str(__file__) + ".txt")
