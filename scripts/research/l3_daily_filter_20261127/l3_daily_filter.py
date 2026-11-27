"""L3 日線濾網換定義（規格：docs/ops/l3_daily_filter_20261127/L3_DAILY_criteria_20261127.md，跑之前寫死）。
寫一個 L3 子類別，覆寫 on_bar（複製原本的，只改 daily_ok 那一行），跑 D0–D5 與高原鄰居。
不改 txfcore/ tests/ strategies/ config/ 任何檔案。
Usage: python -X utf8 scripts/research/l3_daily_filter_20261127/l3_daily_filter.py
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts/research/tearsheet_20261126"))
import ts_engine as E  # noqa: E402
import txfcore.strategies.l3_consollong_v110 as L3  # noqa: E402
from txfcore.indicators.core import average, avg_true_range  # noqa: E402
from txfcore.instruments.spec import TXF  # noqa: E402
from txfcore.profiles import mc_compat  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.types.orders import Decision, MarketPosition, ProtectiveStop  # noqa: E402

assert L3.DEFAULT_PARAMS["Daily_MA_Fast"] == 20 and L3.DEFAULT_PARAMS["Daily_MA_Slow"] == 60


def daily_rule(kind, fast_n=20, slow_n=60, lag=5):
    """回傳 f(d3) -> bool。kind: D0..D5。"""
    if kind == "D0":
        return lambda d3: d3.close[0] > average(d3.close, fast_n) or d3.close[0] > average(d3.close, slow_n)
    if kind == "D1":
        return lambda d3: d3.close[0] > average(d3.close, slow_n)
    if kind == "D2":
        return lambda d3: d3.close[0] > average(d3.close, fast_n)
    if kind == "D3":
        return lambda d3: d3.close[0] > average(d3.close, fast_n) and d3.close[0] > average(d3.close, slow_n)
    if kind == "D4":
        return lambda d3: average(d3.close, fast_n) > average(d3.close, fast_n, lag)
    if kind == "D5":
        return lambda d3: True
    raise ValueError(kind)


class L3Daily(L3.L3ConsolLongV110):
    """與上架 on_bar 相同，只有 daily_ok 換成 self.rule(d3)。"""

    def __init__(self, rule):
        super().__init__()
        self.rule = rule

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
        daily_ok = self.rule(d3)                                   # ← 唯一改動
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

        if long_:
            sl = tp = 0.0
            if box_active:
                sl, tp = ps.bracket.levels(bool(p["Freeze_SL_On"]), pos.entry_price, top, rng_pct,
                                           p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["SL_Pct"], p["SL_Max_Pts"],
                                           p["Target_Room_Pct"])
            L3.emit(d, exits.exit_orders(box_active, forced, sl, tp), L3.STRATEGY_NAME, view, state)

        if flat:
            ps.bracket.reset()
        state.prev_market_position = pos.market_position
        return state, d


feed = E.Feed("L3")


def run(rule):
    res = mc_compat.multi_runner(L3Daily(rule)).run(*feed.args)
    return [(E._ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, E._ts(t.exit_date, t.exit_time), t.exit_label,
             t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades if t.exit_date]


# 日 ATR(20)（已收盤；與前一題 l3_filter_cost.py 相同）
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
    T = {}
    for r in rows:
        t = T.setdefault(r[0], {"entry": r[0], "net": 0.0})
        t["net"] += r[7]
    out = []
    for t in sorted(T.values(), key=lambda x: x["entry"]):
        j = int(np.searchsorted(dts, mi(t["entry"]), "right") - 1)
        p = t["net"] / 400.0
        out.append({"entry": t["entry"], "pts": p, "u": p / ATR[j], "y": int(t["entry"][:4]), "ntd": t["net"]})
    return out


def summ(tr_):
    if not tr_:
        return {"n": 0, "u_sum": 0.0}
    p = np.array([t["pts"] for t in tr_])
    u = np.array([t["u"] for t in tr_])
    w = p > 0
    aw = float(p[w].mean()) if w.any() else 0.0
    al = float(-p[~w].mean()) if (~w).any() else 0.0
    se = u.std(ddof=1) / np.sqrt(len(u)) if len(u) > 1 else float("nan")
    return {"n": len(tr_), "win": round(float(w.mean()), 3), "payoff": round(aw / al, 2) if al else None,
            "exp_pts": round(float(p.mean()), 1), "u_sum": round(float(u.sum()), 2),
            "t": round(float(u.mean() / se), 2) if se == se and se > 0 else None}


def mdd(tr_):
    eq = pk = dd = 0.0
    for t in tr_:
        eq += t["ntd"]
        pk = max(pk, eq)
        dd = min(dd, eq - pk)
    return round(dd)


def evaluate(kind, **kw):
    rows = run(daily_rule(kind, **kw))
    tr_ = trades(rows)
    return rows, {"all": summ(tr_), "h1": summ([t for t in tr_ if t["y"] <= 2021]),
                  "h2": summ([t for t in tr_ if t["y"] >= 2022]), "mdd": mdd(tr_)}


NAME = {"D0": "現行：收盤>MA20 或 >MA60", "D1": "收盤>MA60", "D2": "收盤>MA20", "D3": "收盤>MA20 且 >MA60",
        "D4": "MA20 上升（比 5 根前高）", "D5": "不看日線（對照）"}
NEIGH = {"D1": [{"slow_n": 48}, {"slow_n": 72}], "D2": [{"fast_n": 16}, {"fast_n": 24}],
         "D3": [{"fast_n": 16}, {"fast_n": 24}, {"slow_n": 48}, {"slow_n": 72}],
         "D4": [{"fast_n": 16}, {"fast_n": 24}], "D5": []}
assert all(round(20 * f) in (16, 24) and round(60 * f) in (48, 72) for f in (0.8, 1.2))

res = {}
for k in NAME:
    rows, r = evaluate(k)
    if k == "D0":
        ref = list(csv.DictReader((E.OUT / "trades_L3_base.csv").open(encoding="utf-8")))
        ok = len(ref) == len(rows) and all(x["entry_dt"] == y[0] and abs(float(x["net_ntd"]) - y[7]) < 1e-6
                                           for x, y in zip(ref, rows))
        print(f"D0 自我檢查（對體檢 trades_L3_base.csv 逐列，{len(ref)} 列 vs {len(rows)} 列）：{'PASS' if ok else 'FAIL'}")
        if not ok:
            sys.exit(1)
        r["selfcheck"] = "PASS"
    r["name"] = NAME[k]
    res[k] = r

b = res["D0"]
for k, r in res.items():
    a = r["all"]
    if k != "D0":
        g1 = (a["t"] or -99) >= b["all"]["t"]
        g2 = r["h1"]["u_sum"] > b["h1"]["u_sum"] and r["h2"]["u_sum"] > b["h2"]["u_sum"]
        g3 = r["mdd"] >= 1.10 * b["mdd"]
        g4 = None
        if g1 and g2 and g3:
            nb = []
            for kw in NEIGH[k]:
                _, rn = evaluate(k, **kw)
                nb.append({"params": kw, "u_sum": rn["all"]["u_sum"], "t": rn["all"]["t"], "n": rn["all"]["n"]})
            r["neighbors"] = nb
            g4 = all(x["u_sum"] > b["all"]["u_sum"] for x in nb) if nb else "不適用"
        r["gates"] = {"1_t": g1, "2_halves": g2, "3_mdd": g3, "4_plateau": g4}
        r["propose"] = bool(g1 and g2 and g3 and (g4 is True or g4 == "不適用"))
    print(f"\n## {k} {NAME[k]}：{a['n']} 筆｜勝率 {a['win']:.1%} 盈虧比 {a['payoff']}｜每筆 {a['exp_pts']} 點"
          f"｜u 合計 {a['u_sum']} t={a['t']}｜2017–21 u {r['h1']['u_sum']}（{r['h1']['n']} 筆）"
          f"｜2022–26 u {r['h2']['u_sum']}（{r['h2']['n']} 筆）｜最大平倉回撤（大台 2 口）{r['mdd']:,}")
    if k != "D0":
        gs = r["gates"]
        mark = lambda v: "過" if v is True else ("—" if v is None else ("不適用" if v == "不適用" else "✗"))
        print(f"  門檻 1 t≥D0：{mark(gs['1_t'])}｜2 兩段 u>D0：{mark(gs['2_halves'])}｜3 回撤：{mark(gs['3_mdd'])}"
              f"｜4 高原：{mark(gs['4_plateau'])} → {'提案換掉 D0' if r['propose'] else '不換'}")
        for x in r.get("neighbors", []):
            print(f"    鄰居 {x['params']}：{x['n']} 筆 u 合計 {x['u_sum']} t={x['t']}")

(HERE / "out").mkdir(exist_ok=True)
(HERE / "out/l3_daily_filter.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
