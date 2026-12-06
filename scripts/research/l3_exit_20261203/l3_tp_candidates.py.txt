"""L3 停利放低＋反轉 K 出場：10 格候選（規格已寫死：docs/ops/l3_exit_20261203/L3_TP_criteria_20261203.md）。

L3 子類別：進場、箱體、濾網、強制出場和上架版逐行相同，只換「第 5 段出場」：
  E0  現行（對照；必須和上架版、MC 報表逐筆相同）
  T   停利＝進場＋（箱頂 − 進場）× pct%，pct ∈ {80, 75, 70, 60}（只改出場用的比例；進場計畫仍用 90）
  S   起跌點＝進場前最近 N 根已收盤 60 分 K 最高價（在訊號根收盤時記下）；
      停利＝min（現行停利, 起跌點 − b·R）；低於進場＋1R 就用現行停利。N ∈ {4, 8} × b ∈ {0, 0.5}
  R   三根反轉 K（15 分 K、三根都在進場後收盤）：第1根紅（收>開）；第2根綠（收<開）且收 < 第1根開；
      第3根收 < 第1根開 → 第4根開盤市價出場（CL_Rev）。R_profit：第3根收盤 > 進場價才出；R_any：不論賺賠。
停損、箱體結束、休市、結算、停機照舊。不改 txfcore/ tests/ strategies/ config/ 任何檔案。
指標計算（u、t、兩段、回撤、L1＋L3 組合）直接沿用 l3_exit_candidates.py（12/3 出場研究同一套）。

Usage: python -I scripts/research/l3_exit_20261203/l3_tp_candidates.py [--selftest]
輸出：out/l3_tp_candidates.json、out/l3_tp_candidates_output.txt（同螢幕）
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import l3_exit_candidates as X  # noqa: E402  （載入時會讀資料與 L1 交易）
from l3_exit_candidates import E, L3, TXF, average, avg_true_range, diff_rows, mc_compat, mc_trades  # noqa: E402
from txfcore.modules.orders import OrderSpec  # noqa: E402
from txfcore.types.orders import Decision, MarketPosition, OrderType, ProtectiveStop, Side  # noqa: E402

CANDS = {"E0": ("E0", None, None)}
for pct in (80, 75, 70, 60):
    CANDS[f"T{pct}"] = ("T", pct, None)
for n in (4, 8):
    for b in (0.0, 0.5):
        CANDS[f"S{n}_{b}"] = ("S", n, b)
CANDS["R_profit"] = ("R", True, None)
CANDS["R_any"] = ("R", False, None)
assert len(CANDS) == 11


def neighbours(name):
    fam, a, b = CANDS[name]
    inv = {v: k for k, v in CANDS.items()}
    if fam == "T":
        ps = [80, 75, 70, 60]
        i = ps.index(a)
        return [inv[("T", ps[j], None)] for j in (i - 1, i + 1) if 0 <= j < len(ps)]
    if fam == "S":
        return [inv[("S", 8 if a == 4 else 4, b)], inv[("S", a, 0.5 if b == 0.0 else 0.0)]]
    if fam == "R":
        return [inv[("R", not a, None)]]
    return []


def s_target(tp_cur, pivot, b, R, entry):
    """S 族停利：min（現行停利, 起跌點 − b·R）；低於進場＋1R 用現行停利。"""
    t = min(tp_cur, pivot - b * R)
    return tp_cur if t < entry + R else t


def rev_signal(o1, c1, o2, c2, c3, entry, profit_only, nbars):
    """三根反轉 K（第1根 o1/c1、第2根 o2/c2、第3根收盤 c3）；nbars＝持倉以來已收盤的 15 分 K 根數。"""
    if nbars < 3:
        return False
    ok = c1 > o1 and c2 < o2 and c2 < o1 and c3 < o1
    return ok and (c3 > entry or not profit_only)


class L3TP(L3.L3ConsolLongV110):
    """與上架 on_bar 相同，只有第 5 段出場換掉。"""

    def __init__(self, name):
        super().__init__()
        self.fam, self.a, self.b = CANDS[name]
        self.piv = {}
        self.nbars = 0
        self.tp_s = None
        self.stat = collections.Counter()

    def on_bar(self, view, state):
        entry, exits = L3.entry, L3.exits
        p, ps = self.config.params, state.per_session
        d1, d2, d3, pos, d = view.data1, view.data2, view.data3, view.position, Decision()
        mbb = self.max_bars_back
        if d2 is None or d3 is None or len(d1) < mbb or len(d2) < mbb or len(d3) < mbb:
            state.prev_market_position = pos.market_position
            return state, d
        t, dte = view.mc_time, view.mc_date
        long_ = pos.market_position is MarketPosition.LONG
        flat = pos.market_position is MarketPosition.FLAT
        close = d1.close[0]

        ps.box.update(d2, int(p["Lookback_Bars"]), p["Range_Shrink_Rate"])
        atr = avg_true_range(d1, int(p["ATR_Length"]))
        rng_pct = L3.prev_day_range_pct(d3.high[1], d3.low[1], d3.close[1])
        box_active = ps.box.valid
        btm, top = ps.box.btm, ps.box.top
        qualified = box_active and atr > 0 and (top - btm) >= p["Qual_ATR_Mult"] * atr

        holiday, registry_expired, settle = L3.calendar_flags(dte, t, p["Registry_Valid_Until"], self.static_settlement)
        kill = L3.is_killed(p["Manual_Kill_Switch"], self.config.mc_manual_kill_switch)
        forced = L3.forced_exit("CL", kill, registry_expired, holiday, settle, t,
                                p["Holiday_Flat_Time"], p["Settlement_Flat_Time"]) if long_ else None

        trend_up = d2.close[0] > average(d2.close, int(p["MA_Len"]))
        daily_ok = (d3.close[0] > average(d3.close, int(p["Daily_MA_Fast"]))
                    or d3.close[0] > average(d3.close, int(p["Daily_MA_Slow"])))
        allowed = (trend_up and daily_ok and not holiday and not settle and not kill
                   and not L3.opening_block(t, p["Open_Block_End"])
                   and not (bool(p["Night_Only"]) and L3.night_only_block(t)))

        if box_active:
            if qualified and not long_:
                d.protective = ProtectiveStop(
                    strategy=L3.STRATEGY_NAME, per_contract=True, signal_date=dte, signal_time=t,
                    distance=entry.engine_stop_distance(close, rng_pct, p["Stop_Day_Pct"], p["Stop_Min_Pts"],
                                                        p["SL_Pct"], p["SL_Max_Pts"]))
            if flat:
                o = entry.entry_order(allowed, qualified, close, btm, top, p["Entry_Zone_Pct"], rng_pct,
                                      p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["Target_Room_Pct"], p["Min_RR"])
                if o:
                    L3.emit(d, [o], L3.STRATEGY_NAME, view, state)
                    # 訊號根收盤時記下起跌點（只用已收盤的 60 分 K）
                    self.piv = {n: max(d2.high[i] for i in range(n)) for n in (4, 8)}

        # 5. 出場（唯一改動處）
        if long_:
            first = state.prev_market_position is not MarketPosition.LONG
            self.nbars = 1 if first else self.nbars + 1
            room = self.a if self.fam == "T" else p["Target_Room_Pct"]
            sl = tp = 0.0
            if box_active:
                sl, tp = ps.bracket.levels(bool(p["Freeze_SL_On"]), pos.entry_price, top, rng_pct,
                                           p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["SL_Pct"], p["SL_Max_Pts"], room)
                if self.fam == "S":
                    if first or self.tp_s is None:
                        R = pos.entry_price - sl
                        self.tp_s = s_target(tp, self.piv[self.a], self.b, R, pos.entry_price)
                        self.stat["S_changed" if self.tp_s < tp else "S_kept"] += 1
                    tp = self.tp_s
            specs = exits.exit_orders(box_active, forced, sl, tp)
            if (self.fam == "R" and box_active and forced is None
                    and rev_signal(d1.open[2], d1.close[2], d1.open[1], d1.close[1], d1.close[0],
                                   pos.entry_price, self.a, self.nbars)):
                specs = [OrderSpec("CL_Rev", Side.SELL, OrderType.MARKET)]
                self.stat["R_fired"] += 1
            L3.emit(d, specs, L3.STRATEGY_NAME, view, state)

        if flat:
            ps.bracket.reset()
            self.tp_s = None
            self.nbars = 0
        state.prev_market_position = pos.market_position
        return state, d


def evaluate(name):
    s = L3TP(name)
    res = mc_compat.multi_runner(s).run(*X.feed.args)
    rows = [(E._ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, E._ts(t.exit_date, t.exit_time), t.exit_label,
             t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades if t.exit_date]
    tr_ = X.trades(rows)
    years = sorted({x["y"] for x in tr_})
    yu = {y: round(sum(x["u"] for x in tr_ if x["y"] == y), 2) for y in years}
    combo = sorted(X.L1 + [(x["exit"], x["ntd"]) for x in tr_])
    exits_ = collections.Counter(r[4] for r in rows)
    return rows, {"all": X.summ(tr_), "h1": X.summ([x for x in tr_ if x["y"] <= 2021]),
                  "h2": X.summ([x for x in tr_ if x["y"] >= 2022]), "mdd": X.mdd([x["ntd"] for x in tr_]),
                  "neg_years": sum(1 for v in yu.values() if v < 0), "year_u": yu,
                  "combo_mdd": X.mdd([x[1] for x in combo]), "exits": dict(exits_), "stat": dict(s.stat)}


def selftest():
    e, R = 1000.0, 60.0
    assert s_target(1200, 1150, 0.0, R, e) == 1150          # 起跌點低於現行 → 用起跌點
    assert s_target(1200, 1150, 0.5, R, e) == 1120          # 再減 0.5R
    assert s_target(1200, 1250, 0.0, R, e) == 1200          # 起跌點高於現行 → 現行
    assert s_target(1200, 1050, 0.0, R, e) == 1200          # 低於進場＋1R → 現行
    assert s_target(1200, 1060, 0.0, R, e) == 1060          # 剛好＝進場＋1R → 可用
    # 紅、綠跌破第1根開、第3根收仍低於第1根開
    assert rev_signal(100, 110, 108, 95, 97, 90, True, 3)
    assert not rev_signal(100, 110, 108, 95, 97, 98, True, 3)    # 第3根收 97 ≤ 進場 98 → R_profit 不出
    assert rev_signal(100, 110, 108, 95, 97, 98, False, 3)       # R_any 照出
    assert not rev_signal(100, 110, 108, 101, 97, 90, True, 3)   # 第2根沒收破第1根開
    assert not rev_signal(100, 99, 108, 95, 97, 90, True, 3)     # 第1根不是紅
    assert not rev_signal(100, 110, 94, 95, 97, 90, True, 3)     # 第2根不是綠
    assert not rev_signal(100, 110, 108, 95, 100, 90, True, 3)   # 第3根收沒低於第1根開
    assert not rev_signal(100, 110, 108, 95, 97, 90, True, 2)    # 進場後不到 3 根
    assert neighbours("T80") == ["T75"] and neighbours("T70") == ["T75", "T60"]
    assert neighbours("S4_0.0") == ["S8_0.0", "S4_0.5"] and neighbours("R_any") == ["R_profit"]
    print("[PASS] 假資料：s_target、rev_signal、相鄰格")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    selftest()
    if "--selftest" in sys.argv:
        return 0
    res = {}
    for name in CANDS:
        rows, r = evaluate(name)
        res[name] = r
        if name == "E0":
            mc = [x for x in rows if x[3] <= E.MC_END]
            bad = diff_rows(mc, mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
            ok = not bad and r["all"]["u_sum"] == 25.04 and r["all"]["t"] == 2.1 and r["mdd"] == -612000
            P(f"[{'PASS' if ok else 'FAIL'}] E0 對 MC 524 筆逐筆：{'相同' if not bad else bad[:3]}；"
              f"u {r['all']['u_sum']}、t {r['all']['t']}、回撤 {r['mdd']:,}（基準 25.04／2.10／−612,000）")
            if not ok:
                return 1
        a = r["all"]
        P(f"{name:9s} 筆 {a['n']:3d} 勝 {a['win']:.1%} 盈虧比 {a['payoff']:.2f} 每筆 {a['exp_pts']:6.1f} "
          f"u {a['u_sum']:6.2f} t {a['t']:5.2f} | 兩段 {r['h1']['u_sum']:6.2f}／{r['h2']['u_sum']:6.2f} | "
          f"回撤 {r['mdd']:>10,} | 負年 {r['neg_years']} | L1+L3 回撤 {r['combo_mdd']:>10,} | 淨 {a['ntd']:>11,}")
        P(f"          出場 {r['exits']}  {r['stat'] if r['stat'] else ''}")

    b = res["E0"]
    gate = {}
    for name, r in res.items():
        if name == "E0":
            continue
        g1 = r["all"]["t"] >= b["all"]["t"]
        g2 = r["h1"]["u_sum"] > b["h1"]["u_sum"] and r["h2"]["u_sum"] > b["h2"]["u_sum"]
        g3 = r["mdd"] >= b["mdd"]
        g4 = r["neg_years"] <= b["neg_years"]
        g6 = r["combo_mdd"] >= b["combo_mdd"]
        gate[name] = [g1, g2, g3, g4, None, g6]
    for name in gate:
        gate[name][4] = all(gate[n][0] and gate[n][1] for n in neighbours(name))
    P("\n判定（1 t／2 兩段／3 回撤／4 負年／5 高原／6 組合）")
    passed = []
    for name, g in gate.items():
        allok = all(g)
        if allok:
            passed.append(name)
        P(f"{name:9s} {''.join('過' if x else '✗' for x in g)}  {'全過' if allok else ''}")
    P("\n逐年 u（E0 與各格）")
    years = sorted(b["year_u"])
    P("格子      " + " ".join(f"{y:>6d}" for y in years))
    for name, r in res.items():
        P(f"{name:9s} " + " ".join(f"{r['year_u'].get(y, 0):6.2f}" for y in years))
    P("\n六條全過：" + ("、".join(passed) if passed else "無 → 維持現行停利與出場"))
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    json.dump({"results": res, "gates": gate, "passed": passed}, (out / "l3_tp_candidates.json").open("w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    (out / "l3_tp_candidates_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
