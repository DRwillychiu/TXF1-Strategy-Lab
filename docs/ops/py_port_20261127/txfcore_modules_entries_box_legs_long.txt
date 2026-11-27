"""進場模組：日線箱體的雙腿買進停損（L5 V1.1.0）——箱底腿 Bot、中線腿 Mid，可各自成交。

這個模組只管「要不要進場、掛什麼單」。能不能做（行事曆、時段、停機、日線趨勢、週線 AND、損失記憶）
由組裝檔算好傳進來；出場一律在 `modules/exits/two_leg_long.py`。
"""
from __future__ import annotations

from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.signals.breakout_legs import entry_guard_distance
from txfcore.types.orders import OrderType, Side

BOT, MID = "BL_Entry_Bot", "BL_Entry_Mid"      # 出場單用 from Entry 綁這兩條腿

ORDERS = (
    OrderRow(BOT, "Buy", "Stop", "箱底", "全部（2 口）",
             "空手、箱體成立、日線收盤 > MA、週線收盤 > MA20 且 > MA60、損失記憶放行、"
             "箱底腿報酬風險比 ≥ Min_RR_Bull、收盤在（箱底 − 4.5 ATR, 箱底）之間、非休市前／結算日／停機"),
    OrderRow(MID, "Buy", "Stop", "箱子中線", "全部（2 口）",
             "同上，但用中線腿的報酬風險比（Min_RR_Mid，0 ＝ 同 Min_RR_Bull），收盤在（中線 − 4.5 ATR, 中線）之間"),
    OrderRow("Stop Loss", "SetStopLoss", "EngineStop",
             "|收盤 −（箱底 − 4.5 ATR）|；日振幅模式與 % 上限照 .pla", "全部（每口計）", "箱體成立且不是多單時每根都帶"),
)


def guard_distance(close: float, top: float, btm: float, buf: float, sig_rng_pct: float, p: dict) -> float:
    """跟著進場單的引擎停損距離（每口點數）。"""
    return entry_guard_distance(close, top, btm, buf, sig_rng_pct, p)


def entry_orders(allowed: bool, ok_bot: bool, ok_mid: bool, rr_bot: float, rr_mid: float, p: dict,
                 close: float, btm: float, mid: float, buf: float) -> list[OrderSpec]:
    """空手時呼叫。兩條腿各自判斷，各掛一張買進停損。"""
    if not allowed:
        return []
    min_rr_mid = p["Min_RR_Mid"] if p["Min_RR_Mid"] > 0 else p["Min_RR_Bull"]
    out: list[OrderSpec] = []
    if ok_bot and rr_bot >= p["Min_RR_Bull"] and btm - buf < close < btm:
        out.append(OrderSpec(BOT, Side.BUY, OrderType.STOP, btm))
    if ok_mid and rr_mid >= min_rr_mid and mid - buf < close < mid:
        out.append(OrderSpec(MID, Side.BUY, OrderType.STOP, mid))
    return out
