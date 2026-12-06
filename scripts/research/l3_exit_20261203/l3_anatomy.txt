"""L3 逐筆解剖（2026-12-03）：只描述 524 筆，不提新規則、不算任何新出場的損益。

Willy 12/3 五題：
  1 每筆賺錢是怎麼賺的　2 每筆虧錢是怎麼虧的　3 原本賺錢、因為沒有保本最後虧損的
  4 原本賺錢、盤中下殺變虧損但沒碰到初始停損、最後漲回去賺錢的　5 停利條件全部都有用到嗎

定義（每口點數；成本＝MC 口徑來回 10 點；R＝鎖住的初始停損距離）
- 「賺錢中」＝浮盈 ≥ 10 點（扣完來回成本仍為正）。另列 ≥ 0.5R、≥ 1R 兩個較嚴的門檻。
- 「下殺變虧損」＝到達該浮盈門檻之後（下一分鐘起），最低價跌破進場價。
- 路徑用 1 分 K：起點＝進場那根 15 分 K 裡第一根最高價 ≥ 進場價的分鐘；終點＝停利／停損觸價那一分鐘，
  市價出場則是出場那根 15 分 K 的第一分鐘。一分鐘內的先後看不到。
- 進場型態：訊號根收盤在箱底之上 →「直接成交」（下一根開盤就成交）；收盤在箱底之下 →「漲回箱底才成交」。

用法：python -I scripts/research/l3_exit_20261203/l3_anatomy.py
輸出：out/l3_anatomy_trades.csv（每筆一列）、out/l3_anatomy_q3.csv、out/l3_anatomy_q4.csv、螢幕輸出。
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import statistics as st
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts/research/tearsheet_20261126"))
import ts_engine as E  # noqa: E402
from mc_fixture import diff_rows, mc_trades  # noqa: E402
from txfcore.instruments.spec import TXF  # noqa: E402
from txfcore.profiles import mc_compat  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.strategies.l3_consollong_v110 import L3ConsolLongV110  # noqa: E402
from txfcore.types.mctime import mc_date_to_date  # noqa: E402
from txfcore.types.orders import MarketPosition  # noqa: E402

COST = 10.0
OUT = HERE / "out"
ALL_EXITS = ["CL_TP", "CL_SL", "CL_BreakExit", "CL_Kill", "CL_RegistryEnd", "CL_Holiday", "CL_Settlement", "Stop Loss"]


class Probe(L3ConsolLongV110):
    """不改決策，只記錄：鎖價、每根持倉 K 棒的箱體、每次進場訊號。"""

    def __init__(self):
        super().__init__()
        self.locks, self.hold_box, self.signals = {}, {}, []

    def on_bar(self, view, state):
        was_long = state.prev_market_position is MarketPosition.LONG
        state, d = super().on_bar(view, state)
        ps = state.per_session
        key = (view.mc_date, view.mc_time)
        if view.position.market_position is MarketPosition.LONG:
            if not was_long and ps.bracket.locked:
                self.locks[key] = (ps.bracket.sl, ps.bracket.tp, ps.box.btm, ps.box.top)
            self.hold_box[key] = (ps.box.valid, ps.box.btm, ps.box.top)
        for o in d.orders:
            if o.label == "CL_Entry":
                self.signals.append((key, o.price, view.data1.close[0], ps.box.btm, ps.box.top,
                                     d.protective.distance if d.protective else float("nan")))
        return state, d


def em(d, t):
    return (mc_date_to_date(d) - dt.date(1970, 1, 1)).days * 1440 + (t // 100) * 60 + t % 100


def ts_str(d, t):
    return dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")


def hour_bucket(h):
    for a, b, name in ((15, 18, "15–18"), (18, 21, "18–21"), (21, 24, "21–24"), (0, 3, "00–03"), (3, 6, "03–05"),
                       (8, 14, "日盤")):
        if a <= h < b:
            return name
    return "其他"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    feed = E.Feed("L3")
    s = Probe()
    res = mc_compat.multi_runner(s).run(*feed.args)
    trades = [t for t in res.trades if t.exit_date]
    py = [(ts_str(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts_str(t.exit_date, t.exit_time),
           t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in trades]
    mc_part = [r for r in py if r[3] <= E.MC_END]
    bad = diff_rows(mc_part, mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
    print(f"[{'PASS' if not bad else 'FAIL'}] 自我檢查：到 11/21 05:00 共 {len(mc_part)} 筆，和 MC 524 筆逐筆"
          f"{'相同' if not bad else '不同'}；資料到 11/25，全部 {len(py)} 筆")
    if bad:
        print("\n".join(bad[:10]))
        return 1

    M = fast.load_minutes(E.DATA)
    ts, hi, lo = M.ts, M.h, M.l
    sig_keys = [em(*g[0]) for g in s.signals]
    hold_keys = sorted(s.hold_box)
    hold_em = np.array([em(*k) for k in hold_keys])
    rows = []
    for t in trades:
        lab = "Stop Loss" if t.exit_label == "ENGINE_STOP" else t.exit_label
        e_bar, x_bar, px = em(t.entry_date, t.entry_time), em(t.exit_date, t.exit_time), t.entry_price
        g = s.signals[int(np.searchsorted(sig_keys, e_bar, "left")) - 1]          # 最後一個早於進場根的訊號
        order_px, sig_close, sig_btm, sig_top, eng = g[1], g[2], g[3], g[4], g[5]
        lock = s.locks.get((t.entry_date, t.entry_time))
        if lock:
            sl, tp, btm, top = lock
        else:
            sl, tp, btm, top = px - eng, float("nan"), sig_btm, sig_top
        R = px - sl
        i0 = int(np.searchsorted(ts, e_bar - 15, side="right"))
        while hi[i0] < px and ts[i0] <= e_bar:
            i0 += 1
        e_end = int(np.searchsorted(ts, e_bar, side="right")) - 1                 # 進場那根最後一分鐘
        if lab == "CL_TP":
            j = int(np.searchsorted(ts, x_bar - 15, side="right"))
            while hi[j] < t.exit_price and ts[j] < x_bar:
                j += 1
        elif lab in ("CL_SL", "Stop Loss"):
            j = int(np.searchsorted(ts, x_bar - 15, side="right")) if lab == "CL_SL" else i0
            while lo[j] > t.exit_price and ts[j] < x_bar:
                j += 1
        else:
            j = int(np.searchsorted(ts, x_bar - 15, side="right"))
        H, L = hi[i0:j + 1], lo[i0:j + 1]
        mfe, mae = float(H.max() - px), float(px - L.min())
        k_mfe = int(np.argmax(H))
        net = t.net_ntd(TXF) / 400

        def after_profit(th):
            """到達浮盈 th 點後（下一分鐘起）：是否跌破進場價、跌多深（點）、跌破後是否再創新高。"""
            hit = np.flatnonzero(H >= px + th)
            if not len(hit) or hit[0] + 1 >= len(L):
                return False, False, 0.0
            a = hit[0] + 1
            low_after = float(L[a:].min())
            return True, low_after < px, px - low_after

        prof10, dip10, depth10 = after_profit(COST)
        prof05, dip05, _ = after_profit(0.5 * R)
        prof1, dip1, _ = after_profit(1.0 * R)
        # 箱體在持倉中有沒有變（重新定位或結束）
        a_, b_ = int(np.searchsorted(hold_em, e_bar, "left")), int(np.searchsorted(hold_em, x_bar, "right"))
        hk = hold_keys[a_:b_]
        boxes = {(round(s.hold_box[k][1]), round(s.hold_box[k][2])) for k in hk if s.hold_box[k][0]}
        tp_in_entry_bar = bool(tp == tp and hi[i0:e_end + 1].max() >= tp)
        rows.append(dict(
            entry=ts_str(t.entry_date, t.entry_time), exit=ts_str(t.exit_date, t.exit_time),
            year=mc_date_to_date(t.entry_date).year, hour=hour_bucket((t.entry_time // 100 - (1 if t.entry_time % 100 == 0 else 0)) % 24),
            exit_label=lab, entry_px=px, exit_px=t.exit_price, R=round(R, 1),
            sl=round(sl, 1), tp=round(tp, 1) if tp == tp else "", box_btm=btm, box_top=top,
            box_w_R=round((top - btm) / R, 2), tp_R=round((tp - px) / R, 2) if tp == tp else "",
            entry_type="直接成交" if sig_close > order_px else "漲回箱底才成交",
            entry_vs_btm=round(px - btm, 1), slip_entry=round(px - order_px, 1),
            net_pts=net, net_R=round(net / R, 3), mfe=mfe, mae=mae, mfe_R=round(mfe / R, 3), mae_R=round(mae / R, 3),
            min_to_mfe=int(ts[i0 + k_mfe] - ts[i0]), hold_min=int(ts[j] - ts[i0]),
            exit_vs_sl=round(t.exit_price - sl, 1) if lab in ("CL_SL", "Stop Loss") else "",
            prof10=prof10, dip10=dip10, depth10_R=round(depth10 / R, 3), prof05=prof05, dip05=dip05,
            prof1=prof1, dip1=dip1, box_changed=len(boxes) > 1, box_ended=lab == "CL_BreakExit",
            tp_touch_entry_bar=tp_in_entry_bar,
            mfe_ge_tp=bool(tp == tp and mfe >= tp - px)))

    with (OUT / "l3_anatomy_trades.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    W = [r for r in rows if r["net_pts"] > 0]
    Lz = [r for r in rows if r["net_pts"] <= 0]
    tot_w = sum(r["net_pts"] for r in W)
    tot_l = sum(r["net_pts"] for r in Lz)
    print(f"\n全部 {len(rows)} 筆：賺 {len(W)} 筆 +{tot_w:,.0f} 點、虧（含打平）{len(Lz)} 筆 {tot_l:,.0f} 點、淨 {tot_w + tot_l:,.0f} 點（每口、扣成本）")

    def grp(rs, key, title, total):
        print(f"\n{title}")
        print("分組                筆數  合計(點)   佔比   平均  MFE平均(R)  持倉中位(分)")
        c = collections.defaultdict(list)
        for r in rs:
            c[r[key]].append(r)
        for k in sorted(c, key=lambda k: -abs(sum(r["net_pts"] for r in c[k]))):
            g = c[k]
            sm = sum(r["net_pts"] for r in g)
            print(f"{str(k):18s} {len(g):4d} {sm:9.0f} {sm / total:6.1%} {sm / len(g):6.1f} "
                  f"{st.mean(r['mfe_R'] for r in g):9.2f} {st.median(r['hold_min'] for r in g):10.0f}")

    # ---------- 1 ----------
    print("\n# 1. 賺錢的單怎麼賺")
    grp(W, "exit_label", "## 1a. 依出場方式", tot_w)
    grp(W, "entry_type", "## 1b. 依進場型態", tot_w)
    grp(W, "hour", "## 1c. 依進場時段", tot_w)
    grp(W, "year", "## 1d. 依年份", tot_w)
    big = sorted(W, key=lambda r: -r["net_pts"])
    top20 = sum(r["net_pts"] for r in big[:int(len(big) * 0.2)])
    print(f"\n賺錢單集中度：前 20%（{int(len(big) * 0.2)} 筆）佔賺錢合計 {top20 / tot_w:.1%}；"
          f"最大一筆 {big[0]['net_pts']:.0f} 點（{big[0]['entry']}）")
    print(f"賺錢單：到最大浮盈中位 {st.median(r['min_to_mfe'] for r in W):.0f} 分；"
          f"中途曾跌破進場價 {sum(1 for r in W if r['mae'] > 0)} 筆；曾浮虧 ≥ 0.5R {sum(1 for r in W if r['mae_R'] >= 0.5)} 筆")

    # ---------- 2 ----------
    print("\n# 2. 虧錢的單怎麼虧")
    grp(Lz, "exit_label", "## 2a. 依出場方式", tot_l)
    grp(Lz, "entry_type", "## 2b. 依進場型態", tot_l)
    grp(Lz, "hour", "## 2c. 依進場時段", tot_l)
    sl = [r for r in Lz if r["exit_label"] in ("CL_SL", "Stop Loss")]
    gap = [r for r in sl if r["exit_vs_sl"] != "" and r["exit_vs_sl"] < -0.5]
    print(f"\n停損單 {len(sl)} 筆：出場價比停損價更差（跳空）{len(gap)} 筆，平均多虧 "
          f"{st.mean(-r['exit_vs_sl'] for r in gap) if gap else 0:.1f} 點、合計多虧 {sum(-r['exit_vs_sl'] for r in gap):.0f} 點")
    for a, b, name in ((0, 15, "15 分內"), (15, 60, "15–60 分"), (60, 240, "1–4 小時"), (240, 720, "4–12 小時"), (720, 10 ** 9, "12 小時以上")):
        g = [r for r in sl if a <= r["hold_min"] < b]
        print(f"  停損前持倉 {name:9s}：{len(g):3d} 筆，合計 {sum(r['net_pts'] for r in g):7.0f} 點")
    never = [r for r in Lz if r["mfe"] < COST]
    print(f"虧錢單裡浮盈從沒超過成本 10 點：{len(never)} 筆、合計 {sum(r['net_pts'] for r in never):.0f} 點"
          f"（進場後就沒賺過）")
    bx = [r for r in Lz if r["exit_label"] == "CL_BreakExit"]
    print(f"箱體結束出場而虧：{len(bx)} 筆、合計 {sum(r['net_pts'] for r in bx):.0f} 點")
    big_l = [r for r in Lz if r["net_pts"] < -450]
    print(f"單筆虧超過 450 點：{len(big_l)} 筆 " + "、".join(f"{r['entry'][:10]} {r['net_pts']:.0f}" for r in big_l))

    # ---------- 3 ----------
    print("\n# 3. 原本賺錢、最後虧損（沒有保本）")
    for name, key in (("浮盈 ≥ 10 點（扣成本為正）", "prof10"), ("浮盈 ≥ 0.5R", "prof05"), ("浮盈 ≥ 1R", "prof1")):
        g = [r for r in rows if r[key] and r["net_pts"] < 0]
        c = collections.Counter(r["exit_label"] for r in g)
        print(f"{name:20s}：{len(g):3d} 筆，最後合計 {sum(r['net_pts'] for r in g):8.0f} 點；出場 {dict(c)}")
    q3 = [r for r in rows if r["prof10"] and r["net_pts"] < 0]

    # ---------- 4 ----------
    print("\n# 4. 原本賺錢 → 盤中跌破進場價（沒碰初始停損）→ 最後賺錢")
    for name, pk, dk in (("浮盈 ≥ 10 點", "prof10", "dip10"), ("浮盈 ≥ 0.5R", "prof05", "dip05"), ("浮盈 ≥ 1R", "prof1", "dip1")):
        g = [r for r in rows if r[pk] and r[dk] and r["net_pts"] > 0]
        c = collections.Counter(r["exit_label"] for r in g)
        print(f"{name:12s}：{len(g):3d} 筆，最後合計 +{sum(r['net_pts'] for r in g):7.0f} 點；出場 {dict(c)}")
    q4 = [r for r in rows if r["prof10"] and r["dip10"] and r["net_pts"] > 0]
    if q4:
        print(f"  （浮盈 ≥ 10 點那組）跌破進場價後最深：中位 {st.median(r['depth10_R'] for r in q4):.2f}R、"
              f"最深 {max(r['depth10_R'] for r in q4):.2f}R（1R＝碰停損）")

    print("\n## 3 對 4：同一個「保本門檻」下，救回的和洗掉的（推論，未計入提早出場後再進場）")
    print("門檻        3:浮盈後最後虧  合計(點)   4:浮盈後跌破進場仍賺  合計(點)")
    for name, pk, dk in (("10 點", "prof10", "dip10"), ("0.5R", "prof05", "dip05"), ("1R", "prof1", "dip1")):
        g3 = [r for r in rows if r[pk] and r["net_pts"] < 0]
        g4 = [r for r in rows if r[pk] and r[dk] and r["net_pts"] > 0]
        print(f"{name:8s} {len(g3):12d} {sum(r['net_pts'] for r in g3):9.0f} {len(g4):18d} {sum(r['net_pts'] for r in g4):9.0f}")

    # ---------- 5 ----------
    print("\n# 5. 停利與出場條件有沒有都用到")
    c = collections.Counter(r["exit_label"] for r in rows)
    for k in ALL_EXITS:
        print(f"  {k:15s} {c.get(k, 0):4d} 筆")
    locked = [r for r in rows if r["tp"] != ""]
    print(f"停利價＝進場＋（箱頂−進場）×90%：鎖價的 {len(locked)} 筆全部適用；"
          f"「目標 ≤ 進場就改用箱頂」的備援分支用到 {sum(1 for r in locked if r['tp'] >= r['box_top'] - 0.01)} 筆")
    print(f"進場那根就碰到停利價（停利單第二根才掛，碰到也不會成交）：{sum(1 for r in rows if r['tp_touch_entry_bar'])} 筆")
    miss = [r for r in rows if r["mfe_ge_tp"] and r["exit_label"] != "CL_TP"]
    cm = collections.Counter(r["exit_label"] for r in miss)
    print(f"持倉中最高價曾到停利價、卻不是停利出場：{len(miss)} 筆，出場 {dict(cm)}，"
          f"合計 {sum(r['net_pts'] for r in miss):.0f} 點")
    ch = [r for r in rows if r["box_changed"]]
    print(f"持倉中箱體重新定位（箱頂或箱底變了，但停利停損仍用進場時鎖住的）：{len(ch)} 筆，合計 {sum(r['net_pts'] for r in ch):.0f} 點")

    for name, data in (("q3", q3), ("q4", q4)):
        with (OUT / f"l3_anatomy_{name}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["entry", "exit", "exit_label", "entry_px", "exit_px", "R", "sl", "tp",
                                              "mfe", "mae", "net_pts", "mfe_R", "depth10_R"])
            w.writeheader()
            for r in data:
                w.writerow({k: r[k] for k in w.fieldnames})
    print(f"\n逐筆：{OUT / 'l3_anatomy_trades.csv'}；第 3 題 {len(q3)} 筆 l3_anatomy_q3.csv；第 4 題 {len(q4)} 筆 l3_anatomy_q4.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
