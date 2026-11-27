"""S7 研究模組考題：進場條件、ATR 停損停利、1 分 K 出場順序、ORDERS 進出分離。"""
import numpy as np
import pytest

from txfcore.modules.entries import pullback_rebound_long as EN
from txfcore.modules.exits import atr_bracket_long as EX
from txfcore.modules.orders import check_split
from txfcore.types.orders import OrderType

P = {"rsi_max": 15, "min_down": 3, "dev_atr": 2.5, "stop_atr": 2.0, "tgt_atr": 3.0}


def test_orders_split():
    check_split(EN.ORDERS, EX.ORDERS)
    assert [r.label for r in EN.ORDERS] == ["LE_BP_Long"]
    assert {r.label for r in EX.ORDERS} == {"LX_BP_TP", "LX_BP_SL", "LX_BP_EOD"}


def test_entry_all_conditions():
    assert EN.entry_order(True, 10, 3, 2.5, True, True, P).order_type == OrderType.MARKET
    assert EN.entry_order(False, 10, 3, 2.5, True, True, P) is None      # 有部位
    assert EN.entry_order(True, 15, 3, 2.5, True, True, P) is None       # RSI 不是 < 15
    assert EN.entry_order(True, 10, 2, 2.5, True, True, P) is None
    assert EN.entry_order(True, 10, 3, 2.49, True, True, P) is None
    assert EN.entry_order(True, 10, 3, 2.5, False, True, P) is None
    assert EN.entry_order(True, 10, 3, 2.5, True, False, P) is None


def test_signal_vectorized():
    s = EN.signal(np.array([10, 10, 20]), np.array([3, 3, 3]), np.array([3, 1, 3]),
                  np.array([True, True, True]), np.array([True, True, True]), P)
    assert s.tolist() == [True, False, False]


def test_levels():
    assert EX.levels(20000, 50, P) == (19900, 20150)
    with pytest.raises(ValueError):
        EX.levels(20000, 0, P)


def test_walk_exit():
    o, h, l, c = (np.array(x, float) for x in ([100, 101, 102], [101, 103, 106], [99, 100, 101], [101, 102, 105]))
    assert EX.walk_exit(o, h, l, c, 90, 105) == (2, 105, "LX_BP_TP")
    assert EX.walk_exit(o, h, l, c, 99, 200) == (0, 99, "LX_BP_SL")
    assert EX.walk_exit(o, h, l, c, 95, 200) == (2, 105, "LX_BP_EOD")
    # 同一分鐘兩邊都碰 → 停損；跳空越過 → 開盤價
    assert EX.walk_exit(np.array([100.]), np.array([110.]), np.array([90.]), np.array([100.]), 95, 105)[2] == "LX_BP_SL"
    assert EX.walk_exit(np.array([100., 80.]), np.array([101., 82.]), np.array([99., 79.]), np.array([100., 81.]), 95, 105) == (1, 80, "LX_BP_SL")
    assert [s.label for s in EX.exit_orders(False, 1, 2)] == ["LX_BP_TP", "LX_BP_SL"]
    assert [s.label for s in EX.exit_orders(True, 1, 2)] == ["LX_BP_EOD"]
