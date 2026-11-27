"""S3_S 出場重播與出場優化（標準：docs/ops/S3S_rerun_20261120/S3S_exit_opt_criteria_20261121.md，看結果前寫死）。
進場固定用 MC 報表的 86 筆；出場用 TXF1 1 分 K 照現行程式（v1.9.6）重播。推論，非 MC 實證。

Usage: python -I scripts/research/s3s_rerun_20261120/s3s_exit_replay.py <TXF1 1 分鐘.txt> <S3_S MC 報表.xls> <out.md>
"""
import bisect
import datetime as dt
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_mc_trades import load, trades  # noqa: E402
from s3s_deep_dive import bucket_end  # noqa: E402

BPV, LOTS, SLIP = 200, 2, 1000      # MC 口徑：大台、2 口、滑價每口每邊 1,000
TO_MICRO = 20
import os
VOL_MODE = os.environ.get("S3S_VOL", "updown")   # MC Volume 對應的欄位（重現關卡決定）
CUT = dt.datetime(2026, 7, 26)


# ---------------------------------------------------------------- 資料
def load_1m(path, y0=2019):
    ts, O, H, L, C, V = [], [], [], [], [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        next(f)
        for ln in f:
            p = ln.split(",")
            y = int(p[0][:4])
            if y < y0:
                continue
            yy, mm, dd = map(int, p[0].split("/"))
            ts.append(dt.datetime(yy, mm, dd, int(p[1][:2]), int(p[1][3:5])))
            O.append(float(p[2])); H.append(float(p[3])); L.append(float(p[4])); C.append(float(p[5]))
            vm = VOL_MODE
            V.append(0.0 if vm == "zero" else float(p[8]) if vm == "total" else float(p[6]) + float(p[7]) if vm == "updown"
                     else float(p[9]) + float(p[10]) if vm == "ticks" else float(p[11]))
    return ts, O, H, L, C, V


class Market:
    def __init__(self, path):
        self.ts, self.O, self.H, self.L, self.C, self.V = load_1m(path)
        n = len(self.ts)
        # 1 分 K 真實波幅、量的前綴和（AvgTrueRange / Average 含當根）
        tr = [self.H[0] - self.L[0]] + [max(self.H[i], self.C[i - 1]) - min(self.L[i], self.C[i - 1]) for i in range(1, n)]
        self.ptr = [0.0]; self.pv = [0.0]
        for i in range(n):
            self.ptr.append(self.ptr[-1] + tr[i]); self.pv.append(self.pv[-1] + self.V[i])
        # 60 分 K
        ends, hi, lo, cl, last_idx = [], [], [], [], []
        for i, t in enumerate(self.ts):
            e = bucket_end(t)
            if ends and ends[-1] == e:
                hi[-1] = max(hi[-1], self.H[i]); lo[-1] = min(lo[-1], self.L[i]); cl[-1] = self.C[i]; last_idx[-1] = i
            else:
                ends.append(e); hi.append(self.H[i]); lo.append(self.L[i]); cl.append(self.C[i]); last_idx.append(i)
        atr, mid, trs = [], [], []
        for k in range(len(ends)):
            trs.append(hi[k] - lo[k] if k == 0 else max(hi[k], cl[k - 1]) - min(lo[k], cl[k - 1]))
            atr.append(sum(trs[-14:]) / 14 if k >= 13 else None)
            mid.append(sum(cl[k - 44:k + 1]) / 45 if k >= 44 else None)
        self.e60, self.atr60, self.mid60, self.cl60 = ends, atr, mid, cl
        # 每根 1 分 K：對應「最後一根已收完的 60 分 K」索引；以及這根是不是 60 分 K 收盤
        self.k60 = [0] * n
        closing = set(last_idx)
        self.is60close = [False] * n
        k = -1
        for i in range(n):
            if i in closing:
                k += 1; self.is60close[i] = True
            self.k60[i] = k

    def atr1(self, j, n):
        a = max(0, j - n + 1)
        return (self.ptr[j + 1] - self.ptr[a]) / (j + 1 - a)

    def avgv(self, j, n):
        a = max(0, j - n + 1)
        return (self.pv[j + 1] - self.pv[a]) / (j + 1 - a)

    def atr_now(self, j):
        k = self.k60[j]
        while k >= 0 and self.atr60[k] is None:
            k -= 1
        return self.atr60[k]


# ---------------------------------------------------------------- 1 分鐘警報（照程式 SECTION 9.5）
def ml_trigger(m, j, ep, frozen, act=20, thr=35):
    O, H, L, C, V = m.O, m.H, m.L, m.C, m.V
    if not (frozen > 0 and C[j] - ep > frozen * act / 100):
        return False
    av = m.avgv(j, 15)
    body = abs(C[j] - O[j]); lsh = min(C[j], O[j]) - L[j]
    s = {}
    s["A1"] = 3 if (C[j] > O[j] and body > 0 and lsh > 2 * body and av > 0 and V[j] > 2 * av) else 0
    s["A2"] = 3 if (C[j] > O[j] and C[j - 1] < O[j - 1] and C[j] > O[j - 1] and O[j] < C[j - 1]) else 0
    up = 0
    if C[j] > C[j - 1]:
        up = 1
        if C[j - 1] > C[j - 2]:
            up = 2
    s["A4"] = 2 if up >= 2 else 0
    b0, b1, b2 = abs(C[j] - O[j]), abs(C[j - 1] - O[j - 1]), abs(C[j - 2] - O[j - 2])
    s["A6"] = 3 if (C[j] > O[j] and C[j - 1] > O[j - 1] and C[j - 2] > O[j - 2] and b0 > b1 > b2 > 0) else 0
    s["B1"] = 3 if (av > 0 and V[j] > 2 * av and C[j] > O[j]) else 0
    s["B2"] = 3 if (V[j] > V[j - 1] and C[j] > C[j - 1] and V[j - 1] > V[j - 2] and C[j - 1] > C[j - 2]) else 0
    cur, prv = C[j] - C[j - 5], C[j - 1] - C[j - 6]
    s["C1"] = 3 if (cur > prv and cur > 0) else 0
    s["C2"] = 3 if (C[j] - C[j - 5] > 30) else 0
    s["D2"] = 2 if O[j] > H[j - 1] else 0
    s["D3"] = 2 if C[j] > ep else 0
    al = m.atr1(j, 90)
    s["E3"] = 3 if (al > 0 and m.atr1(j, 3) > 2.5 * al) else 0
    score = sum(s.values())
    cats = sum(1 for g in (("A1", "A2", "A4", "A6"), ("B1", "B2"), ("C1", "C2"), ("D2", "D3"), ("E3",)) if sum(s[x] for x in g) > 0)
    return score / 30 * 100 >= thr and cats >= 3


# ---------------------------------------------------------------- 一筆交易重播
def replay(m, e_time, ep, force_exit=None, cap_pct=None, be_k=None, trail_m=None,
           tp_mult=2.0, sp_trig=2.0, stop_mult=3.25, ml_act=20, ml_thr=35, ml_on=True):
    """回傳 [(出場時間, 出場價, 口數, 標籤, 是否市價/停損(有滑價))]"""
    j = bisect.bisect_left(m.ts, e_time)
    if j >= len(m.ts) or m.ts[j] != e_time:
        return None
    sig_k = m.k60[j]                       # 訊號那根 60 分 K（進場在它收盤後下一根 1 分 K）
    frozen = stop_mult * m.atr_now(j)
    cap = ep * cap_pct / 100 if cap_pct else None
    lots = {1: True, 2: True}              # 兩口是否還在
    peak, armed, fired1m, be_on = 0.0, False, False, False
    low_since = ep
    tp1_done = False
    out = []
    pending_mkt = None
    n = len(m.ts)
    while j < n - 1 and any(lots.values()):
        t = m.ts[j]
        # ---- 本根（j）內成交：引擎停損上限（盤中立即）
        if cap is not None and m.H[j] >= ep + cap:
            px = max(ep + cap, m.O[j])
            for k in [k for k, v in lots.items() if v]:
                out.append((t, px, 1, "CAP", True)); lots[k] = False
            break
        if force_exit and t >= force_exit[0]:
            for k in [k for k, v in lots.items() if v]:
                out.append((t, m.O[j], 1, force_exit[1], True)); lots[k] = False
            break
        # ---- 本根收盤評估（MC 在每根 1 分 K 收盤跑程式）
        atr = m.atr_now(j)
        peak = max(peak, ep - m.L[j]); low_since = min(low_since, m.L[j])
        if not armed and peak >= atr * sp_trig:
            armed = True
        retain = 90 if peak >= 300 else 85 if peak >= 200 else 80 if peak >= 100 else 70
        floor = ep - peak * retain / 100
        if be_k is not None and peak >= be_k * atr:
            be_on = True
        orders = []   # (kind, price, lots_keys, label)
        live = [k for k, v in lots.items() if v]
        runner_mode = trail_m is not None and tp1_done
        if not runner_mode and armed and m.C[j] >= floor:
            orders.append(("MKT", None, live, "SX_VS_SP_Armed"))
        elif not runner_mode and ml_on and not fired1m and ml_trigger(m, j, ep, frozen, ml_act, ml_thr):
            orders.append(("MKT", None, live, "SX_VS_1M_Exit")); fired1m = True
        else:
            tp_keys = [1] if trail_m is not None else live
            tp_keys = [k for k in tp_keys if lots.get(k)]
            if tp_keys:
                orders.append(("LMT", ep - tp_mult * atr, tp_keys, "SX_VS_TP"))
            if m.is60close[j]:
                bars_since = m.k60[j] - sig_k
                k = m.k60[j]
                if bars_since >= 2 and m.mid60[k] is not None and m.cl60[k] > m.mid60[k]:
                    orders.append(("MKT", None, live, "SX_VS_Mid"))
                elif bars_since >= 35:
                    orders.append(("MKT", None, live, "SX_VS_TimeStop"))
            if runner_mode:
                stop = min(ep, low_since + trail_m * atr)
                orders.append(("STP", stop, [k for k in live if k == 2], "TRAIL"))
            elif armed:
                orders.append(("STP", floor, live, "SX_VS_SP"))
            else:
                lvl = ep if be_on else ep + frozen
                orders.append(("STP", lvl, live, "BE" if be_on else "SX_VS_SL"))
        # ---- 下一根（j+1）成交
        j += 1
        o, h, l = m.O[j], m.H[j], m.L[j]
        mk = [x for x in orders if x[0] == "MKT"]
        if mk:
            for k in mk[0][2]:
                if lots[k]:
                    out.append((m.ts[j], o, 1, mk[0][3], True)); lots[k] = False
            continue
        fills = []
        for kind, px, keys, lab in orders:
            if kind == "LMT" and l <= px:
                fills.append((abs(o - px), min(px, o), keys, lab, False))
            if kind == "STP" and h >= px:
                fills.append((abs(o - px), max(px, o), keys, lab, True))
        fills.sort(key=lambda z: z[0])      # 離開盤價近的先成交
        for _, px, keys, lab, slip in fills:
            for k in keys:
                if lots[k]:
                    out.append((m.ts[j], px, 1, lab, slip)); lots[k] = False
                    if lab == "SX_VS_TP" and trail_m is not None:
                        tp1_done = True
    return out


def pnl(ep, fills):
    """大台口徑淨利（同 MC）：進場市價每口滑價 1,000；出場市價／停損每口 1,000，限價不計。"""
    tot = 0.0
    for _, px, q, _, slip in fills:
        tot += (ep - px) * BPV * q - SLIP * q - (SLIP * q if slip else 0)
    return tot


def run(m, T, **kw):
    res, busy_until = [], None
    for t in T:
        e = t["e"]
        if busy_until and e <= busy_until:
            continue
        force = (t["x"], t["exit_label"]) if t["exit_label"] in ("SX_VS_HolFlat", "SX_VS_Settlement") else None
        f = replay(m, e, t["entry_px"], force_exit=force, **kw)
        if not f:
            continue
        busy_until = max(x[0] for x in f)
        res.append(dict(e=e, x=busy_until, net=pnl(t["entry_px"], f) / TO_MICRO, fills=f, mc=t))
    return res


def summary(res):
    eq = pk = mdd = 0.0
    for r in sorted(res, key=lambda r: r["x"]):
        eq += r["net"]; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    a = sum(r["net"] for r in res if r["e"] < CUT); b = sum(r["net"] for r in res if r["e"] >= CUT)
    y22 = sum(r["net"] for r in res if r["e"].year == 2022)
    return dict(n=len(res), net=eq, mdd=mdd, worst=min(r["net"] for r in res), a=a, b=b, y22=y22,
                win=sum(r["net"] > 0 for r in res) / len(res) * 100)


def main():
    f1, rep, out = sys.argv[1:4]
    m = Market(f1)
    T = trades(load(rep))
    for t in T:
        t["e"] = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M"); t["x"] = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M")
    L = ["# S3_S 出場重播與優化（推論，Python）", "", "標準：`S3S_exit_opt_criteria_20261121.md`（看結果前寫死）", ""]
    base = run(m, T)
    # 重現關卡
    ok = 0; rows = []
    for r in base:
        mc = r["mc"]; last = max(r["fills"], key=lambda z: z[0])
        dtm = abs((last[0] - mc["x"]).total_seconds()) / 60; dpx = abs(last[1] - mc["exit_px"])
        same = dtm <= 2 and dpx <= 5
        ok += same
        if not same:
            rows.append(f"| {mc['entry_dt']} | {mc['exit_label']} {mc['exit_dt']} @{mc['exit_px']} | {last[3]} {last[0]:%Y-%m-%d %H:%M} @{last[1]:.0f} | {mc['net_ntd'] / 20:,.0f} → {r['net']:,.0f} |")
    mc_net = sum(t["net_ntd"] for t in T) / TO_MICRO
    B = summary(base)
    gate = ok / len(base) >= 0.8 and abs(B["net"] - mc_net) / mc_net <= 0.05
    L += ["## 零、重現關卡（基準版重播 vs MC）",
          f"- 出場相同（時間 ≤2 分、價格 ≤5 點）：{ok} / {len(base)}（{ok / len(base) * 100:.0f}%）",
          f"- 淨利：重播 {B['net']:,.0f} vs MC {mc_net:,.0f}（差 {(B['net'] - mc_net) / mc_net * 100:+.1f}%）",
          f"- **{'通過，往下看改版' if gate else '未通過，依規則停止，先修重播器'}**", "",
          "| 進場 | MC 出場 | 重播出場 | 淨利 MC → 重播 |", "|---|---|---|---|"] + rows
    if not gate:
        Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
        sys.stdout.buffer.write(("\n".join(L) + "\n").encode("utf-8"))
        return

    def line(name, S):
        return (f"| {name} | {S['n']} | {S['net']:,.0f} | {S['mdd']:,.0f} | {S['worst']:,.0f} | {S['a']:,.0f} | {S['b']:,.0f} | {S['y22']:,.0f} | {S['win']:.0f}% |")
    hdr = ["| 版本 | 筆數 | 淨利 | 最深回落 | 單筆最大虧 | 優化期（至 7/25） | 樣本外（7/26 起） | 2022 | 勝率 |", "|---|---|---|---|---|---|---|---|---|"]
    L += ["", "## 一、各類改法（微台 2 口）"] + hdr + [line("基準（現行）", B)]
    grids = [("A 停損上限 %", "cap_pct", (0.75, 1.0, 1.25, 1.5, 2.0)),
             ("B 保本 k×ATR", "be_k", (0.75, 1.0, 1.25, 1.5)),
             ("C 分口追蹤 m×ATR", "trail_m", (1.0, 1.5, 2.0, 3.0))]
    allres = {}
    for name, key, vals in grids:
        for v in vals:
            S = summary(run(m, T, **{key: v}))
            allres[(key, v)] = S
            L.append(line(f"{name} = {v}", S))

    def passes(S):
        return [S["net"] >= B["net"], S["worst"] >= -10000, S["mdd"] <= B["mdd"],
                S["a"] >= 0.9 * B["a"], S["b"] >= 0.9 * B["b"], S["y22"] >= B["y22"] - 2000]
    L += ["", "## 二、逐條判定（1 淨利 ≥ 基準／2 單筆最大虧 ≤ 10,000／3 回落 ≤ 基準／4a 優化期 ≥ 90%／4b 樣本外 ≥ 90%／6 2022 ≥ 基準−2,000；5 高原）",
          "| 版本 | 1 | 2 | 3 | 4a | 4b | 6 | 5 高原 | 判定 |", "|---|---|---|---|---|---|---|---|---|"]
    for name, key, vals in grids:
        for i, v in enumerate(vals):
            c = passes(allres[(key, v)])
            nb = [allres[(key, vals[x])] for x in (i - 1, i + 1) if 0 <= x < len(vals)]
            plateau = all(s["net"] >= B["net"] for s in nb)
            ok_all = all(c) and plateau
            L.append(f"| {name} = {v} | " + " | ".join("✓" if x else "✗" for x in c) + f" | {'✓' if plateau else '✗'} | {'通過' if ok_all else '—'} |")
    Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
    sys.stdout.buffer.write(("\n".join(L) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
