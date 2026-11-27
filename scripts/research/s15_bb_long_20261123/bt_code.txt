"""S15 BB 多方搶反彈：60 分 K 回測核心（研究用，推論；未對 MC 報表）。

成交口徑（照 mc_compat 的精神，用 1 分 K 路徑判斷先後）：
  - 進場：訊號在 bar i 收盤成立 → bar i+1 開盤市價。
  - 出場單在每根持倉 K 棒收盤後掛，下一根有效；進場那根不掛（原稿 MarketPosition 判斷在收盤）。
  - 停損：開盤已破 → 開盤價；否則觸價價。停利限價（中軌）：開盤已高於 → 開盤價；否則限價。
  - 同一根 1 分 K 同時碰到停損與停利 → 算停損（保守）。
  - 價位進位到 1 點（賣停損往下、賣限價往上）。
成本（每口大台來回）：滑價 2 點 ＋ 手續費 2 × FEE ＋ 期交稅 2 × 0.00002 × 價格 × 200。
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from txfcore.modules.entries import bb_oversold_long as ent  # noqa: E402
from txfcore.modules.exits import bb_revert_long as ex  # noqa: E402
from txfcore.quotes import fast  # noqa: E402

PV = 200          # 大台每點
SLIP_RT = 2.0     # 每口來回 2 點
FEE = 50.0        # 每口每邊手續費（元，待確認：依券商）
TAX = 0.00002     # 期交稅每邊


@dataclass
class Data:
    ts: np.ndarray; o: np.ndarray; h: np.ndarray; l: np.ndarray; c: np.ndarray; t: np.ndarray
    m_ts: np.ndarray; m_h: np.ndarray; m_l: np.ndarray; m_o: np.ndarray
    ind: dict


def load(path: str, start_mc_date: int = 1000101) -> Data:
    mins = fast.load_minutes(path).between(start_mc_date)
    b = mins.bars(60)
    ind = ent.indicators(b.h, b.l, b.c)
    return Data(b.ts, b.o, b.h, b.l, b.c, b.mc_time, mins.ts, mins.h, mins.l, mins.o, ind)


def signals(d: Data, rsi_os=30.0, dev_atr=0.0, trend="up", trend_lb=5) -> np.ndarray:
    """sig[i] ＝ bar i 收盤時進場條件成立（用 bar i−1 收盤、指標；trend 用 bar i 對 bar i−lb）。向量版，與 ent.setup 同義（考題核對）。"""
    I = d.ind
    n = len(d.c)
    pc, pl, pr, pa = (np.r_[np.nan, x[:-1]] for x in (d.c, I["lower"], I["rsi"], I["atr"]))
    tr_now, tr_ago = I["trend"], np.r_[np.full(trend_lb, np.nan), I["trend"][:-trend_lb]]
    with np.errstate(invalid="ignore"):
        ok = (pc < pl) & (pr < rsi_os)
        if trend == "up":
            ok &= tr_now > tr_ago
        elif trend == "down":
            ok &= tr_now < tr_ago
        if dev_atr > 0:
            ok &= (pa > 0) & ((pl - pc) >= dev_atr * pa)
    ok[: max(60 + trend_lb, 21)] = False
    return ok & ~np.isnan(pl) & ~np.isnan(pr)


def _fill_bar(d: Data, j: int, sl: float, tp: float) -> tuple[float, str] | None:
    """bar j 內停損／停利誰先到。"""
    a = np.searchsorted(d.m_ts, d.ts[j - 1], side="right") if j > 0 else 0
    z = np.searchsorted(d.m_ts, d.ts[j], side="right")
    if a >= z:
        return None
    if d.o[j] <= sl:
        return d.o[j], "BB_SL"
    if d.o[j] >= tp:
        return d.o[j], "BB_TP"
    hit_sl = d.m_l[a:z] <= sl
    hit_tp = d.m_h[a:z] >= tp
    k_sl = np.argmax(hit_sl) if hit_sl.any() else 10**9
    k_tp = np.argmax(hit_tp) if hit_tp.any() else 10**9
    if k_sl == k_tp == 10**9:
        return None
    if k_sl <= k_tp:
        return sl, "BB_SL"
    return tp, "BB_TP"


def run(d: Data, sl_atr=1.5, dev_atr=0.0, max_bars=5, eod="orig", rsi_os=30.0, trend="up",
        freeze=False) -> list[dict]:
    sig = signals(d, rsi_os, dev_atr, trend)
    idx = np.flatnonzero(sig)
    n = len(d.c)
    trades, busy_until = [], -1
    st = ex.BBRevertLong()
    for s in idx:
        if s <= busy_until or s + 1 >= n:
            continue
        e = s + 1
        ep = d.o[e]
        st.reset()
        j, xp, lab = e, None, None
        while j + 1 < n:
            sl = math.floor(st.on_bar(ep, d.ind["atr"][j], sl_atr, freeze))
            tp = math.ceil(d.ind["mid"][j])
            forced = ex.forced_label(st.bars_held, max_bars, int(d.t[j]), eod)
            j += 1
            if forced:
                xp, lab = d.o[j], forced
                break
            f = _fill_bar(d, j, sl, tp)
            if f:
                xp, lab = f
                break
        if xp is None:
            break
        cost = SLIP_RT + (2 * FEE + TAX * (ep + xp) * PV) / PV
        trades.append(dict(e_ts=int(d.ts[e]), x_ts=int(d.ts[j]), ep=float(ep), xp=float(xp), lab=lab,
                           gross=float(xp - ep), pts=float(xp - ep - cost), bars=int(j - e)))
        busy_until = j  # 出場那根收盤才能再判斷（原稿 MarketPosition[1]＝0 的近似）
    return trades


def stats(tr: list[dict]) -> dict:
    if not tr:
        return dict(n=0, pf=float("nan"), net=0.0, mdd=0.0, win=float("nan"), avg=float("nan"))
    p = np.array([t["pts"] for t in tr])
    gw, gl = p[p > 0].sum(), -p[p < 0].sum()
    eq = np.cumsum(p)
    mdd = float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max())
    return dict(n=len(p), pf=float(gw / gl) if gl > 0 else float("inf"), net=float(p.sum()), mdd=mdd,
                win=float((p > 0).mean()), avg=float(p.mean()))


def mc_year(ts_min: int) -> int:
    return int((np.datetime64("1970-01-01") + np.timedelta64(int(ts_min), "m")).astype("datetime64[Y]").astype(int) + 1970)
