"""L3 出場第 3 輪：浮盈到停利距離 k% 後才監控三根反轉 K，成立就全部出場（規格寫死：docs/ops/l3_exit_20261203/L3_ARMREV_criteria_20261203.md）。

  E0   現行（對照；必須和 MC 報表逐筆相同）
  Wk   k ∈ {60, 70, 80}：持倉以來已收盤 15 分 K 最高價 − 進場價 ≥ k% ×（停利價 − 進場價）→ 進入監控（不再解除）；
       監控中某根 15 分 K 收盤時三根反轉 K 成立 → 下一根開盤市價全部出場（CL_ArmRev）。
反轉 K 判斷沿用第 2 輪 l3_tp_candidates.rev_signal（profit_only=False）。停利、停損、箱體結束等照舊。
不改 txfcore/ tests/ strategies/ config/ 任何檔案。

Usage: python -I scripts/research/l3_exit_20261203/l3_armrev_candidates.py [--selftest]
輸出：out/l3_armrev_candidates.json、out/l3_armrev_candidates_output.txt、out/l3_armrev_trades_W70.csv
"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import l3_exit_candidates as X  # noqa: E402
from l3_exit_candidates import E, L3, TXF, average, avg_true_range, diff_rows, mc_compat, mc_trades  # noqa: E402
from l3_tp_candidates import rev_signal  # noqa: E402
from txfcore.modules.orders import OrderSpec  # noqa: E402
from txfcore.types.orders import Decision, MarketPosition, OrderType, ProtectiveStop, Side  # noqa: E402

CANDS = {"E0": None, "W60": 0.60, "W70": 0.70, "W80": 0.80}
NEIGH = {"W60": ["W70"], "W70": ["W60", "W80"], "W80": ["W70"]}


def armed(hh, entry, tp, k):
    """持倉最高價的浮盈 ≥ k ×（停利價 − 進場價）。"""
    return hh - entry >= k * (tp - entry)


class L3Arm(L3.L3ConsolLongV110):
    def __init__(self, name):
        super().__init__()
        self.k = CANDS[name]
        self.hh, self.nbars, self.arm = 0.0, 0, False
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

        # 5. 出場（唯一改動處）
        if long_:
            if state.prev_market_position is not MarketPosition.LONG:
                self.hh, self.nbars, self.arm = d1.high[0], 1, False
            else:
                self.hh, self.nbars = max(self.hh, d1.high[0]), self.nbars + 1
            sl = tp = 0.0
            if box_active:
                sl, tp = ps.bracket.levels(bool(p["Freeze_SL_On"]), pos.entry_price, top, rng_pct,
                                           p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["SL_Pct"], p["SL_Max_Pts"],
                                           p["Target_Room_Pct"])
            specs = exits.exit_orders(box_active, forced, sl, tp)
            if self.k is not None and ps.bracket.locked:
                if not self.arm and armed(self.hh, pos.entry_price, ps.bracket.tp, self.k):
                    self.arm = True
                    self.stat["armed"] += 1
                if (self.arm and box_active and forced is None
                        and rev_signal(d1.open[2], d1.close[2], d1.open[1], d1.close[1], d1.close[0],
                                       pos.entry_price, False, self.nbars)):
                    specs = [OrderSpec("CL_ArmRev", Side.SELL, OrderType.MARKET)]
                    self.stat["fired"] += 1
            L3.emit(d, specs, L3.STRATEGY_NAME, view, state)

        if flat:
            ps.bracket.reset()
            self.arm, self.nbars = False, 0
        state.prev_market_position = pos.market_position
        return state, d


def evaluate(name):
    s = L3Arm(name)
    res = mc_compat.multi_runner(s).run(*X.feed.args)
    rows = [(E._ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, E._ts(t.exit_date, t.exit_time), t.exit_label,
             t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades if t.exit_date]
    tr_ = X.trades(rows)
    years = sorted({x["y"] for x in tr_})
    yu = {y: round(sum(x["u"] for x in tr_ if x["y"] == y), 2) for y in years}
    combo = sorted(X.L1 + [(x["exit"], x["ntd"]) for x in tr_])
    return rows, {"all": X.summ(tr_), "h1": X.summ([x for x in tr_ if x["y"] <= 2021]),
                  "h2": X.summ([x for x in tr_ if x["y"] >= 2022]), "mdd": X.mdd([x["ntd"] for x in tr_]),
                  "neg_years": sum(1 for v in yu.values() if v < 0), "year_u": yu,
                  "combo_mdd": X.mdd([x[1] for x in combo]), "exits": dict(collections.Counter(r[4] for r in rows)),
                  "stat": dict(s.stat)}


def selftest():
    assert armed(1816, 1000, 2165, 0.7)          # 12/3 規模：停利距離 1,165 × 70% ＝ 815.5 點
    assert not armed(1815, 1000, 2165, 0.7)
    assert armed(1100, 1000, 1150, 0.6) and not armed(1100, 1000, 1150, 0.7)
    assert rev_signal(100, 110, 108, 95, 97, 120, False, 3)      # 已虧也照出（不加賺錢條件）
    print("[PASS] 假資料：監控門檻、反轉 K")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    selftest()
    if "--selftest" in sys.argv:
        return 0
    res, rows_by = {}, {}
    for name in CANDS:
        rows, r = evaluate(name)
        res[name], rows_by[name] = r, rows
        if name == "E0":
            bad = diff_rows([x for x in rows if x[3] <= E.MC_END], mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
            ok = not bad and r["all"]["u_sum"] == 25.04 and r["all"]["t"] == 2.1 and r["mdd"] == -612000
            P(f"[{'PASS' if ok else 'FAIL'}] E0 對 MC 524 筆逐筆：{'相同' if not bad else bad[:3]}；"
              f"u {r['all']['u_sum']}、t {r['all']['t']}、回撤 {r['mdd']:,}")
            if not ok:
                return 1
        a = r["all"]
        P(f"{name:5s} 筆 {a['n']:3d} 勝 {a['win']:.1%} 盈虧比 {a['payoff']:.2f} 每筆 {a['exp_pts']:6.1f} "
          f"u {a['u_sum']:6.2f} t {a['t']:5.2f} | 兩段 {r['h1']['u_sum']:6.2f}／{r['h2']['u_sum']:6.2f} | "
          f"2025 {r['year_u'].get(2025, 0):5.2f} 2026 {r['year_u'].get(2026, 0):5.2f} | 回撤 {r['mdd']:>10,} | "
          f"負年 {r['neg_years']} | L1+L3 回撤 {r['combo_mdd']:>10,} | 淨 {a['ntd']:>11,}")
        P(f"      出場 {r['exits']}  {r['stat'] if r['stat'] else ''}")
    b = res["E0"]
    gate = {}
    for name in ("W60", "W70", "W80"):
        r = res[name]
        gate[name] = [r["all"]["t"] >= b["all"]["t"],
                      r["h1"]["u_sum"] > b["h1"]["u_sum"] and r["h2"]["u_sum"] > b["h2"]["u_sum"],
                      r["mdd"] >= b["mdd"], r["neg_years"] <= b["neg_years"], None, r["combo_mdd"] >= b["combo_mdd"]]
    for name in gate:
        gate[name][4] = all(gate[n][0] and gate[n][1] for n in NEIGH[name])
    P("\n判定（1 t／2 兩段／3 回撤／4 負年／5 高原／6 組合）")
    for name, g in gate.items():
        P(f"{name:5s} {''.join('過' if x else '✗' for x in g)}  {'全過' if all(g) else ''}")

    # W70 對 E0 逐筆：被反轉 K 提早出場的單，原本（E0）的結果
    e0 = {r[0]: r for r in rows_by["E0"]}
    hit = [r for r in rows_by["W70"] if r[4] == "CL_ArmRev"]
    cmp_ = [(r, e0.get(r[0])) for r in hit]
    same = [(r, o) for r, o in cmp_ if o is not None]
    gain = sum(r[7] - o[7] for r, o in same)
    by = collections.Counter(o[4] for _, o in same)
    P(f"\nW70 反轉 K 出場 {len(hit)} 筆；其中 {len(same)} 筆在 E0 有同一時間進場。這些單 E0 原本的出場：{dict(by)}；"
      f"改成反轉 K 後合計差 {gain:+,.0f} 元（大台 2 口）")
    for lab in by:
        g = [(r, o) for r, o in same if o[4] == lab]
        P(f"  原本 {lab:13s} {len(g):3d} 筆：原本合計 {sum(o[7] for _, o in g):>11,.0f} → 反轉 K {sum(r[7] for r, _ in g):>11,.0f}")
    with (HERE / "out/l3_armrev_trades_W70.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["entry", "entry_px", "armrev_exit", "armrev_px", "armrev_ntd", "e0_exit_label", "e0_exit", "e0_px", "e0_ntd"])
        for r, o in cmp_:
            w.writerow([r[0], r[2], r[3], r[5], r[7]] + ([o[4], o[3], o[5], o[7]] if o else ["", "", "", ""]))
    json.dump({"results": res, "gates": gate}, (HERE / "out/l3_armrev_candidates.json").open("w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    (HERE / "out/l3_armrev_candidates_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
