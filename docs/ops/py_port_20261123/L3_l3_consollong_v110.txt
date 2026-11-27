"""L3_ConsolidationLong V1.1.0（上架版，2026-11-19 起；＝ v18.4 ＋ 2027 假日表）—— 組裝檔。

組裝檔只做三件事：算行情狀態 → 問進場模組 → 問出場模組。自己不寫任何規則、不直接下單。

  行情狀態   60 分箱 `signals/core.CloseInvalidatedBox`、前日振幅 `stops/day_range`
  能不能做   行事曆 `gates/basic`、時段 `gates/session_windows`（60 分趨勢、日線濾網在本檔第 3 段）
  進場模組   `entries/box_bottom_long`     CL_Entry（買進停損）＋進場那根的引擎停損
  出場模組   `exits/box_bracket_long`      CL_TP、CL_SL、CL_BreakExit、四張強制出場

下單表：ORDER_TABLE（＝ 兩個模組的 ORDERS），考題逐列對上架 .pla。
參數：`config/strategies/L3_v1.1.0.toml`。考題：`tests/test_port_l3_v110.py`（MC 11/22 報表 524 筆逐筆相同）。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from txfcore.config.loader import load_strategy
from txfcore.indicators.core import average, avg_true_range
from txfcore.modules.entries import box_bottom_long as entry
from txfcore.modules.exits import box_bracket_long as exits
from txfcore.modules.exits.core import forced_exit
from txfcore.modules.gates.basic import calendar_flags, is_killed
from txfcore.modules.gates.session_windows import night_only_block, opening_block
from txfcore.modules.orders import check_split, emit
from txfcore.modules.signals.core import CloseInvalidatedBox
from txfcore.modules.stops.day_range import prev_day_range_pct
from txfcore.strategies.base import PerSessionState, PerTradeState, Strategy, StrategyConfig, StrategyState
from txfcore.types.orders import Decision, MarketPosition, ProtectiveStop

STRATEGY_NAME = "L3_ConsolLong"
VERSION = "V1.1.0"
CONFIG = load_strategy("L3_v1.1.0")
DEFAULT_PARAMS: dict = CONFIG["params"]
MAX_BARS_BACK = 100      # 圖表設定：每個資料序列 ≥ 100 根才開始計算

ENTRY_ORDERS, EXIT_ORDERS = entry.ORDERS, exits.ORDERS
check_split(ENTRY_ORDERS, EXIT_ORDERS)
ORDER_TABLE = ENTRY_ORDERS + EXIT_ORDERS


@dataclass(slots=True)
class L3PerTrade(PerTradeState):
    def reset(self) -> None:
        pass


@dataclass(slots=True)
class L3PerSession(PerSessionState):
    box: CloseInvalidatedBox = field(default_factory=CloseInvalidatedBox)
    bracket: exits.FrozenBracketLong = field(default_factory=exits.FrozenBracketLong)


class L3ConsolLongV110(Strategy[L3PerTrade, L3PerSession]):
    """15 分執行、60 分箱體、日線濾網、純多、IOG 關、2 口。"""

    def __init__(self, config: StrategyConfig | None = None, static_settlement: bool = True,
                 max_bars_back: int = MAX_BARS_BACK) -> None:
        self.static_settlement = static_settlement
        self.max_bars_back = max_bars_back
        cfg = config or StrategyConfig(name=STRATEGY_NAME, instrument="TXF",
                                       holiday_flat_time=415, params=dict(DEFAULT_PARAMS))
        for k, v in DEFAULT_PARAMS.items():
            cfg.params.setdefault(k, v)
        super().__init__(cfg)

    def initial_state(self):
        return StrategyState(per_trade=L3PerTrade(), per_session=L3PerSession())

    def expected_trigger_range(self) -> tuple[int, int]:
        return (524, 524)

    def on_bar(self, view, state):
        p, ps = self.config.params, state.per_session
        d1, d2, d3, pos, d = view.data1, view.data2, view.data3, view.position, Decision()
        mbb = self.max_bars_back
        if d2 is None or d3 is None or len(d1) < mbb or len(d2) < mbb or len(d3) < mbb:
            state.prev_market_position = pos.market_position
            return state, d
        t, dte = view.mc_time, view.mc_date
        long_ = pos.market_position is MarketPosition.LONG
        flat = pos.market_position is MarketPosition.FLAT
        close = d1.close[0]

        # 1. 行情狀態：60 分箱、箱體合格、前日振幅
        ps.box.update(d2, int(p["Lookback_Bars"]), p["Range_Shrink_Rate"])
        atr = avg_true_range(d1, int(p["ATR_Length"]))
        rng_pct = prev_day_range_pct(d3.high[1], d3.low[1], d3.close[1])
        box_active = ps.box.valid
        btm, top = ps.box.btm, ps.box.top
        qualified = box_active and atr > 0 and (top - btm) >= p["Qual_ATR_Mult"] * atr

        # 2. 行事曆與強制出場
        holiday, registry_expired, settle = calendar_flags(dte, t, p["Registry_Valid_Until"], self.static_settlement)
        kill = is_killed(p["Manual_Kill_Switch"], self.config.mc_manual_kill_switch)
        forced = forced_exit("CL", kill, registry_expired, holiday, settle, t,
                             p["Holiday_Flat_Time"], p["Settlement_Flat_Time"]) if long_ else None

        # 3. 能不能進場（gates）：60 分趨勢、日線濾網（OR）、行事曆、時段、停機
        trend_up = d2.close[0] > average(d2.close, int(p["MA_Len"]))
        daily_ok = (d3.close[0] > average(d3.close, int(p["Daily_MA_Fast"]))
                    or d3.close[0] > average(d3.close, int(p["Daily_MA_Slow"])))
        allowed = (trend_up and daily_ok and not holiday and not settle and not kill
                   and not opening_block(t, p["Open_Block_End"])
                   and not (bool(p["Night_Only"]) and night_only_block(t)))

        # 4. 進場模組（箱體還在才會下單）
        if box_active:
            if qualified and not long_:
                d.protective = ProtectiveStop(
                    strategy=STRATEGY_NAME, per_contract=True, signal_date=dte, signal_time=t,
                    distance=entry.engine_stop_distance(close, rng_pct, p["Stop_Day_Pct"], p["Stop_Min_Pts"],
                                                        p["SL_Pct"], p["SL_Max_Pts"]))
            if flat:
                o = entry.entry_order(allowed, qualified, close, btm, top, p["Entry_Zone_Pct"], rng_pct,
                                      p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["Target_Room_Pct"], p["Min_RR"])
                if o:
                    emit(d, [o], STRATEGY_NAME, view, state)

        # 5. 出場模組
        if long_:
            sl = tp = 0.0
            if box_active:
                sl, tp = ps.bracket.levels(bool(p["Freeze_SL_On"]), pos.entry_price, top, rng_pct,
                                           p["Stop_Day_Pct"], p["Stop_Min_Pts"], p["SL_Pct"], p["SL_Max_Pts"],
                                           p["Target_Room_Pct"])
            emit(d, exits.exit_orders(box_active, forced, sl, tp), STRATEGY_NAME, view, state)

        # 6. 空手重置
        if flat:
            ps.bracket.reset()
        state.prev_market_position = pos.market_position
        return state, d
