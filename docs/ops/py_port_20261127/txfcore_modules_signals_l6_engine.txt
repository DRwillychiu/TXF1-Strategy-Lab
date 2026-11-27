"""L6 用的 5 分 K 撮合引擎（MC12 傳統模式、IOG 關），由 S16 161 筆與 L6 145 筆逐筆考題實證：

  - 訊號在 K 棒收盤產生，下一根成交；市價單＝下一根開盤價
  - 停損／限價價位進位到整點（買停損往上、買限價往下、賣停損往下）
  - 開盤已越過觸發價 → 成交在開盤價
  - 同根多張出場單：市價優先；否則依 K 棒路徑（開盤離高點近 → 先高後低，反之先低後高）
  - SetStopLoss 只在空手時呼叫 → 引擎停損只在進場那根有效，標籤 "Stop Loss"
  - 成本：每口每邊 1,000 元（市價、停損），限價單不計；2 口、1 點 200 元

和 `strategies/s16_s_v1_26.py`（S16 研究引擎）的撮合段同一套規則；L6 組裝檔用這份。
策略每根呼叫 script.on_bar(i, cb, pos, entry_px) → （這一根收盤掛的單 list[OrderSpec], 下一根進場時的引擎停損距離）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime

from txfcore.types.orders import OrderType, Side

BPV = 200.0
QTY = 2
SLIP_PER_LOT_SIDE = 1000.0
MAX_BARS_BACK = 100


@dataclass(slots=True)
class Trade:
    entry_dt: datetime
    entry_label: str
    entry_px: float
    exit_dt: datetime | None = None
    exit_label: str = ""
    exit_px: float = 0.0
    entry_slip: float = 0.0
    exit_slip: float = 0.0
    sig_i: int = -1

    @property
    def net_ntd(self) -> float:
        return (self.entry_px - self.exit_px) * BPV * QTY - self.entry_slip - self.exit_slip


@dataclass
class Result:
    trades: list[Trade] = field(default_factory=list)


def _tick(price: float, kind: OrderType, side: Side) -> float:
    if kind is OrderType.MARKET:
        return price
    up = side is Side.BUY_TO_COVER and kind is OrderType.STOP        # 買停損往上；買限價、賣停損往下
    return float(math.ceil(price - 1e-9)) if up else float(math.floor(price + 1e-9))


def run_short(bars, script) -> Result:
    res = Result()
    pos, trade, entry_px = 0, None, 0.0
    pending: list = []
    guard_next = 0.0
    slip = SLIP_PER_LOT_SIDE * QTY

    def close_trade(dt, label, px, s):
        nonlocal pos, trade
        trade.exit_dt, trade.exit_label, trade.exit_px, trade.exit_slip = dt, label, px, s
        res.trades.append(trade)
        trade, pos = None, 0

    for i in range(len(bars)):
        b = bars[i]
        if i > 0 and pending:
            orders, pending = pending, []
            if pos == 0:
                e = orders[0]
                fill = None
                if e.order_type is OrderType.MARKET:
                    fill = (b.o, "open")
                else:                                           # 賣出停損（再進場）
                    px = _tick(e.price, OrderType.STOP, Side.SELL_SHORT)
                    if b.o <= px:
                        fill = (b.o, "open")
                    elif b.l <= px:
                        fill = (px, "intrabar")
                if fill:
                    pos, entry_px = -1, fill[0]
                    trade = Trade(b.dt, e.label, entry_px, entry_slip=slip, sig_i=i - 1)
                    stop = _tick(entry_px + guard_next, OrderType.STOP, Side.BUY_TO_COVER)
                    if fill[1] == "open":
                        hit = b.h >= stop
                    else:                                       # 盤中進場：之後的路徑
                        high_first = (b.h - b.o) <= (b.o - b.l)
                        hit = (b.c >= stop) if high_first else (b.h >= stop)
                    if hit:
                        close_trade(b.dt, "Stop Loss", stop, slip)
            elif pos == -1:
                mkt = [o for o in orders if o.order_type is OrderType.MARKET]
                if mkt:
                    close_trade(b.dt, mkt[0].label, b.o, slip)
                else:
                    stops = [(o, _tick(o.price, OrderType.STOP, Side.BUY_TO_COVER)) for o in orders
                             if o.order_type is OrderType.STOP]
                    lims = [(o, _tick(o.price, OrderType.LIMIT, Side.BUY_TO_COVER)) for o in orders
                            if o.order_type is OrderType.LIMIT]
                    done = False
                    gs = [s for s in stops if b.o >= s[1]]
                    if gs:
                        close_trade(b.dt, gs[0][0].label, b.o, slip); done = True
                    gl = [s for s in lims if b.o <= s[1]]
                    if not done and gl:
                        close_trade(b.dt, gl[0][0].label, b.o, 0.0); done = True
                    if not done:
                        high_first = (b.h - b.o) <= (b.o - b.l)
                        hs = sorted([s for s in stops if b.h >= s[1]], key=lambda s: s[1])
                        hl = sorted([s for s in lims if b.l <= s[1]], key=lambda s: -s[1])
                        first, second = ((hs, "S"), (hl, "L")) if high_first else ((hl, "L"), (hs, "S"))
                        for grp, k in (first, second):
                            if grp:
                                o, px = grp[0]
                                close_trade(b.dt, o.label, px, slip if k == "S" else 0.0)
                                break
        cb = i - MAX_BARS_BACK + 1          # MC CurrentBar
        if cb < 1:
            continue
        pending, g = script.on_bar(i, cb, pos, entry_px)
        if g is not None:
            guard_next = g
    return res
