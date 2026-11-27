"""出場模組：L5 雙腿多單的出場（L5 V1.1.0）。

這個模組只管「持倉時掛什麼出場單」與持倉中的停損、停利位置；進場一律在 `modules/entries/box_legs_long.py`。
每張出場單都發兩張，各用 from Entry 綁一條腿（標籤 ＝ stem＋_Bot／_Mid）。順序照 .pla：
  1. 箱體失效：BL_BreakExit（市價）
  2. 強制出場（Kill ＞ 登錄表到期 ＞ 休市前 ＞ 結算日，市價）；這一根不再發其他出場單
  3. 時間到改移動停利（開關，預設關）：BL_TTMkt（市價）或 BL_TTrail（停損單）
  4. 全倉時：BL_TP 停利限價（分批口數）＋ BL_SP1 或 BL_SL 停損 ＋ 時間出場 BL_TimeExit
  5. 分批後的跑單：BL_Trail／BL_SP2T／BL_BE2T（追蹤已啟動）或 BL_SP2／BL_BE2（未啟動）
"""
from __future__ import annotations

from dataclasses import dataclass, field

from txfcore.modules.entries.box_legs_long import BOT, MID
from txfcore.modules.exits.mfe_trail import ClosePeakStopProfit, mfe_trail_mult, runner_stop
from txfcore.modules.orders import OrderRow, OrderSpec
from txfcore.modules.signals.breakout_legs import frozen_tp
from txfcore.types.orders import OrderType, Side

_STEMS = (
    ("BL_BreakExit", "Market", "下一根開盤", "全部", "持倉、日線箱體失效"),
    ("BL_Kill", "Market", "下一根開盤", "全部", "持倉、手動停機"),
    ("BL_RegistryEnd", "Market", "下一根開盤", "全部", "持倉、假日登錄表到期"),
    ("BL_Holiday", "Market", "下一根開盤", "全部", "持倉、休市前 04:15 起"),
    ("BL_Settlement", "Market", "下一根開盤", "全部", "持倉、結算日 12:30 起"),
    ("BL_TTMkt", "Market", "下一根開盤", "目前口數", "時間到改移動停利（預設關）且收盤已跌破"),
    ("BL_TTrail", "Stop", "max(進場價, 最高價 − ATR × MFE 分級倍數)，不低於停利底", "目前口數", "時間到改移動停利（預設關）"),
    ("BL_TP", "Limit", "凍結停利價（TP_Mode 1：進場 ＋（中線或箱頂 − 進場）× 70%）", "分批口數（2 口時 1 口）", "全倉"),
    ("BL_SP1", "Stop", "收盤峰值停利價（進場 ＋ 峰值 × 10%）", "目前口數", "全倉、停利已啟動且高於停損"),
    ("BL_SL", "Stop", "箱底（或中線）− 凍結的 4.5 ATR；日振幅模式與 % 上限照 .pla", "目前口數", "全倉、停利沒啟動或低於停損"),
    ("BL_TimeExit", "Market", "下一根開盤", "全部", "全倉、持有滿 Time_Stop_Bars 根"),
    ("BL_Trail", "Stop", "最高價 − ATR × MFE 分級倍數", "目前口數", "分批後、追蹤已啟動且高於進場價與停利底"),
    ("BL_SP2T", "Stop", "收盤峰值停利價", "目前口數", "分批後、追蹤已啟動、停利價高於進場價"),
    ("BL_BE2T", "Stop", "進場價", "目前口數", "分批後、追蹤已啟動、其他都不成立"),
    ("BL_SP2", "Stop", "收盤峰值停利價", "目前口數", "分批後、追蹤未啟動、停利價高於進場價"),
    ("BL_BE2", "Stop", "進場價", "目前口數", "分批後、追蹤未啟動"),
)
ORDERS = tuple(OrderRow(f"{s}_{leg}", "Sell", k, px, q, f"{w}（綁{leg}腿）")
               for s, k, px, q, w in _STEMS for leg in ("Bot", "Mid"))


def _both(stem: str, ot: OrderType, price: float | None = None, qty: int | None = None) -> list[OrderSpec]:
    return [OrderSpec(stem + "_Bot", Side.SELL, ot, price, qty, BOT),
            OrderSpec(stem + "_Mid", Side.SELL, ot, price, qty, MID)]


def _one(label: str, ot: OrderType, price: float, qty: int | None, leg: str) -> OrderSpec:
    return OrderSpec(label, Side.SELL, ot, price, qty, leg)


def break_exit() -> list[OrderSpec]:
    """持倉中日線箱體失效：兩腿市價出場。"""
    return _both("BL_BreakExit", OrderType.MARKET)


@dataclass(slots=True)
class TwoLegExit:
    """持倉中的狀態；空手時 reset。"""
    sp: ClosePeakStopProfit = field(default_factory=ClosePeakStopProfit)
    hi_since: float = 0.0
    trail_active: bool = False
    sl_locked: bool = False
    frozen_buf: float = 0.0
    day_locked: bool = False
    day_stop_dist: float = 0.0
    tp_bot: float = 0.0
    tp_mid: float = 0.0
    time_trail: bool = False

    def reset(self) -> None:
        self.hi_since = self.frozen_buf = self.day_stop_dist = self.tp_bot = self.tp_mid = 0.0
        self.trail_active = self.sl_locked = self.day_locked = self.time_trail = False
        self.sp.reset()

    def exit_orders(self, p: dict, *, t: int, ep: float, close: float, high: float, atr: float, buf: float,
                    top: float, btm: float, mid: float, sig_rng_pct: float, max_contracts: int,
                    current_contracts: int, bars_since_entry: int, kill: bool, registry_expired: bool,
                    holiday: bool, settle: bool) -> list[OrderSpec]:
        """持倉、箱體還在時每根呼叫一次（順序 ＝ .pla）。"""
        if self.hi_since == 0:
            self.hi_since = ep
        self.hi_since = max(self.hi_since, high)
        mfe = self.hi_since - ep
        tiers = (atr * p["MFE_ATR_Tier_1"], atr * p["MFE_ATR_Tier_2"], atr * p["MFE_ATR_Tier_3"])
        if high > top + atr * p["Trail_Start_Mult"]:
            self.trail_active = True
        if p["Freeze_SL_On"] and not self.sl_locked:
            self.frozen_buf, self.sl_locked = atr * p["ATR_Stop_Mult"], True
        if not self.day_locked:
            self.day_stop_dist = max(ep * sig_rng_pct * p["Stop_Day_Pct"] / 10000, max(p["Stop_Min_Pts"], 1.0))
            self.tp_bot, self.tp_mid = frozen_tp(ep, top, btm, sig_rng_pct, p)
            self.day_locked = True
        self.sp.update(close, ep, p["SP_Trigger_Pts"], p["SP_Retain_Pct"])
        sp_armed, sp_floor = self.sp.armed, self.sp.floor
        scale = round(max_contracts * p["ScaleOut_Percent"])
        if max_contracts > 1 and scale == 0:
            scale = 1

        # 強制出場：Kill > 登錄表到期 > 假日 > 結算，兩腿都發；這一根不再發其他出場單
        hol = holiday and t >= p["Holiday_Flat_Time"]
        stl = settle and t >= p["Settlement_Flat_Time"]
        if kill or registry_expired or hol or stl:
            stem = ("BL_Kill" if kill else "BL_RegistryEnd" if registry_expired
                    else "BL_Holiday" if hol else "BL_Settlement")
            return _both(stem, OrderType.MARKET)

        out: list[OrderSpec] = []
        cur, mx = current_contracts, max_contracts
        if p["Time_To_Trail_On"] and cur == mx and bars_since_entry >= p["Time_Stop_Bars"] and close > ep:
            self.time_trail = True
        if self.time_trail:
            tt = max(ep, self.hi_since - atr * mfe_trail_mult(mfe, *tiers))
            if sp_armed and sp_floor > tt:
                tt = sp_floor
            out += _both("BL_TTMkt", OrderType.MARKET, qty=cur) if close <= tt else \
                _both("BL_TTrail", OrderType.STOP, tt, cur)

        if cur == mx:                                       # 第一段：全倉
            tpb, tpm = (self.tp_bot, self.tp_mid) if p["TP_Mode"] > 0 else \
                (mid - p["FrontRun_Ticks"], top - p["FrontRun_Ticks"])
            if scale > 0:
                out.append(_one("BL_TP_Bot", OrderType.LIMIT, tpb, scale, BOT))
                out.append(_one("BL_TP_Mid", OrderType.LIMIT, tpm, scale, MID))
            b = self.frozen_buf if (p["Freeze_SL_On"] and self.sl_locked) else buf
            bot_stop, mid_stop = btm - b, mid - b
            if p["Stop_Day_On"]:
                bot_stop = mid_stop = ep - self.day_stop_dist
            if p["SL_Pct"] > 0:
                f = ep * (1 - p["SL_Pct"] / 100)
                bot_stop, mid_stop = max(bot_stop, f), max(mid_stop, f)
            if not self.time_trail:
                out.append(_one("BL_SP1_Bot", OrderType.STOP, sp_floor, cur, BOT) if sp_armed and sp_floor > bot_stop
                           else _one("BL_SL_Bot", OrderType.STOP, bot_stop, cur, BOT))
                out.append(_one("BL_SP1_Mid", OrderType.STOP, sp_floor, cur, MID) if sp_armed and sp_floor > mid_stop
                           else _one("BL_SL_Mid", OrderType.STOP, mid_stop, cur, MID))
            if bars_since_entry >= p["Time_Stop_Bars"] and not self.time_trail:
                out += _both("BL_TimeExit", OrderType.MARKET)

        if cur < mx and not self.time_trail:                # 第二段：跑單
            dyn = self.hi_since - atr * mfe_trail_mult(mfe, *tiers)
            stem, px = runner_stop(self.trail_active, dyn, ep, sp_armed, sp_floor)
            out += _both(stem, OrderType.STOP, px, cur)
        return out
