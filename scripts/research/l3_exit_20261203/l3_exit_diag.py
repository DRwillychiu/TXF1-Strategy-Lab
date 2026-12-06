"""L3 出場診斷（2026-12-03，第 1 步：只描述，不提規則、不算任何新出場的損益）

Willy 12/3：「我想針對出場留不住獲利，進行深度研究以及優化」

做法
- 用上架版 Python 移植（L3ConsolLongV110，對 MC 11/22 報表 524 筆逐筆相同）重跑，先自我檢查 524 筆。
- 每筆抓進場後第一根持倉 K 棒鎖住的停損、停利（＝ .pla 的 v_Frozen_SL／v_Frozen_Target），
  R ＝ 進場價 − 停損價（點）。引擎停損（進場那根就出場）沒有鎖住的值，R 用該訊號的引擎停損距離。
- 在 1 分 K 上重建每筆持倉路徑，量 MFE（最大浮盈）、MAE（最大浮虧）、到 MFE 的分鐘數。
  - 起點：進場那根 15 分 K 裡第一根最高價 ≥ 進場價的 1 分 K（買進停損單的成交點）。
  - 終點：停利單在第一根最高價 ≥ 停利價的 1 分 K；停損單在第一根最低價 ≤ 停損價的 1 分 K；
    市價出場（箱體結束、休市、結算）在出場那根 15 分 K 的第一根 1 分 K。
  - 1 分 K 內的先後順序看不到，進場和出場那一分鐘的高低點都算進去（MFE、MAE 略為高估）。
- 點數都是每口、未扣成本（成本另計：MC 口徑每口來回 10 點）。

用法
  python -I scripts/research/l3_exit_20261203/l3_exit_diag.py <合併 1 分 K.txt> <輸出資料夾>
輸出：<輸出資料夾>/l3_exit_trades.csv（每筆一列）、螢幕輸出另存成 l3_exit_diag_output.txt（用 tee）。
"""
from __future__ import annotations

import csv
import datetime as dt
import statistics as st
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from mc_fixture import diff_rows, mc_trades  # noqa: E402
from txfcore.instruments.spec import TXF  # noqa: E402
from txfcore.profiles import mc_compat  # noqa: E402
from txfcore.quotes import fast  # noqa: E402
from txfcore.strategies.l3_consollong_v110 import L3ConsolLongV110  # noqa: E402
from txfcore.types.mctime import mc_date_to_date  # noqa: E402
from txfcore.types.orders import MarketPosition  # noqa: E402

END = (1261121, 500)          # MC 11/22 報表最後一根
COST = 10.0                   # 每口來回成本（點）
POST_MIN = 300                # 出場後再看幾分鐘


class Probe(L3ConsolLongV110):
    """不改任何決策，只記錄：第一根持倉 K 棒鎖住的停損停利與箱體、每次送進場單時的引擎停損距離。"""

    def __init__(self):
        super().__init__()
        self.locks = {}        # (date, time) -> (sl, tp, btm, top)
        self.signals = []      # (date, time, engine stop distance)

    def on_bar(self, view, state):
        was_long = state.prev_market_position is MarketPosition.LONG
        state, d = super().on_bar(view, state)
        long_ = view.position.market_position is MarketPosition.LONG
        ps = state.per_session
        if long_ and not was_long and ps.bracket.locked:
            self.locks[(view.mc_date, view.mc_time)] = (ps.bracket.sl, ps.bracket.tp, ps.box.btm, ps.box.top)
        if any(o.label == "CL_Entry" for o in d.orders) and d.protective is not None:
            self.signals.append((view.mc_date, view.mc_time, d.protective.distance))
        return state, d


def epoch_min(mc_date: int, mc_time: int) -> int:
    d = mc_date_to_date(mc_date)
    return (d - dt.date(1970, 1, 1)).days * 1440 + (mc_time // 100) * 60 + mc_time % 100


def ts_str(d, t):
    return dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")


def q(xs, p):
    return float(np.percentile(xs, p)) if xs else float("nan")


def main(data_path: str, out_dir: str) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mins = fast.load_minutes(data_path).between(1170103, END)
    s = Probe()
    res = mc_compat.multi_runner(s).run(mins.bars(15).to_list(), mins.bars(60).to_list(),
                                        mins.daily("last").to_list())
    trades = res.trades

    # 0. 自我檢查：和 MC 報表 524 筆逐筆相同
    py = [(ts_str(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts_str(t.exit_date, t.exit_time),
           t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in trades]
    bad = diff_rows(py, mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
    total = round(sum(r[7] for r in py))
    print(f"[{'PASS' if not bad and total == 3_200_800 else 'FAIL'}] 自我檢查：{len(py)} 筆、淨利 {total:,}（MC 524 筆、3,200,800）")
    if bad:
        print("\n".join(bad[:10]))
        return 1

    ts, hi, lo = mins.ts, mins.h, mins.l
    rows = []
    for t in trades:
        e_bar = epoch_min(t.entry_date, t.entry_time)
        x_bar = epoch_min(t.exit_date, t.exit_time)
        lock = s.locks.get((t.entry_date, t.entry_time))
        if lock:
            sl, tp, btm, top = lock
            R = t.entry_price - sl
        else:  # 引擎停損：進場那根就出場
            sig = [g for g in s.signals if epoch_min(g[0], g[1]) < e_bar][-1]
            R, sl, tp, btm, top = sig[2], t.entry_price - sig[2], float("nan"), float("nan"), float("nan")
        i0 = int(np.searchsorted(ts, e_bar - 15, side="right"))
        while i0 < len(ts) and hi[i0] < t.entry_price and ts[i0] <= e_bar:
            i0 += 1
        lab = t.exit_label
        if lab == "CL_TP":
            j = int(np.searchsorted(ts, x_bar - 15, side="right"))
            while hi[j] < t.exit_price and ts[j] < x_bar:
                j += 1
        elif lab in ("CL_SL", "ENGINE_STOP"):
            j = int(np.searchsorted(ts, x_bar - 15, side="right")) if lab == "CL_SL" else i0
            while lo[j] > t.exit_price and ts[j] < x_bar:
                j += 1
        else:  # 市價出場：出場那根的第一分鐘
            j = int(np.searchsorted(ts, x_bar - 15, side="right"))
        seg_h, seg_l = hi[i0:j + 1], lo[i0:j + 1]
        mfe = float(seg_h.max() - t.entry_price)
        mae = float(t.entry_price - seg_l.min())
        k_mfe = int(np.argmax(seg_h))
        # MFE 之前最深的浮虧（先跌後漲的程度）
        mae_before = float(t.entry_price - seg_l[:k_mfe + 1].min())
        gross = t.exit_price - t.entry_price
        net = t.net_ntd(TXF) / 400
        ph, pl = hi[j + 1:j + 1 + POST_MIN], lo[j + 1:j + 1 + POST_MIN]
        rows.append(dict(
            entry=ts_str(t.entry_date, t.entry_time), exit=ts_str(t.exit_date, t.exit_time), year=mc_date_to_date(t.entry_date).year,
            exit_label="Stop Loss" if lab == "ENGINE_STOP" else lab, entry_px=t.entry_price, exit_px=t.exit_price,
            R=round(R, 1), sl=round(sl, 1), tp=round(tp, 1) if tp == tp else "", box_btm=btm if btm == btm else "",
            box_top=top if top == top else "", tp_R=round((tp - t.entry_price) / R, 3) if tp == tp else "",
            gross_pts=gross, net_pts=net, mfe_pts=mfe, mae_pts=mae, mfe_R=round(mfe / R, 3), mae_R=round(mae / R, 3),
            net_R=round(net / R, 3), mae_before_mfe_R=round(mae_before / R, 3), min_to_mfe=int(ts[i0 + k_mfe] - ts[i0]),
            hold_min=int(ts[j] - ts[i0]),
            post_up_R=round(float(ph.max() - t.exit_price) / R, 3) if len(ph) else "",
            post_dn_R=round(float(t.exit_price - pl.min()) / R, 3) if len(pl) else ""))

    with (out / "l3_exit_trades.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"逐筆檔：{out / 'l3_exit_trades.csv'}（{len(rows)} 列）")

    def table_by_exit(rs, title):
        print(f"\n## {title}（每口點數；淨＝扣成本）")
        print("出場        筆數  淨平均  MFE平均  吐回平均  MFE中位(R)  淨合計    MFE合計   效率")
        groups = {}
        for r in rs:
            groups.setdefault(r["exit_label"], []).append(r)
        for k in sorted(groups, key=lambda k: -len(groups[k])) + ["全部"]:
            g = rs if k == "全部" else groups[k]
            n = len(g)
            net = sum(r["net_pts"] for r in g)
            mfe = sum(r["mfe_pts"] for r in g)
            give = sum(r["mfe_pts"] - r["gross_pts"] for r in g) / n
            print(f"{k:12s} {n:4d} {net / n:7.1f} {mfe / n:8.1f} {give:8.1f} {st.median([r['mfe_R'] for r in g]):10.2f} "
                  f"{net:9.0f} {mfe:9.0f} {net / mfe if mfe else 0:6.1%}")

    table_by_exit(rows, "1. 依出場方式（全期）")
    table_by_exit([r for r in rows if r["year"] <= 2021], "1a. 2017–2021")
    table_by_exit([r for r in rows if r["year"] >= 2022], "1b. 2022–2026")

    print("\n## 2. 最大浮盈（MFE，以 R 計）分組：最後結果")
    print("MFE 區間      筆數  最後虧錢  虧錢合計(點)  最後平均(R)  最後平均(點)")
    edges = [0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 99]
    for a, b in zip(edges[:-1], edges[1:]):
        g = [r for r in rows if a <= r["mfe_R"] < b]
        if not g:
            continue
        neg = [r for r in g if r["net_pts"] < 0]
        print(f"[{a:4.2f},{b:5.2f})  {len(g):4d}  {len(neg):6d}  {sum(r['net_pts'] for r in neg):11.0f}  "
              f"{st.mean(r['net_R'] for r in g):10.2f}  {st.mean(r['net_pts'] for r in g):10.1f}")

    print("\n## 3. 虧損單：曾經浮盈多少才轉虧（停損出場 CL_SL）")
    sl = [r for r in rows if r["exit_label"] == "CL_SL"]
    for k in (0.25, 0.5, 0.75, 1.0):
        g = [r for r in sl if r["mfe_R"] >= k]
        print(f"MFE ≥ {k:4.2f}R：{len(g):3d}／{len(sl)} 筆，這些筆最後合計 {sum(r['net_pts'] for r in g):8.0f} 點")
    g = [r for r in sl if r["mfe_R"] >= 0.5]
    if g:
        print(f"   其中到 MFE 的分鐘數：中位 {st.median(r['min_to_mfe'] for r in g):.0f}、"
              f"持倉中位 {st.median(r['hold_min'] for r in g):.0f}")

    print("\n## 4. 停利單（CL_TP）：停利多遠、到停利前跌多深、出場後又漲多少")
    tp = [r for r in rows if r["exit_label"] == "CL_TP"]
    tpr = [r["tp_R"] for r in tp]
    print(f"停利距離（R）：中位 {q(tpr, 50):.2f}、25% {q(tpr, 25):.2f}、75% {q(tpr, 75):.2f}")
    allr = [r["tp_R"] for r in rows if r["tp_R"] != ""]
    print(f"全部有鎖價的單，停利距離（R）：中位 {q(allr, 50):.2f}、25% {q(allr, 25):.2f}、75% {q(allr, 75):.2f}")
    mb = [r["mae_before_mfe_R"] for r in tp]
    for k in (0.25, 0.5, 0.75):
        print(f"到停利前曾跌到 −{k:.2f}R 以下：{sum(1 for x in mb if x >= k)}／{len(tp)} 筆")
    up = [r["post_up_R"] for r in tp if r["post_up_R"] != ""]
    print(f"出場後 {POST_MIN} 分鐘內再往上：中位 {q(up, 50):.2f}R；≥0.5R {sum(1 for x in up if x >= 0.5)} 筆、"
          f"≥1R {sum(1 for x in up if x >= 1)} 筆、≥2R {sum(1 for x in up if x >= 2)} 筆（共 {len(up)}）")

    print("\n## 5. 箱體結束出場（CL_BreakExit）：出在箱頂之上還是箱底之下")
    br = [r for r in rows if r["exit_label"] == "CL_BreakExit" and r["box_top"] != ""]
    above = [r for r in br if r["exit_px"] >= r["box_top"]]
    below = [r for r in br if r["exit_px"] <= r["box_btm"]]
    mid = [r for r in br if r not in above and r not in below]
    for name, g in (("出在箱頂以上", above), ("出在箱底以下", below), ("箱體中間", mid)):
        if g:
            print(f"{name}：{len(g)} 筆，淨平均 {st.mean(r['net_pts'] for r in g):.1f} 點、MFE 平均 {st.mean(r['mfe_pts'] for r in g):.1f} 點、"
                  f"出場後 {POST_MIN} 分鐘再往上中位 {q([r['post_up_R'] for r in g if r['post_up_R'] != ''], 50):.2f}R")
    print("（箱頂、箱底用進場時鎖住的箱體；箱體在持倉中重新定位時會有落差）")

    print("\n## 6. 留在桌上的錢（每口點數合計，未扣成本）")
    mfe_all = sum(r["mfe_pts"] for r in rows)
    gross_all = sum(r["gross_pts"] for r in rows)
    print(f"MFE 合計 {mfe_all:,.0f}；實拿（毛）{gross_all:,.0f}；差 {mfe_all - gross_all:,.0f}")
    for k in ("CL_TP", "CL_SL", "CL_BreakExit"):
        g = [r for r in rows if r["exit_label"] == k]
        print(f"  {k:13s} 吐回 {sum(r['mfe_pts'] - r['gross_pts'] for r in g):9,.0f} 點")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
