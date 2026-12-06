"""L3 第 3 組（先賺後虧）vs 第 4 組（跌破進場價仍賺）：差在哪、前後狀況（2026-12-03）。只描述，不提新規則。

判定標準在跑之前寫死：docs/ops/l3_exit_20261203/L3_Q3Q4_criteria_20261203.md
- 第 3 組：浮盈曾 ≥ 10 點，最後淨損益 < 0。
- 第 4 組：浮盈曾 ≥ 10 點，之後最低價跌破進場價，最後淨損益 > 0。
- 比較時間點「跌破時」＝浮盈到 10 點之後，第一次跌破進場價的那一分鐘。
- A 類＝進場時就知道；B 類＝跌破時就知道（只用那一分鐘以前的資料，程式逐筆 assert）；C 類＝事後才知道。
- 「穩定差異」＝AUC ≥ 0.60 或 ≤ 0.40、Mann-Whitney p < 0.05 ÷ 特徵數、兩段（2017–21、2022–26）同方向且各段離 0.5 ≥ 0.05。

用法：python -I scripts/research/l3_exit_20261203/l3_q3q4_compare.py
輸出：out/l3_q3q4_output.txt（同螢幕）、out/l3_q3q4_features.csv（每筆一列，含組別與全部特徵）
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import math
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
from txfcore.indicators.core import average, avg_true_range  # noqa: E402
from txfcore.instruments.spec import TXF  # noqa: E402
from txfcore.modules.stops.day_range import prev_day_range_pct  # noqa: E402
from txfcore.profiles import mc_compat  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.strategies.l3_consollong_v110 import L3ConsolLongV110  # noqa: E402
from txfcore.types.mctime import mc_date_to_date  # noqa: E402
from txfcore.types.orders import MarketPosition  # noqa: E402

COST = 10.0
OUT = HERE / "out"


class Probe(L3ConsolLongV110):
    """不改決策，只記錄：每根 15 分 K 的行情狀態、進場鎖價、持倉中箱體、進場訊號。"""

    def __init__(self):
        super().__init__()
        self.locks, self.hold_box, self.signals, self.ctx = {}, {}, [], {}
        self._run = 0

    def on_bar(self, view, state):
        was_long = state.prev_market_position is MarketPosition.LONG
        state, d = super().on_bar(view, state)
        p, ps = self.config.params, state.per_session
        key = (view.mc_date, view.mc_time)
        d1, d2, d3 = view.data1, view.data2, view.data3
        mbb = self.max_bars_back
        if d2 is not None and d3 is not None and len(d1) >= mbb and len(d2) >= mbb and len(d3) >= mbb:
            self._run = self._run + 1 if ps.box.valid else 0
            ma12 = average(d2.close, int(p["MA_Len"]))
            ma20 = average(d3.close, int(p["Daily_MA_Fast"]))
            ma60 = average(d3.close, int(p["Daily_MA_Slow"]))
            self.ctx[key] = dict(
                atr=avg_true_range(d1, int(p["ATR_Length"])),
                rng=prev_day_range_pct(d3.high[1], d3.low[1], d3.close[1]),
                c60=d2.close[0], ma12=ma12, cd=d3.close[0], ma20=ma20, ma60=ma60,
                trend_up=d2.close[0] > ma12, daily_ok=d3.close[0] > ma20 or d3.close[0] > ma60,
                close=d1.close[0], close16=d1.close[16], box_run=self._run,
                valid=ps.box.valid, btm=ps.box.btm, top=ps.box.top)
        if view.position.market_position is MarketPosition.LONG:
            if not was_long and ps.bracket.locked:
                self.locks[key] = (ps.bracket.sl, ps.bracket.tp, ps.box.btm, ps.box.top)
            self.hold_box[key] = (ps.box.valid, ps.box.btm, ps.box.top)
        for o in d.orders:
            if o.label == "CL_Entry":
                self.signals.append((key, o.price, d1.close[0], ps.box.btm, ps.box.top,
                                     d.protective.distance if d.protective else float("nan")))
        return state, d


def em(d, t):
    return (mc_date_to_date(d) - dt.date(1970, 1, 1)).days * 1440 + (t // 100) * 60 + t % 100


def ts_str(d, t):
    return dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")


def is_day(m):
    tod = m % 1440
    return 8 * 60 + 45 < tod <= 13 * 60 + 45


def auc_mw(x4, x3):
    """AUC＝P(第4組 > 第3組)，平手算一半；Mann-Whitney 常態近似（平手校正）雙尾 p。"""
    a, b = np.asarray(x4, float), np.asarray(x3, float)
    n1, n2 = len(a), len(b)
    if n1 == 0 or n2 == 0:
        return float("nan"), float("nan")
    allv = np.concatenate([a, b])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    u = ranks[:n1].sum() - n1 * (n1 + 1) / 2
    auc = u / (n1 * n2)
    n = n1 + n2
    _, cnt = np.unique(allv, return_counts=True)
    tie = (cnt ** 3 - cnt).sum()
    var = n1 * n2 / 12 * ((n + 1) - tie / (n * (n - 1)))
    if var <= 0:
        return auc, 1.0
    z = (u - n1 * n2 / 2) / math.sqrt(var)
    return auc, math.erfc(abs(z) / math.sqrt(2))


# (key, 名稱, 類別, 是否只用有「跌破時」的單)
FEATURES = [
    ("R", "停損距離（點）", "A", False),
    ("R_pct", "停損佔價格 %", "A", False),
    ("tp_R", "停利距離（R）", "A", False),
    ("boxw_atr", "箱寬 ÷ ATR", "A", False),
    ("pos_in_box", "進場在箱內位置（0 箱底、1 箱頂）", "A", False),
    ("c60_ma12", "60 分收盤高於 MA12（%）", "A", False),
    ("cd_ma20", "日線收盤對 MA20（%）", "A", False),
    ("cd_ma60", "日線收盤對 MA60（%）", "A", False),
    ("rng", "前日振幅（%）", "A", False),
    ("night_early", "進場在夜盤 15–21 點（是＝1）", "A", False),
    ("ret4h", "進場前 4 小時漲跌（%）", "A", False),
    ("vol1h", "進場前 1 小時量 ÷ 前 10 日同時段", "A", False),
    ("box_run", "箱體已連續存在（15 分 K 根數）", "A", False),
    ("t_cross", "進場到跌破（分）", "B", True),
    ("mfe_x", "跌破前最大浮盈（點）", "B", True),
    ("mfe_x_R", "跌破前最大浮盈（R）", "B", True),
    ("mfe_x_tp", "跌破前最大浮盈 ÷ 停利距離", "B", True),
    ("peak_to_cross", "最大浮盈到跌破（分）", "B", True),
    ("cross_day", "跌破在日盤（是＝1）", "B", True),
    ("cross_box_moved", "跌破前箱體已重新定位（是＝1）", "B", True),
    ("cross_btm_R", "跌破時進場價高於當下箱底（R）", "B", True),
    ("vol_give_rise", "回吐段 ÷ 上漲段每分鐘量", "B", True),
    ("cross_trend", "跌破時 60 分仍在 MA12 之上（是＝1）", "B", True),
    ("cross_daily_ok", "跌破時日線濾網仍成立（是＝1）", "B", True),
]
DESC = [
    ("depth_R", "跌破後最深（R）"),
    ("cross_to_exit", "跌破到出場（分）"),
    ("back_above", "跌破後又站回進場＋10 點（是＝1）"),
    ("new_high", "跌破後再創持倉新高（是＝1）"),
    ("hold_min", "持倉總時間（分）"),
    ("net_pts", "最後淨損益（點）"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    feed = E.Feed("L3")
    s = Probe()
    res = mc_compat.multi_runner(s).run(*feed.args)
    trades = [t for t in res.trades if t.exit_date]
    py = [(ts_str(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts_str(t.exit_date, t.exit_time),
           t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in trades]
    mc_part = [r for r in py if r[3] <= E.MC_END]
    bad = diff_rows(mc_part, mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
    P(f"[{'PASS' if not bad else 'FAIL'}] 自我檢查：到 11/21 05:00 共 {len(mc_part)} 筆，和 MC 524 筆逐筆{'相同' if not bad else '不同'}")
    if bad:
        print("\n".join(bad[:10]))
        return 1
    trades = trades[:len(mc_part)]          # 只用 MC 口徑的 524 筆，和解剖報告一致

    M = fast.load_minutes(E.DATA)
    ts, hi, lo, vol = M.ts, M.h, M.l, M.v
    sig_keys = [em(*g[0]) for g in s.signals]
    hold_keys = sorted(s.hold_box)
    hold_em = np.array([em(*k) for k in hold_keys])
    ctx_keys = sorted(s.ctx)
    ctx_em = np.array([em(*k) for k in ctx_keys])
    rows = []
    look_ok = 0
    for t in trades:
        lab = "Stop Loss" if t.exit_label == "ENGINE_STOP" else t.exit_label
        e_bar, x_bar, px = em(t.entry_date, t.entry_time), em(t.exit_date, t.exit_time), t.entry_price
        g = s.signals[int(np.searchsorted(sig_keys, e_bar, "left")) - 1]
        sig_key, order_px, eng = g[0], g[1], g[5]
        cx = s.ctx[sig_key]
        lock = s.locks.get((t.entry_date, t.entry_time))
        sl, tp, btm, top = lock if lock else (px - eng, float("nan"), g[3], g[4])
        R = px - sl
        # 路徑：同解剖程式
        i0 = int(np.searchsorted(ts, e_bar - 15, side="right"))
        while hi[i0] < px and ts[i0] <= e_bar:
            i0 += 1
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
        net = t.net_ntd(TXF) / 400
        hit = np.flatnonzero(H >= px + COST)
        prof10 = bool(len(hit)) and hit[0] + 1 < len(L)
        cross = None
        if prof10:
            below = np.flatnonzero(L[hit[0] + 1:] < px)
            if len(below):
                cross = int(hit[0] + 1 + below[0])
        dip10 = cross is not None
        grp = "3" if prof10 and net < 0 else ("4" if prof10 and dip10 and net > 0 else "")
        if not grp:
            continue

        # ---- A：進場時就知道（訊號根收盤時的狀態）----
        e_min = int(ts[i0])
        w = [vol[int(np.searchsorted(ts, e_min - 60 - 1440 * k, "left")):int(np.searchsorted(ts, e_min - 1440 * k, "left"))].sum()
             for k in range(1, 15)]
        w = [x for x in w if x > 0][:10]
        cur = vol[int(np.searchsorted(ts, e_min - 60, "left")):i0].sum()
        hr = (t.entry_time // 100 - (1 if t.entry_time % 100 == 0 else 0)) % 24
        r = dict(group=grp, entry=ts_str(t.entry_date, t.entry_time), exit=ts_str(t.exit_date, t.exit_time),
                 year=mc_date_to_date(t.entry_date).year, exit_label=lab, entry_px=px, R=round(R, 1),
                 R_pct=round(R / px * 100, 3), tp_R=round((tp - px) / R, 3) if tp == tp else float("nan"),
                 boxw_atr=round((top - btm) / cx["atr"], 2) if cx["atr"] else float("nan"),
                 pos_in_box=round((px - btm) / (top - btm), 3) if top > btm else float("nan"),
                 c60_ma12=round((cx["c60"] / cx["ma12"] - 1) * 100, 3), cd_ma20=round((cx["cd"] / cx["ma20"] - 1) * 100, 3),
                 cd_ma60=round((cx["cd"] / cx["ma60"] - 1) * 100, 3), rng=round(cx["rng"], 3),
                 night_early=int(15 <= hr < 21), ret4h=round((cx["close"] / cx["close16"] - 1) * 100, 3),
                 vol1h=round(cur / st.mean(w), 3) if w else float("nan"), box_run=cx["box_run"], net_pts=net)

        # ---- B：跌破時就知道 ----
        if cross is not None:
            ic = i0 + cross
            m_cross = int(ts[ic])
            kp = int(np.argmax(H[:cross]))                   # 跌破前（不含跌破那分鐘）的最高點
            assert kp < cross
            mfe_x = float(H[:cross].max() - px)
            a_, b_ = int(np.searchsorted(hold_em, e_bar, "left")), int(np.searchsorted(hold_em, m_cross, "left"))
            done = hold_keys[a_:b_]                          # 跌破那分鐘以前已收盤的持倉 15 分 K
            assert all(em(*k) < m_cross for k in done)
            boxes = {(round(btm), round(top))} | {(round(s.hold_box[k][1]), round(s.hold_box[k][2])) for k in done if s.hold_box[k][0]}
            last = s.ctx[ctx_keys[int(np.searchsorted(ctx_em, m_cross, "left")) - 1]]
            assert em(*ctx_keys[int(np.searchsorted(ctx_em, m_cross, "left")) - 1]) < m_cross
            look_ok += 1
            v_rise = vol[i0:i0 + kp + 1].sum() / (kp + 1)
            v_give = vol[i0 + kp + 1:ic].sum() / max(cross - kp - 1, 1) if cross - kp - 1 > 0 else float("nan")
            r.update(t_cross=int(m_cross - ts[i0]), mfe_x=mfe_x, mfe_x_R=round(mfe_x / R, 3),
                     mfe_x_tp=round(mfe_x / (tp - px), 3) if tp == tp else float("nan"),
                     peak_to_cross=int(m_cross - ts[i0 + kp]), cross_day=int(is_day(m_cross)),
                     cross_box_moved=int(len(boxes) > 1), cross_btm_R=round((px - last["btm"]) / R, 3) if last["valid"] else float("nan"),
                     vol_give_rise=round(v_give / v_rise, 3) if v_rise > 0 and v_give == v_give else float("nan"),
                     cross_trend=int(last["trend_up"]), cross_daily_ok=int(last["daily_ok"]),
                     # ---- C：事後 ----
                     depth_R=round((px - float(L[cross:].min())) / R, 3), cross_to_exit=int(ts[j] - m_cross),
                     back_above=int(len(H) > cross + 1 and H[cross + 1:].max() >= px + COST),
                     new_high=int(len(H) > cross + 1 and H[cross + 1:].max() > px + mfe_x))
        r["hold_min"] = int(ts[j] - ts[i0])
        rows.append(r)

    G3 = [r for r in rows if r["group"] == "3"]
    G4 = [r for r in rows if r["group"] == "4"]
    X3 = [r for r in G3 if "t_cross" in r]
    P(f"第 3 組 {len(G3)} 筆（{sum(r['net_pts'] for r in G3):,.0f} 點），其中有「跌破時」{len(X3)} 筆；"
      f"第 4 組 {len(G4)} 筆（+{sum(r['net_pts'] for r in G4):,.0f} 點）")
    P(f"[PASS] 前視檢查：{look_ok} 筆的 B 類特徵只用到跌破那分鐘以前的資料（逐筆 assert）")
    nf = len(FEATURES)
    alpha = 0.05 / nf

    def val(rs, k):
        return [r[k] for r in rs if k in r and r[k] == r[k]]

    def half(rs, a, b):
        return [r for r in rs if a <= r["year"] <= b]

    P("\n# 1. 逐項比較（中位數；比例特徵是「是」的比例）")
    P(f"判定：AUC ≥ 0.60 或 ≤ 0.40、p < {alpha:.4f}（0.05÷{nf}）、兩段同方向且各離 0.5 ≥ 0.05 → 穩定差異")
    P("類 特徵                                   第3組    第4組    AUC     p        17-21AUC 22-26AUC 判定")
    verdicts = []
    for k, name, cls, need_x in FEATURES:
        g3 = X3 if need_x else G3
        a4, a3 = val(G4, k), val(g3, k)
        auc, p = auc_mw(a4, a3)
        h1, _ = auc_mw(val(half(G4, 2017, 2021), k), val(half(g3, 2017, 2021), k))
        h2, _ = auc_mw(val(half(G4, 2022, 2026), k), val(half(g3, 2022, 2026), k))
        binary = set(a4 + a3) <= {0, 1}
        f3 = f"{st.mean(a3):.0%}" if binary else f"{st.median(a3):.2f}"
        f4 = f"{st.mean(a4):.0%}" if binary else f"{st.median(a4):.2f}"
        ok = ((auc >= 0.60 or auc <= 0.40) and p < alpha
              and (h1 - 0.5) * (h2 - 0.5) > 0 and abs(h1 - 0.5) >= 0.05 and abs(h2 - 0.5) >= 0.05)
        verdicts.append((k, name, cls, auc, p, h1, h2, ok))
        P(f"{cls}  {name:34s} {f3:>8s} {f4:>8s} {auc:6.3f} {p:9.2g} {h1:8.3f} {h2:8.3f}  {'★穩定差異' if ok else '—'}")
    P(f"\n穩定差異：{sum(v[-1] for v in verdicts)} 項／{nf} 項")

    P("\n# 2. 事後才知道（只描述，不能當規則）")
    P("特徵                              第3組（跌破的）   第4組")
    for k, name in DESC:
        a3, a4 = val(X3, k), val(G4, k)
        binary = set(a3 + a4) <= {0, 1}
        f = (lambda a: f"{st.mean(a):.0%}") if binary else (lambda a: f"{st.median(a):.2f}")
        P(f"{name:30s} {f(a3):>14s} {f(a4):>10s}")
    P("第 3 組出場：" + str(dict(collections.Counter(r["exit_label"] for r in G3))))
    P("第 4 組出場：" + str(dict(collections.Counter(r["exit_label"] for r in G4))))

    P("\n# 3. 前後時間軸（中位數，分鐘）")
    for nm, rs in (("第3組", X3), ("第4組", G4)):
        P(f"{nm}：進場→最高點 {st.median(r['t_cross'] - r['peak_to_cross'] for r in rs):.0f}、最高點→跌破 "
          f"{st.median(r['peak_to_cross'] for r in rs):.0f}、跌破→出場 {st.median(r['cross_to_exit'] for r in rs):.0f}；"
          f"跌破前最大浮盈 {st.median(r['mfe_x'] for r in rs):.0f} 點（{st.median(r['mfe_x_R'] for r in rs):.2f}R）")

    P("\n# 4. 逐項二分表（以兩組合併的中位數切開；筆數／合計點數）")
    P("特徵                               切點      ≤切點：3組 筆/點    4組 筆/點    ｜ >切點：3組 筆/點    4組 筆/點")
    for k, name, cls, need_x in FEATURES:
        g3 = X3 if need_x else G3
        allv = val(g3, k) + val(G4, k)
        binary = set(allv) <= {0, 1}
        cut = 0.5 if binary else float(np.median(allv))
        def cell(rs, lo_side):
            q = [r for r in rs if k in r and r[k] == r[k] and ((r[k] <= cut) if lo_side else (r[k] > cut))]
            return f"{len(q):4d}/{sum(r['net_pts'] for r in q):7.0f}"
        P(f"{name:32s} {cut:8.2f}  {cell(g3, True)} {cell(G4, True)}  ｜ {cell(g3, False)} {cell(G4, False)}")

    P("\n# 5. 逐年（筆數／合計點數）")
    P("年    第3組          第4組")
    for y in range(2017, 2027):
        a = [r for r in G3 if r["year"] == y]
        b = [r for r in G4 if r["year"] == y]
        P(f"{y}  {len(a):3d}/{sum(r['net_pts'] for r in a):7.0f}   {len(b):3d}/{sum(r['net_pts'] for r in b):7.0f}")

    keys = ["group", "entry", "exit", "year", "exit_label", "entry_px", "R", "net_pts", "hold_min"] + \
           [f[0] for f in FEATURES if f[0] != "R"] + [d[0] for d in DESC if d[0] not in ("hold_min", "net_pts")]
    with (OUT / "l3_q3q4_features.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        wr.writeheader()
        for r in rows:
            wr.writerow({k: r.get(k, "") for k in keys})
    (OUT / "l3_q3q4_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"\n輸出：{OUT / 'l3_q3q4_output.txt'}、{OUT / 'l3_q3q4_features.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
