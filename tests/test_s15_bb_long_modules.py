"""S15 多方研究模組考題：進場 bb_oversold_long、出場 bb_revert_long（2026-11-23）。"""
import sys
from pathlib import Path

import numpy as np
import pytest

from txfcore.modules.entries import bb_oversold_long as ent
from txfcore.modules.exits import bb_revert_long as ex
from txfcore.modules.orders import check_split
from txfcore.types.orders import OrderType, Side

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/research/s15_bb_long_20261123"))


def test_orders_split():
    check_split(ent.ORDERS, ex.ORDERS)
    assert [r.label for r in ent.ORDERS] == ["BB_LE"]
    assert {r.label for r in ex.ORDERS} == {"BB_TP", "BB_SL", "BB_Time", "BB_EOD"}


def test_indicators_match_definitions():
    rng = np.random.default_rng(1)
    c = 10000 + np.cumsum(rng.normal(0, 20, 300))
    h, l = c + 5, c - 5
    I = ent.indicators(h, l, c)
    i = 150
    w = c[i - 19:i + 1]
    assert I["mid"][i] == pytest.approx(w.mean())
    assert I["lower"][i] == pytest.approx(w.mean() - 2 * w.std())          # 母體標準差
    pc = c[i - 14:i]
    tr = np.maximum(h[i - 13:i + 1], pc) - np.minimum(l[i - 13:i + 1], pc)
    assert I["atr"][i] == pytest.approx(tr.mean())
    assert np.isnan(I["trend"][58]) and not np.isnan(I["trend"][59])
    assert ((I["rsi"][14:] >= 0) & (I["rsi"][14:] <= 100)).all()


def test_rsi_extremes():
    assert ent.rsi_mc(np.arange(30.0), 14)[-1] == 100.0
    assert ent.rsi_mc(np.arange(30.0)[::-1], 14)[-1] == pytest.approx(0.0)


def test_setup_rules():
    base = dict(prev_close=100, prev_lower=110, prev_rsi=25, prev_atr=20, trend_now=101, trend_ago=100,
                rsi_os=30, dev_atr=0)
    assert ent.setup(**base)
    assert not ent.setup(**{**base, "prev_close": 111})       # 沒跌破下軌
    assert not ent.setup(**{**base, "prev_rsi": 31})          # 沒超賣
    assert not ent.setup(**{**base, "trend_now": 99})         # 均線沒上升
    assert not ent.setup(**{**base, "prev_lower": float("nan")})
    assert ent.setup(**{**base, "dev_atr": 0.5})              # 偏離 10 ≥ 0.5×20
    assert not ent.setup(**{**base, "dev_atr": 0.6})          # 偏離 10 < 12


def test_entry_order():
    o = ent.entry_order(True, True, True)
    assert o.label == "BB_LE" and o.side == Side.BUY and o.order_type == OrderType.MARKET
    assert ent.entry_order(True, False, True) is None
    assert ent.entry_order(False, True, True) is None


def test_stop_freeze_and_recalc():
    st = ex.BBRevertLong()
    assert st.on_bar(10000, 40, 1.5, freeze=True) == 9940
    assert st.on_bar(10000, 80, 1.5, freeze=True) == 9940            # 鎖住
    st.reset()
    st.on_bar(10000, 40, 1.5, freeze=False)
    assert st.on_bar(10000, 80, 1.5, freeze=False) == 9880           # 原稿：每根重算
    assert st.bars_held == 2


def test_forced_and_exit_orders():
    assert ex.forced_label(5, 5, 1000, "off") == "BB_Time"
    assert ex.forced_label(1, 5, 1345, "day") == "BB_EOD"
    assert ex.forced_label(1, 5, 2200, "day") is None
    assert ex.forced_label(1, 5, 2200, "orig") == "BB_EOD"           # 原稿字面 Time>=1340 的夜盤副作用
    assert ex.forced_label(1, 5, 300, "orig") is None
    outs = ex.exit_orders(None, 9900, 10100)
    assert [(o.label, o.order_type, o.price) for o in outs] == [("BB_TP", OrderType.LIMIT, 10100),
                                                                 ("BB_SL", OrderType.STOP, 9900)]
    assert ex.exit_orders("BB_EOD", 0, 0)[0].order_type == OrderType.MARKET


def test_vector_signal_equals_scalar_setup():
    """研究腳本的向量訊號 ＝ 模組 setup 逐根判斷（沒有用到 bar i 之後的資料）。"""
    bt = pytest.importorskip("bt")
    rng = np.random.default_rng(7)
    c = 15000 + np.cumsum(rng.normal(0, 40, 2000))
    h, l = c + rng.uniform(0, 30, 2000), c - rng.uniform(0, 30, 2000)
    I = ent.indicators(h, l, c)
    z = np.zeros(2000)
    d = bt.Data(z, c, h, l, c, z, z, z, z, z, I)
    for dev in (0.0, 0.3):
        v = bt.signals(d, 30, dev, "up")
        s = np.array([i >= 65 and ent.setup(c[i - 1], I["lower"][i - 1], I["rsi"][i - 1], I["atr"][i - 1],
                                             I["trend"][i], I["trend"][i - 5], 30, dev) for i in range(2000)])
        assert v.sum() > 0 and (v == s).all()
    # 改掉 bar i 之後的資料，bar i 的訊號不變
    v0 = bt.signals(d, 30, 0.0, "up")
    k = int(np.flatnonzero(v0)[0])
    c2 = c.copy(); c2[k + 1:] += 500
    I2 = ent.indicators(h, l, c2)
    d2 = bt.Data(z, c2, h, l, c2, z, z, z, z, z, I2)
    assert (bt.signals(d2, 30, 0.0, "up")[:k + 1] == v0[:k + 1]).all()
