"""11/23–11/25 L2/L4/L6 進出場條件診斷（只讀 txfcore，不改）。
Usage: python -X utf8 scripts/research/week_check_20261125/entry_diag.py "<TXF1 1 分鐘.txt>"
"""
import datetime as dt, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from txfcore.quotes import fast
from txfcore.profiles import mc_compat
from txfcore.indicators.core import avg_true_range, lowest, highest, average
from txfcore.modules.gates.basic import calendar_flags, in_window
from txfcore.modules.gates.trend_filter import below_ma
from txfcore.strategies.l2_trendshort_v110 import L2TrendShortV110
from txfcore.strategies.l4_consolshort_v110 import L4ConsolShortV110

P = sys.argv[1]
D0, END = 1261123, (1261125, 2359)
m = fast.load_minutes(P)

# ---------------- L2 ----------------
L2ROWS = []
class L2Diag(L2TrendShortV110):
    def on_bar(self, view, state):
        state, d = super().on_bar(view, state)
        if view.mc_date >= D0:
            p, ps, b = self.config.params, state.per_session, view.data1
            atr = avg_true_range(b, p["ATR_Len"]); dcl = lowest(b.low, p["DC_Len"], offset=1)
            thr = dcl - atr * p["C0_ATR_Filter"]
            hol, reg, st = calendar_flags(view.mc_date, view.mc_time, p["Registry_Valid_Until"], True)
            hh = highest(b.high, p["Crash_Lookback"]); c = b.close[0]
            L2ROWS.append(dict(t=f"{view.mc_date} {view.mc_time:04d}", c=c, thr=thr, gapC=c - thr,
                wk_ok=ps.wk.ok, wk_sma=(ps.wk.total / ps.wk.n if ps.wk.count else 0), wk_last=ps.wk.closes[1],
                zl_fall=ps.zl.falling, zl_dz=ps.zl.val - ps.zl.prev, zl_below=ps.zl.below_ema, zl_de=ps.zl.val - ps.zl.ema,
                gates=not hol and not st, pos=view.position.market_position.name,
                pause=ps.skip.pause_active, skip=ps.skip.skip_run,
                cr_atrpct=atr / c * 100, cr_drop=(1 - c / hh) * 100, cr_body=(b.open[0] - c) / atr))
        return state, d

r2 = mc_compat.single_runner(L2Diag()).run(m.between(1180910, END).bars(60).to_list())
p2 = L2TrendShortV110().config.params
print("=== L2 60分 每根 (bear_sig = wk_ok & C<DClow[1]-0.45ATR & ZLEMA下彎 & ZLEMA<EMA) ===")
print(f"參數 DC={p2['DC_Len']} ATR={p2['ATR_Len']} k={p2['C0_ATR_Filter']} ZL={p2['ZLEMA_Len']}/{p2['ZLEMA_Lag']} WkSMA={p2['WkSMA_Len']}；暴跌：ATR%>={p2['Crash_ATRPct_Min']} 跌幅>={p2['Crash_Drop_Pct']}% 實體>={p2['Crash_Body_ATR']}ATR 且 wk_ok=False")
print(f"週線：最近週五收盤={L2ROWS[0]['wk_last']:.0f} 13週SMA={L2ROWS[0]['wk_sma']:.1f} wk_ok={L2ROWS[0]['wk_ok']}")
print("time          close   thr(DC-0.45ATR) C-thr  zlFall dZL   zl<ema  ZL-EMA  gates pause skip | crATR% crDrop% crBody")
for r in L2ROWS:
    print(f"{r['t']}  {r['c']:7.0f} {r['thr']:8.0f} {r['gapC']:7.0f}  {str(r['zl_fall'])[0]} {r['zl_dz']:7.1f}  {str(r['zl_below'])[0]} {r['zl_de']:8.1f}  {str(r['gates'])[0]}  {str(r['pause'])[0]} {str(r['skip'])[0]} | {r['cr_atrpct']:.2f} {r['cr_drop']:5.2f} {r['cr_body']:5.2f}")
best = min(L2ROWS, key=lambda r: r["gapC"])
print(f"通道最接近：{best['t']} C={best['c']:.0f} thr={best['thr']:.0f} 差 {best['gapC']:.0f} 點；同根 zlFall={best['zl_fall']} zl<ema={best['zl_below']}")
both = [r for r in L2ROWS if r["zl_fall"] and r["zl_below"]]
print(f"ZLEMA 兩條件同時成立根數：{len(both)}/{len(L2ROWS)}" + (f"；其中最接近通道 {min(both,key=lambda r:r['gapC'])['t']} 差 {min(both,key=lambda r:r['gapC'])['gapC']:.0f}" if both else ""))
bc = max(L2ROWS, key=lambda r: r["cr_drop"])
print(f"暴跌最接近：{bc['t']} 跌幅 {bc['cr_drop']:.2f}% ATR% {bc['cr_atrpct']:.2f} 實體 {bc['cr_body']:.2f}ATR")

# ---------------- L4 ----------------
L4ROWS = []
class L4Diag(L4ConsolShortV110):
    def on_bar(self, view, state):
        state, d = super().on_bar(view, state)
        if view.mc_date >= D0 and view.data2 is not None and len(view.data2) >= 100:
            p, ps = self.config.params, state.per_session
            d1, d2, d3 = view.data1, view.data2, view.data3
            fast_ = average(d3.close, p["Daily_FastMA_Len"])
            a = d3.close[0] > ps.daily.slow and ps.daily.slow >= ps.daily.slow_prev
            atr = avg_true_range(d1, p["ATR_Length"])
            L4ROWS.append(dict(t=f"{view.mc_date} {view.mc_time:04d}", c=d1.close[0], h=d1.high[0],
                pos=view.position.market_position.name, cool=ps.cooldown.bars_since_exit,
                trend=below_ma(d2.close, p["Weekly_MA_Len"]), c60=d2.close[0], ma60=average(d2.close, p["Weekly_MA_Len"]),
                macro=(a or fast_ > ps.daily.slow), dclose=d3.close[0], slow=ps.daily.slow, fast=fast_,
                box=ps.box.valid, top=ps.box.top, btm=ps.box.btm, trap=ps.trap.active,
                spring=d1.close[0] - (ps.box.top - atr * p["i_Buffer_ATR_Mult"]) if ps.box.valid else None,
                night=bool(p["Night_Block_On"]) and in_window(view.mc_time, 200, 500),
                orders=[o.label for o in d.orders]))
        return state, d

r4 = mc_compat.multi_runner(L4Diag()).run(*(lambda s: (s.bars(15).to_list(), s.bars(60).to_list(), s.daily("last").to_list()))(m.between(1190102, END)))
print("\n=== L4 15分 每根 (進場 = 空手 & 冷卻>=8 & 60分C<MA48 & 非日線多頭 & 箱有效 & 誘多區 & C<箱頂-0.4ATR & 非02-05) ===")
print("time         pos   close  cool trendDn(C60/MA48)  macroBlk(dC/slow/fast)  box top/btm  trap  C-springLine  orders")
for r in L4ROWS:
    sp = f"{r['spring']:7.0f}" if r["spring"] is not None else "   -   "
    print(f"{r['t']} {r['pos'][:5]:5} {r['c']:6.0f} {r['cool']:4d}  {str(r['trend'])[0]}({r['c60']:.0f}/{r['ma60']:.0f})  {str(r['macro'])[0]}({r['dclose']:.0f}/{r['slow']:.0f}/{r['fast']:.0f})  {str(r['box'])[0]} {r['top']:.0f}/{r['btm']:.0f}  {str(r['trap'])[0]} {sp}  {','.join(r['orders'])}{' NIGHT' if r['night'] else ''}")
print("L4 本週交易：", [(t.entry_date, t.entry_time, t.entry_label, t.entry_price, t.exit_date, t.exit_time, t.exit_label, t.exit_price) for t in r4.trades if t.entry_date >= D0])

# ---------------- L6 ----------------
from txfcore.quotes.history import MC12MinuteSource
from txfcore.strategies import s16_s_v1_26 as s16
import test_port_l6_v100 as T6
prm = T6._params()
bars = s16.aggregate_5m(MC12MinuteSource(P, validate=False).stream(), dt.datetime(2019, 1, 1), dt.datetime(2026, 11, 26, 5, 0))
sig = []
r6 = s16.run(bars, prm, s16.holiday_tail(T6.LIVE), settle_shift=s16.settle_shift(T6.LIVE), on_signal=lambda i, mp: sig.append((i, mp)))
print("\n=== L6 參數 ===")
for k in ("ZLEMA_Fast", "ZLEMA_Slow", "ATR_Len", "StopATRMult", "SL_Pct", "MinSlope_Rate", "MaxHold_Pct", "M8_Form", "MaxHoldingBars",
          "Struct_On", "Struct_Trigger_Pct", "Struct_Lookback", "Struct_UseClose", "Struct_Buffer_Pts", "BE_On", "ReEntry_On", "QuickStop_On"):
    print(f"  {k}={prm.get(k)}")
C = [b.c for b in bars]; H = [b.h for b in bars]; L = [b.l for b in bars]
fl, sl = int((prm["ZLEMA_Fast"] - 1) / 2), int((prm["ZLEMA_Slow"] - 1) / 2)
kf, ks = 2 / (prm["ZLEMA_Fast"] + 1), 2 / (prm["ZLEMA_Slow"] + 1)
zf = zs = None; ZF, ZS = [], []
for i in range(len(bars)):
    if i < max(fl, sl):
        ZF.append(None); ZS.append(None); continue
    pf, pss = 2 * C[i] - C[i - fl], 2 * C[i] - C[i - sl]
    zf = pf if zf is None else zf + kf * (pf - zf); zs = pss if zs is None else zs + ks * (pss - zs)
    ZF.append(zf); ZS.append(zs)
idx = {b.dt: i for i, b in enumerate(bars)}
def atr(i):
    n = int(prm["ATR_Len"]); return sum(max(H[j], C[j - 1]) - min(L[j], C[j - 1]) for j in range(i - n + 1, i + 1)) / n
print("（ZLEMA 自算起點與引擎不同，暖機後應收斂；以引擎 on_signal 為準）")
sig_i = {i for i, _ in sig}
for t in [x for x in r6.trades if x.entry_dt >= dt.datetime(2026, 11, 23)]:
    i = t.sig_i; b = bars[i]
    el = (b.dt - bars[i - 1].dt).seconds // 60
    slope = (C[i - 1] - C[i]) / C[i] * 100 / el
    a = atr(i)
    print(f"\n[L6] 訊號根 {b.dt:%m/%d %H:%M} C={C[i]:.0f} 引擎死叉合格={i in sig_i}; ZLf[1]={ZF[i-1]:.1f} ZLs[1]={ZS[i-1]:.1f} -> ZLf={ZF[i]:.1f} ZLs={ZS[i]:.1f}; "
          f"斜率={slope:.4f}%/分 (門檻>{prm['MinSlope_Rate']}); ATR={a:.1f}")
    ep = t.entry_px
    sl_lvl = min(ep + a * prm["StopATRMult"], ep + ep * prm["SL_Pct"] / 100) if prm["SL_Pct"] > 0 else ep + a * prm["StopATRMult"]
    print(f"     進場 {t.entry_dt:%m/%d %H:%M} {t.entry_label} @{ep:.0f}（進場根 ATR={atr(idx[t.entry_dt]):.1f}）; SL≈{ep+atr(idx[t.entry_dt])*prm['StopATRMult']:.0f} / pct {ep*(1+prm['SL_Pct']/100):.0f}; "
          f"TimeStop_Pct 限價={ep*(1-prm['MaxHold_Pct']/100):.1f}; Struct 啟動需最大浮盈>={ep*prm['Struct_Trigger_Pct']/100:.0f}")
    print(f"     出場 {t.exit_dt:%m/%d %H:%M} {t.exit_label} @{t.exit_px:.0f}  ({ep - t.exit_px:+.0f} 點)")
    for j in range(idx[t.entry_dt] - 1, idx[t.exit_dt] + 1):
        print(f"       5m {bars[j].dt:%m/%d %H:%M} O{bars[j].o:.0f} H{bars[j].h:.0f} L{bars[j].l:.0f} C{bars[j].c:.0f}")

# 1 分原始資料核對
print("\n=== 1 分 K 原始檔核對 ===")
raw = {}
with open(P, encoding="utf-8", errors="ignore") as f:
    for line in f:
        if not line.startswith("2026/11/2"):
            continue
        s = line.split(",")
        raw[dt.datetime.strptime(s[0] + " " + s[1][:5], "%Y/%m/%d %H:%M")] = tuple(float(x) for x in s[2:6])
def win(a, b):
    ks = [k for k in raw if a <= k <= b]
    return min(raw[k][2] for k in ks), max(raw[k][1] for k in ks), raw[min(ks)][0], raw[max(ks)][3], len(ks)
for a, b, note in [("2026-11-24 22:41", "2026-11-24 22:50", "SS 22:45 根開→22:50 SL"),
                   ("2026-11-24 23:11", "2026-11-24 23:55", "SS 23:15→23:50"),
                   ("2026-11-25 09:56", "2026-11-25 10:05", "SS 10:00→10:05")]:
    A, B = dt.datetime.fromisoformat(a), dt.datetime.fromisoformat(b)
    lo, hi, o, c, n = win(A, B)
    print(f"{note}: 1分 {a}..{b} 共{n}根 開{o:.0f} 高{hi:.0f} 低{lo:.0f} 收{c:.0f}")
for k in sorted(raw):
    if dt.datetime(2026, 11, 24, 22, 40) <= k <= dt.datetime(2026, 11, 24, 23, 55):
        print(f"   {k:%H:%M} O{raw[k][0]:.0f} H{raw[k][1]:.0f} L{raw[k][2]:.0f} C{raw[k][3]:.0f}")
