"""L5_BreakoutLong V1.1.0（2026-11-26 起模擬；原上架版，＝ v19.20 ＋ 2027 假日表）—— 組裝檔。

組裝檔只做三件事：算行情狀態 → 問進場模組 → 問出場模組。自己不寫任何規則、不直接下單。

  行情狀態   Data1 15 分、Data2 日 K、Data3 週 K（`quotes/mc_htf`，戳記照 MC）；
             日線箱 `signals/daily_box`、雙腿計畫 `signals/breakout_legs`、ATR
  能不能做   行事曆 `gates/basic.calendar_flags`、停機、進場時段 `gates/session_windows`、
             日線趨勢與週線 AND（本檔第 1 段）、損失記憶 `gates/loss_memory`
  進場模組   `entries/box_legs_long`   BL_Entry_Bot、BL_Entry_Mid（買進停損）＋進場那根的引擎停損
  出場模組   `exits/two_leg_long`      每張出場單兩腿各一張，共 32 張（含強制出場、停利、停損、跑單）

下單表：ORDER_TABLE（＝ 兩個模組的 ORDERS），考題逐列對 .pla。預設關閉的分支照 .pla 寫進模組。
參數：`config/strategies/L5_v1.1.0.toml`（對模擬檔 .pla 自動比對）。考題：`tests/test_port_l5_v110.py`。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from txfcore.config.loader import load_strategy
from txfcore.indicators.core import average, avg_true_range
from txfcore.modules.entries import box_legs_long as entry
from txfcore.modules.exits import two_leg_long as exits
from txfcore.modules.gates.basic import calendar_flags, is_killed
from txfcore.modules.gates.loss_memory import LossMemory
from txfcore.modules.gates.session_windows import l5_entry_allowed
from txfcore.modules.orders import check_split, emit
from txfcore.modules.signals.breakout_legs import leg_plan
from txfcore.modules.signals.daily_box import HighLowInvalidatedBox
from txfcore.strategies.base import PerSessionState, PerTradeState, Strategy, StrategyConfig, StrategyState
from txfcore.types.orders import Decision, MarketPosition, ProtectiveStop

STRATEGY_NAME = "L5_BreakoutLong"
VERSION = "V1.1.0"
CONFIG = load_strategy("L5_v1.1.0")
DEFAULT_PARAMS: dict = CONFIG["params"]
BPV = 200.0          # MC 報表口徑：大台（損失記憶的點數換算）
ENTRY_ORDERS, EXIT_ORDERS = entry.ORDERS, exits.ORDERS
ORDER_TABLE = ENTRY_ORDERS + EXIT_ORDERS
check_split(ENTRY_ORDERS, EXIT_ORDERS)


@dataclass(slots=True)
class L5PerTrade(PerTradeState):
    def reset(self) -> None:
        pass


@dataclass(slots=True)
class L5PerSession(PerSessionState):
    box: HighLowInvalidatedBox = field(default_factory=HighLowInvalidatedBox)
    lm: LossMemory = field(default_factory=LossMemory)
    xit: exits.TwoLegExit = field(default_factory=exits.TwoLegExit)
    sig_rng_pct: float = 0.0


class L5BreakoutLongV110(Strategy[L5PerTrade, L5PerSession]):
    """15 分執行、日線箱體、週線 AND 濾網、純多、單腿 2 口、分批。"""

    def __init__(self, config: StrategyConfig | None = None, static_settlement: bool = True) -> None:
        self.static_settlement = static_settlement
        cfg = config or StrategyConfig(name=STRATEGY_NAME, instrument="TXF",
                                       holiday_flat_time=415, params=dict(DEFAULT_PARAMS))
        for k, v in DEFAULT_PARAMS.items():
            cfg.params.setdefault(k, v)
        super().__init__(cfg)

    def initial_state(self):
        return StrategyState(per_trade=L5PerTrade(), per_session=L5PerSession())

    def expected_trigger_range(self) -> tuple[int, int]:
        return (94, 94)

    def on_bar(self, view, state):
        p, ps = self.config.params, state.per_session
        d1, d2, d3, pos, d = view.data1, view.data2, view.data3, view.position, Decision()
        need2 = max(int(p["Daily_MA_Len"]), int(p["Lookback_Bars"]) + 1, 2)
        need3 = max(int(p["Weekly_MA_Fast"]), int(p["Weekly_MA_Slow"]), 2)
        if (d2 is None or d3 is None or len(d2) < need2 or len(d3) < need3
                or len(d1) < int(p["ATR_Length"]) + 1):
            state.prev_market_position = pos.market_position
            return state, d
        t, dte = view.mc_time, view.mc_date
        mp = pos.market_position
        close = d1.close[0]

        # 1. 能不能做與行情狀態
        holiday, registry_expired, settle = calendar_flags(dte, t, p["Registry_Valid_Until"], self.static_settlement)
        kill = is_killed(p["Manual_Kill_Switch"], self.config.mc_manual_kill_switch)
        session_ok = (l5_entry_allowed(dte, t, bool(p["Night_Only"]), bool(p["No_Fri_Night_Entry"]))
                      and not (holiday or settle or kill))
        ps.box.update(d2, int(p["Lookback_Bars"]), p["Range_Shrink_Rate"])
        trend_up = d2.close[0] > average(d2.close, int(p["Daily_MA_Len"]))
        atr = avg_true_range(d1, int(p["ATR_Length"]))
        buf = atr * p["ATR_Stop_Mult"]
        prev_rng_pct = (d2.high[1] - d2.low[1]) / d2.close[1] * 100 if d2.close[1] > 0 else 0.0
        if mp is not MarketPosition.LONG:
            ps.sig_rng_pct = prev_rng_pct
        weekly_ok = (d3.close[0] > average(d3.close, int(p["Weekly_MA_Fast"]))
                     and d3.close[0] > average(d3.close, int(p["Weekly_MA_Slow"])))
        ps.lm.update(mp is MarketPosition.FLAT, pos.total_trades, pos.net_profit / BPV / max(p["Lots_Ref"], 1),
                     dte, p["LM_Mode"], p["LM_Trig_Pts"], p["Def_DD_Pts"], bool(p["Def_Manual_Reset"]),
                     p["State_Start_Date"])

        if ps.box.valid:
            top, btm = ps.box.top, ps.box.btm
            mid = (top + btm) / 2
            lp = leg_plan(top, btm, buf, ps.sig_rng_pct, p, d2.high[1] - d2.low[1], d3.high[1] - d3.low[1])
            # 2. 進場模組
            if mp is not MarketPosition.LONG:
                d.protective = ProtectiveStop(strategy=STRATEGY_NAME, per_contract=True, signal_date=dte,
                                              signal_time=t,
                                              distance=entry.guard_distance(close, top, btm, buf, ps.sig_rng_pct, p))
            if mp is MarketPosition.FLAT:
                ok_bot, ok_mid = ps.lm.legs_ok(p["LM_Mode"], p["LM_Alpha"], lp.plan_bot, lp.plan_mid)
                emit(d, entry.entry_orders(session_ok and trend_up and weekly_ok, ok_bot, ok_mid, lp.rr_bot,
                                           lp.rr_mid, p, close, btm, mid, buf), STRATEGY_NAME, view, state)
            # 3. 出場模組
            if mp is MarketPosition.LONG:
                emit(d, ps.xit.exit_orders(
                    p, t=t, ep=pos.entry_price, close=close, high=d1.high[0], atr=atr, buf=buf, top=top, btm=btm,
                    mid=mid, sig_rng_pct=ps.sig_rng_pct, max_contracts=pos.max_contracts,
                    current_contracts=pos.current_contracts, bars_since_entry=pos.bars_since_entry, kill=kill,
                    registry_expired=registry_expired, holiday=holiday, settle=settle), STRATEGY_NAME, view, state)
        elif mp is MarketPosition.LONG:
            emit(d, exits.break_exit(), STRATEGY_NAME, view, state)

        if mp is MarketPosition.FLAT:
            ps.xit.reset()
            ps.sig_rng_pct = prev_rng_pct
        state.prev_market_position = pos.market_position
        return state, d
