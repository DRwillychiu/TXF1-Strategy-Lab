"""L2_TrendShort V1.1.0（上架版）Python 對 MC 11/22 報表逐筆相同（本週承諾）。

答案卷：tests/fixtures/mc_L2_v110_20261122_trades.csv（MC 報表 docs/ops/L2_v512_mccheck_20261122/，
2018-10-11 至 2026-11-21 05:00，120 筆、5,022,000）。
資料起點：MC 圖的資料從 2018-09-10 附近開始（推論：Python 從 2018-09-10～09-12 起算都 120／120 相同，
09-07 起或 09-13 起就不同——週線 SMA 暖機與連虧狀態跟著資料起點走）。
慢測：設 TXF1_MIN_DATA。
"""
import datetime as dt
import os

import pytest

from mc_fixture import diff_rows, mc_param_vector, mc_trades
from txfcore.strategies.l2_trendshort_v110 import CONFIG, DEFAULT_PARAMS, L2TrendShortV110

DATA_START = 1180910   # MC 圖資料起點（推論，見上）


def test_config_equals_live_pla_and_mc_settings():
    from txfcore.config.loader import check_against_pla, pla_inputs
    assert CONFIG["pla"] == "strategies/live/L2_TrendShort/L2_TrendShort.pla"
    assert check_against_pla(CONFIG) == [] and len(DEFAULT_PARAMS) == 47
    pla = pla_inputs(CONFIG["pla"])
    assert mc_param_vector("L2_v110") == [float(v) for v in pla.values()]



def test_order_table_equals_pla_and_entry_exit_are_split():
    """下單表（進場模組＋出場模組）逐列 ＝ 上架 .pla 的每一句下單；進場單只在進場模組、出場單只在出場模組。"""
    from txfcore.config.loader import pla_orders
    from txfcore.modules.orders import ENTRY_ACTIONS, EXIT_ACTIONS
    from txfcore.strategies import l2_trendshort_v110 as m
    assert {(r.label, r.action, r.kind) for r in m.ORDER_TABLE} == pla_orders(m.CONFIG["pla"])
    assert all(r.action in ENTRY_ACTIONS for r in m.ENTRY_ORDERS) and len(m.ENTRY_ORDERS) == 3
    assert all(r.action in EXIT_ACTIONS for r in m.EXIT_ORDERS) and len(m.EXIT_ORDERS) == 18
    labels = {r.label for r in m.ORDER_TABLE}
    mc = mc_trades("L2_v110")
    assert {t["entry_label"] for t in mc} | {t["exit_label"].replace("ENGINE_STOP", "Stop Loss") for t in mc} <= labels


def test_assembly_file_places_no_order_itself():
    """組裝檔不直接下單：檔裡不出現 OrderIntent、任何訊號名稱字串，只透過進出場模組。"""
    from pathlib import Path
    from txfcore.strategies import l2_trendshort_v110 as m
    src = Path(m.__file__).read_text(encoding="utf-8").split('"""', 2)[2]
    assert "OrderIntent" not in src
    for r in m.ORDER_TABLE:
        assert f'"{r.label}"' not in src, r.label

@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_matches_mc_20261122_trade_by_trade():
    from txfcore.instruments.spec import TXF
    from txfcore.profiles import mc_compat
    from txfcore.quotes import fast
    from txfcore.types.mctime import mc_date_to_date

    mins = fast.load_minutes(os.environ["TXF1_MIN_DATA"]).between(DATA_START, (1261121, 500))
    res = mc_compat.single_runner(L2TrendShortV110()).run(mins.bars(60).to_list())
    ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")
    py = [(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts(t.exit_date, t.exit_time),
           t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades]
    mc = mc_trades("L2_v110")
    assert len(mc) == 120
    assert diff_rows(py, mc, {"ENGINE_STOP": "Stop Loss"}) == []
    assert round(sum(r[7] for r in py)) == 5_022_000
