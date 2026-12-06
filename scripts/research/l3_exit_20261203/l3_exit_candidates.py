"""L3 出場優化：14 格候選（規格已寫死：docs/ops/l3_exit_20261203/L3_EXIT_criteria_20261203.md）。

寫一個 L3 子類別，進場、箱體、濾網、強制出場和上架版逐行相同，只換「第 5 段出場模組」裡的停損與停利：
  E0  現行（對照；必須和上架版逐筆相同）
  A   保本：持倉最高價 − 進場價 ≥ k·R → 停損改成 進場價 + 10，停利不動
  B   移動停損：持倉最高價 − 進場價 ≥ k·R → 停損改成 持倉最高價 − m·R（只上移、不低於原停損），停利不動
  C   第二口延伸：第 1 口照現行停利（只平 1 口）；第 2 口不掛停利。第 1 口停利成交後，
      第 2 口停損改成 max(進場價 + 10, 持倉最高價 − m·R)（只上移）
共同：價格在 15 分 K 收盤時算、下一根掛單（同 MC）。持倉最高價＝持倉以來（含進場那根）已收盤 15 分 K 的最高價。
R＝上架版鎖住的停損距離（進場價 − v_Frozen_SL）。箱體結束、休市、結算、停機出場照舊（全平）。
不改 txfcore/ tests/ strategies/ config/ 任何檔案。

Usage: python -I scripts/research/l3_exit_20261203/l3_exit_candidates.py [--selftest]
輸出：out/l3_exit_candidates.json、螢幕輸出（另存 out/l3_exit_candidates_output.txt）。
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts/research/tearsheet_20261126"))
import ts_engine as E  # noqa: E402
import txfcore.strategies.l3_consollong_v110 as L3  # noqa: E402
from mc_fixture import diff_rows, mc_trades  # noqa: E402
from txfcore.indicators.core import average, avg_true_range  # noqa: E402
from txfcore.instruments.spec import TXF  # noqa: E402
from txfcore.modules.orders import OrderSpec  # noqa: E402
from txfcore.profiles import mc_compat  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.types.orders import Decision, MarketPosition, OrderType, ProtectiveStop, Side  # noqa: E402

COST_LOCK = 10.0  # 保本價 ＝ 進場價 ＋ 10 點（來回成本）

CANDS = {"E0": ("E0", None, None)}
for k in (0.75, 1.0, 1.25, 1.5, 2.0):
    CANDS[f"A_k{k}"] = ("A", k, None)
for k in (1.0, 1.5):
    for m in (0.5, 0.75, 1.0):
        CANDS[f"B_k{k}_m{m}"] = ("B", k, m)
for m in (0.5, 1.0, 1.5):
    CANDS[f"C_m{m}"] = ("C", None, m)
assert len(CANDS) == 15


def neighbours(name):
    fam, k, m = CANDS[name]
    ks = {"A": [0.75, 1.0, 1.25, 1.5, 2.0], "B": [1.0, 1.5]}.get(fam, [])
    ms = {"B": [0.5, 0.75, 1.0], "C": [0.5, 1.0, 1.5]}.get(fam, [])
    out = []
    if k is not None:
        i = ks.index(k)
        for j in (i - 1, i + 1):
            if 0 <= j < len(ks):
                out.append((fam, ks[j], m))
    if m is not None:
        i = ms.index(m)
        for j in (i - 1, i + 1):
            if 0 <= j < len(ms):
                out.append((fam, k, ms[j]))
    inv = {v: n for n, v in CANDS.items()}
    return [inv[x] for x in out]


def new_stop(fam, k, m, entry_px, R, frozen_sl, hh, contracts, tp_done):
    """回傳（停損價, 是否掛停利, 停利口數）。純函式，假資料測試用。"""
    sl = frozen_sl
    if fam == "A":
        if hh - entry_px >= k * R:
            sl = max(sl, entry_px + COST_LOCK)
        return sl, True, None
    if fam == "B":
        if hh - entry_px >= k * R:
            sl = max(sl, hh - m * R)
        return sl, True, None
    if fam == "C":
        if tp_done:
            sl = max(sl, entry_px + COST_LOCK, hh - m * R)
            return sl, False, None
        return sl, True, 1
    return sl, True, None


class L3Exit(L3.L3ConsolLongV110):
    """與上架 on_bar 相同，只有第 5 段出場的停損停利換成 new_stop()。"""

    def __init__(self, name):
        super().__init__()
        self.fam, self.k, self.m = CANDS[name]
        self.hh = 0.0        # 持倉最高價
        self.trail = 0.0     # 已上移的停損（只上不下）
        self.tp_done = False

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
                self.hh, self.trail, self.tp_done = d1.high[0], 0.0, False
            self.hh = max(self.hh, d1.high[0])
            if self.fam == "C" and pos.current_contracts == 1:
                self.tp_done = True
            sl = tp = 0.0
            if box_active:
                sl, tp = ps.bracket.levels(bool(p["Freeze_SL_On"]), pos.entry_price, top, rng_pct,
                                           p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["SL_Pct"], p["SL_Max_Pts"],
                                           p["Target_Room_Pct"])
            specs = exits.exit_orders(box_active, forced, sl, tp)
            if self.fam != "E0" and box_active and forced is None:
                R = pos.entry_price - ps.bracket.sl
                nsl, use_tp, tp_qty = new_stop(self.fam, self.k, self.m, pos.entry_price, R, ps.bracket.sl,
                                               self.hh, pos.current_contracts, self.tp_done)
                self.trail = max(self.trail, nsl)
                specs = []
                if use_tp:
                    specs.append(OrderSpec("CL_TP", Side.SELL, OrderType.LIMIT, tp, qty=tp_qty))
                specs.append(OrderSpec("CL_SL", Side.SELL, OrderType.STOP, self.trail))
            L3.emit(d, specs, L3.STRATEGY_NAME, view, state)

        if flat:
            ps.bracket.reset()
        state.prev_market_position = pos.market_position
        return state, d


feed = E.Feed("L3")


def run(name):
    res = mc_compat.multi_runner(L3Exit(name)).run(*feed.args)
    return [(E._ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, E._ts(t.exit_date, t.exit_time), t.exit_label,
             t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades if t.exit_date]


# 日 ATR(20)（已收盤；與 11/27 日線濾網研究相同）
EP = np.datetime64("1970-01-01T00:00")
M = fast.load_minutes(E.DATA)
D = M.daily()
dh, dl, dc, dts = D.h, D.l, D.c, D.ts
tr = np.maximum(dh[1:] - dl[1:], np.maximum(abs(dh[1:] - dc[:-1]), abs(dl[1:] - dc[:-1])))
ATR = np.full(len(dc), np.nan)
for i in range(20, len(dc)):
    ATR[i] = tr[i - 20:i].mean()


def mi(s):
    return int((np.datetime64(s.replace(" ", "T")) - EP).astype("timedelta64[m]").astype(np.int64))


def trades(rows):
    """同一次進場的分批出場合成一筆（C 族第 1、2 口）。"""
    T = {}
    for r in rows:
        t = T.setdefault(r[0], {"entry": r[0], "net": 0.0, "exit": r[3]})
        t["net"] += r[7]
        t["exit"] = max(t["exit"], r[3])
    out = []
    for t in sorted(T.values(), key=lambda x: x["entry"]):
        j = int(np.searchsorted(dts, mi(t["entry"]), "right") - 1)
        p = t["net"] / 400.0
        out.append({"entry": t["entry"], "exit": t["exit"], "pts": p, "u": p / ATR[j], "y": int(t["entry"][:4]),
                    "ntd": t["net"]})
    return out


def summ(tr_):
    p = np.array([t["pts"] for t in tr_])
    u = np.array([t["u"] for t in tr_])
    w = p > 0
    se = u.std(ddof=1) / np.sqrt(len(u))
    return {"n": len(tr_), "win": round(float(w.mean()), 3),
            "payoff": round(float(p[w].mean() / -p[~w].mean()), 2), "exp_pts": round(float(p.mean()), 1),
            "u_sum": round(float(u.sum()), 2), "t": round(float(u.mean() / se), 2), "ntd": round(float(sum(t["ntd"] for t in tr_)))}


def mdd(seq):
    eq = pk = dd = 0.0
    for x in seq:
        eq += x
        pk = max(pk, eq)
        dd = min(dd, eq - pk)
    return round(dd)


L1 = [(r["exit_dt"], float(r["net_ntd"])) for r in
      csv.DictReader((ROOT / "scripts/research/tearsheet_20261126/out/trades_L1_base.csv").open(encoding="utf-8"))]


def evaluate(name):
    rows = run(name)
    tr_ = trades(rows)
    years = sorted({t["y"] for t in tr_})
    yu = {y: round(sum(t["u"] for t in tr_ if t["y"] == y), 2) for y in years}
    combo = sorted(L1 + [(t["exit"], t["ntd"]) for t in tr_])
    return rows, {"all": summ(tr_), "h1": summ([t for t in tr_ if t["y"] <= 2021]),
                  "h2": summ([t for t in tr_ if t["y"] >= 2022]), "mdd": mdd([t["ntd"] for t in tr_]),
                  "neg_years": sum(1 for v in yu.values() if v < 0), "year_u": yu,
                  "combo_mdd": mdd([x[1] for x in combo]), "rows": len(rows)}


def selftest():
    """假資料：new_stop 各族的停損、停利行為。"""
    e, R, fsl = 1000.0, 60.0, 940.0
    assert new_stop("A", 1.0, None, e, R, fsl, 1059, 2, False) == (940.0, True, None)      # 未達 1R
    assert new_stop("A", 1.0, None, e, R, fsl, 1060, 2, False) == (1010.0, True, None)     # 達 1R → 保本
    assert new_stop("B", 1.0, 0.5, e, R, fsl, 1100, 2, False) == (1070.0, True, None)      # 最高 1100 − 30
    assert new_stop("B", 1.5, 0.5, e, R, fsl, 1080, 2, False) == (940.0, True, None)       # 未達 1.5R
    assert new_stop("B", 1.0, 1.0, e, R, fsl, 1060, 2, False) == (1000.0, True, None)      # 1060 − 60
    assert new_stop("C", None, 1.0, e, R, fsl, 1100, 2, False) == (940.0, True, 1)         # 第 1 口停利前
    assert new_stop("C", None, 1.0, e, R, fsl, 1100, 1, True) == (1040.0, False, None)     # 1100 − 60
    assert new_stop("C", None, 1.5, e, R, fsl, 1050, 1, True) == (1010.0, False, None)     # 保底進場 + 10
    assert neighbours("A_k0.75") == ["A_k1.0"] and neighbours("B_k1.0_m0.75") == ["B_k1.5_m0.75", "B_k1.0_m0.5", "B_k1.0_m1.0"]
    assert neighbours("C_m1.0") == ["C_m0.5", "C_m1.5"]
    print("[PASS] 假資料：new_stop 與相鄰格")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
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
            print(f"[{'PASS' if ok else 'FAIL'}] E0 對 MC 524 筆逐筆：{'相同' if not bad else bad[:3]}；"
                  f"u {r['all']['u_sum']}、t {r['all']['t']}、回撤 {r['mdd']:,}（11/27 報告 25.04／2.10／−612,000）")
            if not ok:
                return 1
        a = r["all"]
        print(f"{name:13s} 筆 {a['n']:3d} 勝 {a['win']:.1%} 盈虧比 {a['payoff']:.2f} 每筆 {a['exp_pts']:6.1f} "
              f"u {a['u_sum']:6.2f} t {a['t']:5.2f} | 兩段 {r['h1']['u_sum']:6.2f}／{r['h2']['u_sum']:6.2f} | "
              f"回撤 {r['mdd']:>10,} | 負年 {r['neg_years']} | L1+L3 回撤 {r['combo_mdd']:>10,} | 淨 {a['ntd']:>11,}")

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
        nb = neighbours(name)
        gate[name][4] = all(gate[n][0] and gate[n][1] for n in nb)
    print("\n判定（1 t／2 兩段／3 回撤／4 負年／5 高原／6 組合）")
    passed = []
    for name, g in gate.items():
        mark = "".join("過" if x else "✗" for x in g)
        allok = all(g)
        if allok:
            passed.append(name)
        print(f"{name:13s} {mark}  {'全過' if allok else ''}")
    print("\n六條全過：" + ("、".join(passed) if passed else "無 → 維持現行出場"))
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    json.dump({"results": res, "gates": gate, "passed": passed}, (out / "l3_exit_candidates.json").open("w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
