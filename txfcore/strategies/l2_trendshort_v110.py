"""L2_TrendShort V1.1.0（上架版，2026-11-19 起；＝ v5.12 ＋ 2027 假日表）—— 組裝檔。

組裝檔只做三件事：算行情狀態 → 問進場模組 → 問出場模組。自己不寫任何規則、不直接下單。

  行情狀態   週線 SMA `gates/trend_filter.WeeklySmaFilter`、ZLEMA 與暴跌腿 `signals/core`、
             初始／追蹤停損與峰值回吐 `stops/core`、`exits/core.PeakGivebackShort`、極端日參考價 `exits/extreme_day`
  能不能做   行事曆與停機 `gates/basic`、連虧跳過 `gates/loss_streak.SkipNextRun`
  進場模組   `entries/channel_crash_short`   TS_Entry、CR_Entry（市價放空）＋進場那根的引擎停損
  出場模組   `exits/trend_chain_short`       強制出場四張、暴跌單兩張、空頭單鏈八張、極端日三張、TS_HardSL

下單表：ORDER_TABLE（＝ 兩個模組的 ORDERS），考題逐列對上架 .pla。
交易邏輯 ＝ v5.12（舊組裝檔 `l2_trendshort_v5_11.py` 保留給 v5.11 舊考題）。
參數：`config/strategies/L2_v1.1.0.toml`。考題：`tests/test_port_l2_v110.py`（MC 11/22 報表 120 筆逐筆相同）。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from txfcore.config.loader import load_strategy
from txfcore.indicators.core import avg_true_range, lowest
from txfcore.modules.entries import channel_crash_short as entry
from txfcore.modules.exits import trend_chain_short as exits
from txfcore.modules.exits.core import PeakGivebackShort, retrace_tp_short
from txfcore.modules.exits.extreme_day import ExtremeDayRef, peak_profit_short, sp_tier_short
from txfcore.modules.gates.basic import calendar_flags, in_closed_window, is_killed
from txfcore.modules.gates.loss_streak import SkipNextRun
from txfcore.modules.gates.trend_filter import WeeklySmaFilter
from txfcore.modules.orders import check_split, emit
from txfcore.modules.signals.core import CrashLeg, Zlema, channel_breakdown
from txfcore.modules.stops.core import (
    LowestCloseTrail, TwoBarArm, accel_newlow_bar, cap_short, initial_stop_short, ratchet_lowest_low_short,
)
from txfcore.strategies.base import PerSessionState, PerTradeState, Strategy, StrategyConfig, StrategyState
from txfcore.types.orders import Decision, MarketPosition, ProtectiveStop

STRATEGY_NAME = "L2_TrendShort"
VERSION = "V1.1.0"
CONFIG = load_strategy("L2_v1.1.0")
DEFAULT_PARAMS: dict = CONFIG["params"]
POS_CRASH, POS_BEAR = 1, 2
ENTRY_ORDERS, EXIT_ORDERS = entry.ORDERS, exits.ORDERS
ORDER_TABLE = ENTRY_ORDERS + EXIT_ORDERS
check_split(ENTRY_ORDERS, EXIT_ORDERS)


@dataclass(slots=True)
class L2PerTrade(PerTradeState):
    def reset(self) -> None:        # 狀態在 session，空手時依 .pla 重置
        pass


@dataclass(slots=True)
class L2PerSession(PerSessionState):
    bar_no: int = 0
    wk: WeeklySmaFilter = field(default_factory=lambda: WeeklySmaFilter(13))
    zl: Zlema = field(default_factory=Zlema)
    skip: SkipNextRun = field(default_factory=SkipNextRun)
    crash: CrashLeg = field(default_factory=CrashLeg)
    arm: TwoBarArm = field(default_factory=TwoBarArm)
    trail: LowestCloseTrail = field(default_factory=LowestCloseTrail)
    pg: PeakGivebackShort = field(default_factory=PeakGivebackShort)
    xd: ExtremeDayRef = field(default_factory=ExtremeDayRef)
    sl_trig: float = 0.0
    sl_locked: bool = False
    active_sl: float = 0.0
    sl_src: int = 0
    lowest_close: float = 0.0
    ttp_fire: bool = False
    crash_ll: float = 0.0
    crash_stop: float = 0.0
    pend_type: int = 0
    pend_bar: int = 0
    pos_type: int = 0
    peak: float = 0.0
    tier: float = 0.0


class L2TrendShortV110(Strategy[L2PerTrade, L2PerSession]):
    """60 分單一資料流、純空、IOG 關。"""

    def __init__(self, config: StrategyConfig | None = None, static_settlement: bool = True) -> None:
        # True ＝ .pla 靜態結算日（對 MC）；實盤改 False，用資料推得的結算日（含遞延）
        self.static_settlement = static_settlement
        cfg = config or StrategyConfig(name=STRATEGY_NAME, instrument="TXF",
                                       holiday_flat_time=300, params=dict(DEFAULT_PARAMS))
        for k, v in DEFAULT_PARAMS.items():
            cfg.params.setdefault(k, v)
        super().__init__(cfg)

    def initial_state(self):
        s = StrategyState(per_trade=L2PerTrade(), per_session=L2PerSession())
        s.per_session.wk = WeeklySmaFilter(int(self.config.params["WkSMA_Len"]))
        return s

    def expected_trigger_range(self) -> tuple[int, int]:
        return (120, 120)

    def on_bar(self, view, state):
        p, ps = self.config.params, state.per_session
        bars, pos, d = view.data1, view.position, Decision()
        ps.bar_no += 1
        t, dte = view.mc_time, view.mc_date
        close, open_, high, low = bars.close[0], bars.open[0], bars.high[0], bars.low[0]
        short = pos.market_position is MarketPosition.SHORT
        flat = pos.market_position is MarketPosition.FLAT
        ep, bse = pos.entry_price, pos.bars_since_entry
        ps.xd.update(t, low, close, p["LimitDn_Pct"], bool(p["Reb_On"]), p["Reb_Pct"])

        # 1. 能不能做：時段、行事曆、停機（.pla 197–312）
        is_day = in_closed_window(t, 845, 1245)
        holiday, registry_expired, settle = calendar_flags(dte, t, p["Registry_Valid_Until"], self.static_settlement)
        kill = is_killed(p["Manual_Kill_Switch"], self.config.mc_manual_kill_switch)
        gates_ok = not holiday and not settle and not kill

        # 2. 行情狀態：週線、ATR、通道、ZLEMA（329–372）；部位類型、連虧（376–406）
        ps.wk.update(bars)
        atr = avg_true_range(bars, p["ATR_Len"])
        dc_lower = lowest(bars.low, p["DC_Len"], offset=1)
        ps.zl.update(bars.close, p["ZLEMA_Len"], p["ZLEMA_Lag"])
        if ps.pend_bar > 0 and ps.pend_bar == ps.bar_no - 1:
            ps.pos_type = ps.pend_type
        ps.skip.count(pos.total_trades, pos.net_profit, ps.pos_type != POS_CRASH,
                      p["Bear_Pause_N"], p["Pause_Mode"], p["Skip_K"], ps.bar_no)
        ps.skip.release_pause(ps.wk.ok, p["Bear_Pause_Bars"], ps.bar_no)

        # 3. 訊號（409–487）
        bear_sig = ((ps.wk.ok or p["Wk_Entry_Filter"] == 0)
                    and channel_breakdown(close, dc_lower, atr, p["C0_ATR_Filter"])
                    and ps.zl.falling and ps.zl.below_ema)
        allowed = ps.skip.allow(bear_sig, gates_ok, flat)   # 每根都要呼叫（無訊號時重置跳過段）
        bear_entry = bear_sig and gates_ok and flat and allowed
        ps.crash.update_leg(high, ps.bar_no, p["Crash_Leg_Reset_Bars"])
        crash_fire = ps.crash.check(
            p["Crash_On"] != 0 and flat and not ps.wk.ok and not bear_sig and gates_ok,
            close, open_, atr, bars.high, p["Crash_Lookback"], p["Crash_Drop_Pct"],
            p["Crash_Body_ATR"], p["Crash_ATRPct_Min"], p["Crash_SL_Pct"],
            p["SL_Max_Pts"], p["Crash_Leg_Max"], ps.bar_no)

        # 4. 進場模組（491–513）
        if not short:
            d.protective = ProtectiveStop(
                strategy=STRATEGY_NAME, per_contract=True, signal_date=dte, signal_time=t,
                distance=entry.guard_distance(dc_lower, atr, p["SL_ATR_Ratio"], close, p["SL_Pct"],
                                              p["SL_Max_Pts"], crash_fire, ps.crash.dist))
        emit(d, entry.entry_orders(bear_entry, crash_fire), STRATEGY_NAME, view, state)
        kind = entry.entry_kind(bear_entry, crash_fire)
        if kind:
            ps.pend_type, ps.pend_bar = (POS_BEAR if kind == "bear" else POS_CRASH), ps.bar_no

        # 5. 持倉中的停損位置（517–674）
        if short:
            if bse == 0 and not ps.sl_locked:
                ps.sl_trig = initial_stop_short(dc_lower, atr, p["SL_ATR_Ratio"], ep, p["SL_Pct"], p["SL_Max_Pts"])
                ps.sl_locked = True
            ps.arm.update(accel_newlow_bar(open_, close, atr, p["Accel_M"], bars.close, p["NLow_N"]),
                          bse, p["MinBars"])
            ps.active_sl, ps.sl_src = ps.trail.active_stop(
                ps.arm.armed, bars.close, p["TSL_K"], p["TSL_M"], atr, p["SL_ATR_Ratio"], ps.sl_trig)
            if ps.active_sl > 0:
                ps.active_sl = cap_short(ps.active_sl, ep, 0, p["SL_Max_Pts"])
            ps.lowest_close = close if bse == 0 else min(ps.lowest_close, close)
            ps.ttp_fire = retrace_tp_short(ep, ps.lowest_close, close, atr, p["TTP_MinAtr"], p["TTP_RebPct"])
        else:
            ps.sl_trig, ps.sl_locked = 0.0, False
            ps.arm.reset()
            ps.trail.reset()
            ps.active_sl, ps.sl_src = 0.0, 0
            ps.lowest_close, ps.ttp_fire = 0.0, False
        if flat:
            ps.pg.reset()
        if short:
            thr = ep * p["SP_Pct"] / 100 if p["SP_Pct"] > 0 else p["stopProfitPoints_Shrt"]
            ps.pg.update(ep, close, thr, p["profitReturnPrcnt_Shrt"])
            if ps.pos_type == POS_CRASH:
                if bse == 0:
                    ps.crash_ll, ps.crash_stop = low, ep + ps.crash.dist
                else:
                    ps.crash_ll = min(ps.crash_ll, low)
                ps.crash_stop = ratchet_lowest_low_short(ps.crash_stop, ps.crash_ll, atr, p["Crash_Trail_ATR"])
            ps.peak = peak_profit_short(ps.peak, ep, low, bse == 0)
            ps.tier = sp_tier_short(ep, ps.peak, p["SP_Tier_Pts"], p["SP_Tier_Keep"])

            # 6. 出場模組（679–777 ＋ v5.12 極端日）
            emit(d, exits.exit_orders(
                p, is_crash=ps.pos_type == POS_CRASH, kill=kill, registry_expired=registry_expired,
                holiday=holiday, settle=settle, mc_date=dte, t=t, close=close, closes=bars.close, entry=ep,
                bse=bse, is_day=is_day, wk_ready=ps.wk.ready, wk_sma=ps.wk.sma if ps.wk.ready else 0.0,
                ttp_fire=ps.ttp_fire, pg_price=ps.pg.price, active_sl=ps.active_sl, sl_src=ps.sl_src,
                crash_stop=ps.crash_stop, tier=ps.tier, xd_ready=ps.xd.ready, limdn=ps.xd.limdn,
                xd_armed=ps.xd.armed, reb_line=ps.xd.reb_line), STRATEGY_NAME, view, state)
        else:
            ps.peak = ps.tier = 0.0

        state.prev_market_position = pos.market_position
        return state, d
