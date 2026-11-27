"""L4_ConsolidationShort V1.1.0（上架版，2026-11-19 起；＝ v14.10 ＋ 2027 假日表）—— 組裝檔。

組裝檔只做三件事：算行情狀態 → 問進場模組 → 問出場模組。自己不寫任何規則、不直接下單。

  行情狀態   60 分箱 `signals/core.CloseInvalidatedBox`、誘多區 `signals/core.TrapZone`、ATR
  能不能做   行事曆與停機 `gates/basic`、深夜封鎖、日線封鎖 `gates/trend_filter.DailyMaBlock`、
             60 分趨勢 `gates/trend_filter.below_ma`、冷卻 `gates/basic.Cooldown`、連虧跳過 `gates/loss_streak`
  進場模組   `entries/spring_short`       CS_Entry（市價放空）＋進場那根的引擎停損
  出場模組   `exits/box_chain_short`      強制出場四張、CS_BreakExit、CS_TimeExit、CS_TP1、CS_SP／CS_BE／CS_SL

下單表：ORDER_TABLE（＝ 兩個模組的 ORDERS），考題逐列對上架 .pla。
交易邏輯 ＝ v14.10（舊組裝檔 `l4_consolshort_v14_10.py` 保留給 T8 舊考題）。
參數：`config/strategies/L4_v1.1.0.toml`。考題：`tests/test_port_l4_v110.py`（MC 11/22 報表 156 列逐列相同）。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from txfcore.config.loader import load_strategy
from txfcore.indicators.core import avg_true_range
from txfcore.modules.entries import spring_short as entry
from txfcore.modules.exits import box_chain_short as exits
from txfcore.modules.gates.basic import Cooldown, calendar_flags, in_window, is_killed
from txfcore.modules.gates.loss_streak import StreakSkip
from txfcore.modules.gates.trend_filter import DailyMaBlock, below_ma
from txfcore.modules.orders import check_split, emit
from txfcore.modules.signals.core import CloseInvalidatedBox, TrapZone
from txfcore.strategies.base import PerSessionState, PerTradeState, Strategy, StrategyConfig, StrategyState
from txfcore.types.orders import Decision, MarketPosition, ProtectiveStop

STRATEGY_NAME = "L4_ConsolShort"
VERSION = "V1.1.0"
CONFIG = load_strategy("L4_v1.1.0")
DEFAULT_PARAMS: dict = CONFIG["params"]
MAX_BARS_BACK = 100      # 圖表設定：每個資料序列 ≥ 100 根才開始計算
ENTRY_ORDERS, EXIT_ORDERS = entry.ORDERS, exits.ORDERS
ORDER_TABLE = ENTRY_ORDERS + EXIT_ORDERS
check_split(ENTRY_ORDERS, EXIT_ORDERS)


@dataclass(slots=True)
class L4PerTrade(PerTradeState):
    def reset(self) -> None:
        pass


@dataclass(slots=True)
class L4PerSession(PerSessionState):
    daily: DailyMaBlock = field(default_factory=DailyMaBlock)
    box: CloseInvalidatedBox = field(default_factory=CloseInvalidatedBox)
    trap: TrapZone = field(default_factory=TrapZone)
    cooldown: Cooldown = field(default_factory=Cooldown)
    streak: StreakSkip = field(default_factory=StreakSkip)
    chain: exits.ShortChain = field(default_factory=exits.ShortChain)


class L4ConsolShortV110(Strategy[L4PerTrade, L4PerSession]):
    """15 分執行、60 分箱體、日線趨勢封鎖、純空、IOG 關、2 口。"""

    def __init__(self, config: StrategyConfig | None = None, static_settlement: bool = True) -> None:
        # True ＝ .pla 靜態結算日（對 MC）；實盤改 False，用資料推得的結算日（含遞延）
        self.static_settlement = static_settlement
        cfg = config or StrategyConfig(name=STRATEGY_NAME, instrument="TXF",
                                       holiday_flat_time=415, params=dict(DEFAULT_PARAMS))
        for k, v in DEFAULT_PARAMS.items():
            cfg.params.setdefault(k, v)
        super().__init__(cfg)

    def initial_state(self):
        return StrategyState(per_trade=L4PerTrade(), per_session=L4PerSession())

    def expected_trigger_range(self) -> tuple[int, int]:
        return (156, 156)

    def on_bar(self, view, state):
        p, ps = self.config.params, state.per_session
        d1, d2, d3, pos, d = view.data1, view.data2, view.data3, view.position, Decision()
        if d2 is None or d3 is None or len(d2) < MAX_BARS_BACK or len(d3) < MAX_BARS_BACK:
            state.prev_market_position = pos.market_position
            return state, d
        t, dte = view.mc_time, view.mc_date
        flat = pos.market_position is MarketPosition.FLAT
        short = pos.market_position is MarketPosition.SHORT
        close = d1.close[0]

        # 1. 能不能做（gates）與行情狀態
        holiday, registry_expired, settle = calendar_flags(dte, t, p["Registry_Valid_Until"], self.static_settlement)
        kill = is_killed(p["Manual_Kill_Switch"], self.config.mc_manual_kill_switch)
        night = bool(p["Night_Block_On"]) and in_window(t, 200, 500)
        macro_block = ps.daily.update(d3.close, p["Daily_FastMA_Len"], p["Daily_SlowMA_Len"], p["Macro_Mode"])
        trend_down = below_ma(d2.close, p["Weekly_MA_Len"])
        ps.box.update(d2, p["Lookback_Bars"], p["Range_Shrink_Rate"])
        atr = avg_true_range(d1, p["ATR_Length"])
        ps.streak.update(flat, pos.total_trades, pos.net_profit, dte, p["Streak_Skip_N"], p["State_Start_Date"])
        cool = ps.cooldown.update(flat, state.prev_market_position is MarketPosition.FLAT)

        # 2. 進場模組（箱體成立才會下單）
        if ps.box.valid:
            ps.trap.update(d1.high[0], ps.box.top, p["Time_Limit_Bars"])
            if not short:
                d.protective = ProtectiveStop(
                    strategy=STRATEGY_NAME, per_contract=True, signal_date=dte, signal_time=t,
                    distance=entry.guard_distance(ps.box.top, atr, p["ATR_Stop_Mult"], close,
                                                  p["SL_Pct"], p["SL_Max_Pts"]))
            allowed = (flat and cool >= p["Cooldown_Bars"] and trend_down and not macro_block
                       and not holiday and not night and not settle and not kill)
            if entry.wants_entry(allowed, ps.trap.active, close, ps.box.top, atr, p["i_Buffer_ATR_Mult"]):
                if not ps.streak.consume():
                    emit(d, [entry.entry_order()], STRATEGY_NAME, view, state)
                ps.trap.active = False

        # 3. 空手：鎖箱、重置出場狀態
        if flat:
            ps.chain.lock_box(ps.box.active, ps.box.top, ps.box.btm)
            ps.chain.reset()

        # 4. 出場模組
        if short:
            specs = ps.chain.exit_orders(p, pos.entry_price, d1.low[0], close, atr, ps.box.top, ps.box.active,
                                         d2.close[0], pos.bars_since_entry, pos.max_contracts,
                                         pos.current_contracts, kill, registry_expired, holiday, settle, t)
            emit(d, specs, STRATEGY_NAME, view, state)

        state.prev_market_position = pos.market_position
        return state, d
