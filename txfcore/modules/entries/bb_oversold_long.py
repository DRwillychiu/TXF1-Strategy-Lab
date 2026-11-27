"""進場模組：布林下軌超賣搶反彈（S15 多方研究版，2026-11-23）。

只管「要不要進場、掛什麼單」。出場一律在 `modules/exits/bb_revert_long.py`。
指標口徑照 MC 內建函數：
  BollingerBand ＝ Average ± k × StdDev（母體標準差）
  RSI           ＝ MC RSI（Wilder 平滑，前 len 根用簡單平均起算）
  AvgTrueRange  ＝ TrueRange 的簡單平均
"""
from __future__ import annotations

import numpy as np

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.types.orders import OrderType, Side

ORDERS = (
    OrderRow("BB_LE", "Buy", "Market", "下一根開盤", "全部（2 口）",
             "空手、前一根收盤 < 布林下軌、前一根 RSI < 超賣線、SMA 長均線比 N 根前高、"
             "（選用）前一根（下軌 − 收盤）≥ 偏離倍數 × ATR"),
)


def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        cs = np.cumsum(np.r_[0.0, x])
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def stdev_pop(x: np.ndarray, n: int) -> np.ndarray:
    m = sma(x, n)
    m2 = sma(x * x, n)
    return np.sqrt(np.maximum(m2 - m * m, 0.0))


def rsi_mc(c: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(c), np.nan)
    if len(c) <= n:
        return out
    d = np.diff(c)
    up, dn = np.maximum(d, 0.0), np.maximum(-d, 0.0)
    au, ad = up[:n].mean(), dn[:n].mean()
    for i in range(n, len(c)):
        if i > n:
            au += (up[i - 1] - au) / n
            ad += (dn[i - 1] - ad) / n
        out[i] = 100.0 if ad == 0 else 100.0 - 100.0 / (1.0 + au / ad)
    return out


def atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, n: int) -> np.ndarray:
    pc = np.r_[np.nan, c[:-1]]
    tr = np.where(np.isnan(pc), h - l, np.maximum(h, pc) - np.minimum(l, pc))
    return sma(tr, n)


def indicators(h, l, c, bb_len=20, bb_mult=2.0, rsi_len=14, sma_len=60, atr_len=14) -> dict:
    mid = sma(c, bb_len)
    sd = stdev_pop(c, bb_len)
    return dict(mid=mid, lower=mid - bb_mult * sd, rsi=rsi_mc(c, rsi_len), trend=sma(c, sma_len),
                atr=atr(h, l, c, atr_len))


def setup(prev_close: float, prev_lower: float, prev_rsi: float, prev_atr: float, trend_now: float,
          trend_ago: float, rsi_os: float, dev_atr: float) -> bool:
    """訊號：全部用已收盤的 K 棒（前一根＋本根 SMA），沒有前視。dev_atr ≤ 0 ＝ 不用偏離門檻。"""
    vals = (prev_close, prev_lower, prev_rsi, trend_now, trend_ago)
    if any(v != v for v in vals):                # NaN ＝ 暖機中
        return False
    if not (prev_close < prev_lower and prev_rsi < rsi_os and trend_now > trend_ago):
        return False
    if dev_atr > 0:
        if prev_atr != prev_atr or prev_atr <= 0:
            return False
        return (prev_lower - prev_close) >= dev_atr * prev_atr
    return True


def entry_order(allowed: bool, flat: bool, ok: bool) -> OrderSpec | None:
    """空手且 setup 成立 → 下一根開盤市價買進。"""
    if allowed and flat and ok:
        return OrderSpec("BB_LE", Side.BUY, OrderType.MARKET)
    return None
