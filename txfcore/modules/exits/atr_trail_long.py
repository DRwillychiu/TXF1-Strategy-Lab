"""出場模組：L1 V1.1.0 多單出場（IOG 逐 tick）——凍結停損、峰值鎖利、MA20 追蹤，取最高者；再加強制出場。

這個模組只管「持倉時掛什麼出場單」；進場一律在 `modules/entries/atr_breakout_long.py`。
最終停損價 final ＝ max(MA20 追蹤, 凍結停損, 鎖利價)；收盤點已跌破 final → 市價（TL_SP_Gap／TL_SL_Gap），
否則依 final 是哪一條，掛 TL_SL／TL_SP／TL_TP／TL_TSL 停損單。強制出場（登錄表到期 ＞ 假日尾盤 ＞ 結算日；停機另掛）排在後面。

IntraBarPersist 三個變數（posbleProfit_Long、stopProfitPrice_L、v_Trail_High）放在 TrailIBP，
盤中每個點都留下，收盤點由組裝檔回到上一根收盤值再算（ibp_mode）。
"""
from __future__ import annotations

from dataclasses import dataclass

from txfcore.modules.orders import OrderRow
from txfcore.modules.signals.l1_iog_engine import Order

ORDERS = (
    OrderRow("TL_SP_Gap", "Sell", "Market", "這個點成交", "全部", "收盤點已跌破最終停損價，且最終停損價 ≥ 進場價"),
    OrderRow("TL_SL_Gap", "Sell", "Market", "這個點成交", "全部", "收盤點已跌破最終停損價，且最終停損價 < 進場價"),
    OrderRow("TL_SL", "Sell", "Stop", "凍結停損：進場價 − max 腿（45 分 ATR、日 ATR、%、點數上限）", "全部",
             "最終停損價 ＝ 凍結停損"),
    OrderRow("TL_SP", "Sell", "Stop", "鎖利價：進場價 ＋ 最大浮盈 ×（1 − 回吐%）", "全部",
             "浮盈達 stopProfitPoints_Long 後、最終停損價 ＝ 鎖利價"),
    OrderRow("TL_TP", "Sell", "Stop", "MA20 − TrailOffset 的最高值", "全部", "最終停損價 ＝ 追蹤價且 ≥ 進場價"),
    OrderRow("TL_TSL", "Sell", "Stop", "MA20 − TrailOffset 的最高值", "全部", "最終停損價 ＝ 追蹤價且 < 進場價"),
    OrderRow("TL_RegistryEnd", "Sell", "Market", "這個點成交", "全部", "持倉、假日登錄表到期"),
    OrderRow("TL_Holiday", "Sell", "Market", "這個點成交", "全部", "持倉、假日尾盤 03:45 起"),
    OrderRow("TL_Settlement", "Sell", "Market", "這個點成交", "全部", "持倉、結算日 12:30 起"),
    OrderRow("TL_Kill", "Sell", "Market", "這個點成交", "全部", "持倉、手動停機開關開啟"),
)


@dataclass
class TrailIBP:
    posbleProfit_Long: float = 0.0
    stopProfitPrice_L: float = 0.0
    v_Trail_High: float = 0.0

    def snapshot(self) -> tuple[float, float, float]:
        return (self.posbleProfit_Long, self.stopProfitPrice_L, self.v_Trail_High)

    def restore(self, s: tuple[float, float, float]) -> None:
        self.posbleProfit_Long, self.stopProfitPrice_L, self.v_Trail_High = s


def exit_orders(v, ibp: TrailIBP, p: dict, mp: int, entry_price: float, close: float, is_close: bool,
                wc: float, mc_time: int, settlement: bool, kill: bool) -> list[Order]:
    """每個價格點呼叫（.pla 第 3、4 段）。空手時重置停損與 IntraBarPersist 變數。"""
    out: list[Order] = []
    if mp > 0:
        ep = entry_price
        v.v_Last_EntryPrice = ep
        if is_close and not v.v_SL_Locked:
            v.Exit_Price_ATR = ep - v.Current_ATR * p["SL_Multiplier"]
            v.Exit_Price_Cap = ep - v.Daily_ATR * p["Daily_Cap_Multiplier"]
            v.Exit_Price_Pct = ep - ep * p["SL_Pct"] / 100 if p["SL_Pct"] > 0 else 0.0
            if p["SL_Max_Pts"] > 0:
                v.Exit_Price_Pct = max(v.Exit_Price_Pct, ep - p["SL_Max_Pts"])
            legs = max(v.Exit_Price_ATR, v.Exit_Price_Cap, v.Exit_Price_Pct)
            if v.v_IsReEntry and v.v_Frozen_SL_Orig > 0:
                v.v_Frozen_SL = max(v.v_Frozen_SL_Orig, legs)
            else:
                v.v_Frozen_SL = legs
                v.v_Frozen_SL_Orig = legs
                v.v_Frozen_Gap = ep - v.maBase
                v.v_Frozen_MABase = v.maBase
                v.v_Wk_Entry_Fast = wc > v.v_Weekly_MA_Fast
                v.v_Wk_Entry_Slow = wc > v.v_Weekly_MA_Slow
            v.v_SL_Locked = True
        sl = v.v_Frozen_SL
        if close - ep >= p["stopProfitPoints_Long"]:
            if close - ep > ibp.posbleProfit_Long:
                ibp.posbleProfit_Long = close - ep
            ibp.stopProfitPrice_L = ep + ibp.posbleProfit_Long * (1.0 - p["profitReturnPrcnt_Long"] / 100.0)
        ibp.v_Trail_High = max(ibp.v_Trail_High, v.maTrail - p["TrailOffset"])
        trail = ibp.v_Trail_High
        final = max(trail, sl, ibp.stopProfitPrice_L)
        if is_close and close < final:
            out.append(Order("TL_SP_Gap" if final >= ep else "TL_SL_Gap", "sell", "market"))
        elif abs(final - sl) < 0.001:
            out.append(Order("TL_SL", "sell", "stop", final))
        elif ibp.stopProfitPrice_L > 0 and abs(final - ibp.stopProfitPrice_L) < 0.001:
            out.append(Order("TL_SP", "sell", "stop", final))
        elif trail >= ep:
            out.append(Order("TL_TP", "sell", "stop", final))
        else:
            out.append(Order("TL_TSL", "sell", "stop", final))
        # 強制出場
        if v.v_Registry_Expired:
            out.append(Order("TL_RegistryEnd", "sell", "market"))
        elif v.v_Holiday_Block and mc_time >= p["Holiday_Flat_Time"]:
            out.append(Order("TL_Holiday", "sell", "market"))
        elif settlement and mc_time >= p["Settlement_Flat_Time"]:
            out.append(Order("TL_Settlement", "sell", "market"))
        if kill:
            out.append(Order("TL_Kill", "sell", "market"))
    else:
        v.v_SL_Locked = False
        v.v_Frozen_SL = 0.0
        ibp.restore((0.0, 0.0, 0.0))
    return out
