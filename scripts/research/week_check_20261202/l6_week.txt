"""L6_MACrossShort V1.0.0（上架版）11/23–12/2 進出場＋12/1–12/2 每根進場條件（只讀 txfcore，不改）。
Usage: python -X utf8 scripts/research/week_check_20261202/l6_week.py "<TXF1 1 分鐘.txt>"
引擎：txfcore/strategies/l6_macrossshort_v100（MC 11/22 報表 145 筆逐筆相同）。
診斷版 on_bar 與上架組裝檔逐行相同，只多記錄；程式最後 assert 兩者交易逐筆相同。
"""
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.quotes.bars5 import aggregate_5m
from txfcore.quotes.history import MC12MinuteSource
from txfcore.strategies import l6_macrossshort_v100 as m
from txfcore.modules.entries import ma_cross_short as entry
from txfcore.modules.gates.l6_session import calendar
from txfcore.modules.signals.l6_engine import run_short
from txfcore.modules.signals.l6_signals import atr, slope_pass

P = sys.argv[1]
WEEK0 = dt.datetime(2026, 11, 23)
DIAG0 = dt.datetime(2026, 12, 1, 8, 0)
ROWS = []


class Diag(m.L6Script):
    def on_bar(self, i, cb, mp, entry_px):          # 與 L6Script.on_bar 相同，只多 ROWS.append
        p, b, C = self.p, self.bars[i], self.C
        t = b.mc_time
        registry_expired, holiday, settle = calendar(b, p, self.holidays, self.shift)
        self.z.update(C, i, p["ZLEMA_Fast"], p["ZLEMA_Slow"])
        self.sess.update(self.bars, i, cb, p)
        gap_block, last_block = self.sess.gap_block(p), self.sess.last_block(p)
        tail_ok = self.sess.tail_ok(t, p)
        death, golden = self.z.death, self.z.golden
        self.re.update(self.prev_mp, mp, golden, not self.z.fast_below, death)
        a = atr(self.H, self.L, C, i, int(p["ATR_Len"]))
        if mp == -1:
            self.re.last_entry = entry_px
        self.xit.on_bar(mp, entry_px, a, cb, self.re.is_reentry, p)
        guard = entry.guard_distance(a, C[i], p) if mp >= 0 else None
        sp = slope_pass(self.bars, C, i, cb, p["MinSlope_Rate"])
        bull = self.kb.bull_now(p, self.O, self.H, self.L, C, i, self.sess.bars_in_sess)
        dc_gate = (not bull) and death and sp
        kill = bool(p["Manual_Kill_Switch"])
        common = (tail_ok and not settle and not holiday and not registry_expired
                  and not kill and not gap_block and not last_block)
        tod_ok = self.tod.check_and_store(t, a, C[i], mp == 0 and dc_gate, p)
        orders = self.re.entry_orders(p, mp, dc_gate, common, tod_ok, self.z.fast_below, sp, not bull, C[i])
        if mp == -1:
            orders += self.xit.exit_orders(p, entry_px=entry_px, C=C, i=i, cb=cb, t=t, kill=kill,
                                           registry_expired=registry_expired, holiday=holiday, settle=settle,
                                           golden=golden)
        if b.dt >= DIAG0:
            tm = lambda x: x // 100 * 60 + x % 100          # 與 slope_pass 相同：除以和前一根相隔的實際分鐘
            el = tm(b.mc_time) - tm(self.bars[i - 1].mc_time)
            el = el + 1440 if el <= 0 else el
            rate = ((C[i - 1] - C[i]) / C[i] * 100) / el if C[i] else 0.0
            ROWS.append(dict(t=b.dt, c=C[i], mp=mp, zf=self.z.zf, zs=self.z.zs, death=death, golden=golden,
                             below=self.z.fast_below, rate=rate, sp=sp, bull=bull, tail=tail_ok, settle=settle,
                             el=el, prev=self.bars[i - 1].dt,
                             hol=holiday, reg=registry_expired, gap=gap_block, last=last_block, tod=tod_ok,
                             armed=self.re.armed, orders=[o.label for o in orders]))
        self.sess.end_bar()
        self.prev_mp = mp
        return orders, guard


src = lambda: MC12MinuteSource(P, validate=False).stream()
bars = aggregate_5m(src(), dt.datetime(2019, 1, 1), dt.datetime(2026, 12, 31))
print(f"資料最後一根 5 分 K：{bars[-1].dt:%Y-%m-%d %H:%M}（共 {len(bars)} 根）")
p = m.load_params()
hol, shift = m.calendar_tables(m.CONFIG["pla"])
ref = m.run(bars).trades
res = run_short(bars, Diag(bars, p, hol, shift)).trades
key = lambda t: (t.entry_dt, t.entry_label, t.exit_dt, t.exit_label, t.entry_px, t.exit_px)
assert [key(t) for t in ref] == [key(t) for t in res], "診斷版和上架組裝檔交易不同"
print(f"診斷版＝上架組裝檔：{len(ref)} 筆逐筆相同")
print(f"參數：ZLEMA {p['ZLEMA_Fast']:.0f}/{p['ZLEMA_Slow']:.0f}、MinSlope_Rate {p['MinSlope_Rate']}、"
      f"TOD_Gate_Days {p['TOD_Gate_Days']:.0f} Q {p['TOD_Gate_Q']}")

print("\n=== 11/23 起的交易（微台 1 口點數；MC 2 口口徑另見 net_ntd） ===")
for t in [x for x in ref if x.entry_dt >= WEEK0 or (x.exit_dt and x.exit_dt >= WEEK0)]:
    pts = t.entry_px - t.exit_px
    print(f"  進 {t.entry_dt:%m/%d %H:%M} {t.entry_label:17} @{t.entry_px:.0f} → 出 {t.exit_dt:%m/%d %H:%M} "
          f"{t.exit_label:20} @{t.exit_px:.0f}  {pts:+.0f} 點  net_ntd {t.net_ntd:+,.0f}")
last = ref[-1]
print(f"最後一筆出場 {last.exit_dt:%m/%d %H:%M}；資料結束時持倉：{'無（空手）' if last.exit_dt else '有'}")

print("\n=== 12/1 08:45 起每根 5 分 K（進場要：死叉 且 斜率過 且 非偏多型態 → 再過時段／TOD 門檻） ===")
print("時間         收盤   部位 ZLf      ZLs      死叉 金叉 快<慢 斜率%/分  斜率過 偏多 尾盤可 結算 TOD 再進待命 下單")
for r in ROWS:
    print(f"{r['t']:%m/%d %H:%M} {r['c']:6.0f} {r['mp']:3d} {r['zf']:8.1f} {r['zs']:8.1f}  "
          f"{'Y' if r['death'] else '.'}    {'Y' if r['golden'] else '.'}    {'Y' if r['below'] else '.'}  "
          f"{r['rate']:+.4f}   {'Y' if r['sp'] else '.'}     {'Y' if r['bull'] else '.'}    {'Y' if r['tail'] else '.'}     "
          f"{'Y' if r['settle'] else '.'}   {'Y' if r['tod'] else '.'}   {'Y' if r['armed'] else '.'}   {','.join(r['orders'])}")
d = [r for r in ROWS if r["death"]]
print(f"\n12/1–12/2 死亡交叉根數：{len(d)}" + "".join(
    f"\n  {r['t']:%m/%d %H:%M} 收 {r['c']:.0f}，前一根 {r['prev']:%m/%d %H:%M} 收 {r['c'] * (1 + r['rate'] * r['el'] / 100):.0f}，相隔 {r['el']} 分；"
    f"斜率 {r['rate']:+.4f}%/分（門檻 > {p['MinSlope_Rate']}）→ {'過' if r['sp'] else '不過'}；偏多型態 {r['bull']}；下單 {r['orders'] or '無'}"
    for r in d))
up = sum(1 for r in ROWS if not r["below"])
print(f"快線在慢線之上的根數：{up}/{len(ROWS)}（在上面時才可能出現死叉）")
