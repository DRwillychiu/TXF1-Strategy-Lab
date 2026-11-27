"""L1 用的 IOG（盤中逐 tick 下單）回測引擎：每根 K 棒 4 個價格點。

MC 報表設定頁：「細部資料：已停用」＝沒有用 1 分 K 放大，IOG 在每根 45M 上只走 4 個點。
MC 的走法：開盤離高點較近 → 開、高、低、收；否則 開、低、高、收。

每個點的順序（MC IOG）：
    1 上一個點掛出的單，對「上一個點 → 這個點」這段價格撮合
      （跨 K 棒的第一個點視為跳空：觸價就以這個點成交）
    2 策略在這個點重算一次，收盤那個點 BarStatus = 2
    3 盤中點掛出的市價單（或已越過的停損單）就在這個點成交
      （2026-11-23 實證：TL_Holiday 4 筆、TL_Settlement 2 筆都成交在 03:45／12:30 那根的開盤價）
    4 其餘的單只活到下一個點
引擎停損（SetStopLoss，每口金額）和策略出場單一起撮合；同一段先碰到的先成交。

成交口徑（MC 11/22 報表設定）：滑價每口每邊 1,000 元（＝大台 5 點），手續費 0。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from txfcore.types.bar import Bar

BPV = 200.0
SLIP_NTD = 1000.0


@dataclass(frozen=True, slots=True)
class Order:
    label: str
    side: str            # "buy" | "sell"
    kind: str            # "market" | "stop"
    price: float = 0.0


@dataclass(slots=True)
class Trade:
    entry_label: str
    entry_date: int
    entry_time: int
    entry_price: float
    exit_label: str
    exit_date: int
    exit_time: int
    exit_price: float
    qty: int

    @property
    def net_ntd(self) -> float:
        return ((self.exit_price - self.entry_price) * BPV - 2 * SLIP_NTD) * self.qty


@dataclass(slots=True)
class Account:
    """MC 內建值：MarketPosition、EntryPrice、TotalTrades、NetProfit。"""
    mp: int = 0
    entry_price: float = 0.0
    entry_label: str = ""
    entry_bar: tuple[int, int] = (0, 0)
    trades: list[Trade] = field(default_factory=list)
    net_profit: float = 0.0

    @property
    def total_trades(self) -> int:
        return len(self.trades)


def tick_path(b: Bar) -> tuple[float, float, float, float]:
    if (b.high - b.open) < (b.open - b.low):
        return (b.open, b.high, b.low, b.close)
    return (b.open, b.low, b.high, b.close)


def _floor(p: float) -> float:
    return float(math.floor(p + 1e-9))


def _ceil(p: float) -> float:
    return float(math.ceil(p - 1e-9))


@dataclass
class Fill:
    order: Order
    price: float
    at: float          # 在這段路徑上被碰到的先後（越小越早）


def _match(orders: list[Order], prev: float, px: float, gap: bool) -> list[Fill]:
    """這段路徑（prev → px）上會成交的單，依碰到的先後排序。"""
    out: list[Fill] = []
    for o in orders:
        if o.kind == "market":
            out.append(Fill(o, px, 1.0))
            continue
        if o.side == "sell":
            s = _floor(o.price)
            if gap:
                if px <= s:
                    out.append(Fill(o, px, 0.0))
            elif prev <= s:                       # 掛出時已在停損價之下
                out.append(Fill(o, px, 1.0))
            elif px <= s:
                out.append(Fill(o, s, (prev - s) / (prev - px)))
        else:
            s = _ceil(o.price)
            if gap:
                if px >= s:
                    out.append(Fill(o, px, 0.0))
            elif prev >= s:
                out.append(Fill(o, px, 1.0))
            elif px >= s:
                out.append(Fill(o, s, (s - prev) / (px - prev)))
    out.sort(key=lambda f: f.at)
    return out


def _apply(acct: Account, f: Fill, b: Bar, qty: int) -> None:
    if f.order.side == "buy":
        acct.mp = 1
        acct.entry_price = f.price
        acct.entry_label = f.order.label
        acct.entry_bar = (b.mc_date, b.mc_time)
    else:
        t = Trade(acct.entry_label, *acct.entry_bar, acct.entry_price,
                  f.order.label, b.mc_date, b.mc_time, f.price, qty)
        acct.trades.append(t)
        acct.net_profit += t.net_ntd
        acct.mp = 0
        acct.entry_price = 0.0


def _live(orders: list[Order], acct: Account, stop_pts: float | None) -> list[Order]:
    cand = list(orders)
    if acct.mp > 0 and stop_pts is not None:
        cand.append(Order("Stop Loss", "sell", "stop", acct.entry_price - stop_pts))
    side = "sell" if acct.mp > 0 else "buy"
    return [o for o in cand if o.side == side]


def run_iog(bars: list[Bar], script, qty: int = 2) -> Account:
    """script.on_tick(i, k, price, is_close, acct) → (orders, stop_loss_points | None)。

    盤中（非收盤點）掛出的市價單、或掛出時已越過的停損單，就在這個點成交；
    其餘的單對下一段路徑撮合。收盤點掛出的單只在下一根開盤那個點有效。
    """
    acct = Account()
    pending: list[Order] = []
    stop_pts: float | None = None
    last_px: float | None = None
    for i, b in enumerate(bars):
        path = tick_path(b)
        for k, px in enumerate(path):
            if last_px is not None and (pending or acct.mp):
                fills = _match(_live(pending, acct, stop_pts), last_px, px, k == 0)
                if fills:
                    _apply(acct, fills[0], b, qty)
            pending, stop_pts = script.on_tick(i, k, px, k == 3, acct)
            if k < 3:
                now = _match(_live(pending, acct, stop_pts), px, px, True)
                if now:
                    _apply(acct, now[0], b, qty)
                    pending = []
            last_px = px
    return acct
