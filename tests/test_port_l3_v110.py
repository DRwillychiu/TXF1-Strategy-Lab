"""L3_ConsolidationLong V1.1.0（上架版）Python 對 MC 11/22 報表逐筆相同（本週承諾）。

答案卷：tests/fixtures/mc_L3_v110_20261122_trades.csv（MC 報表 docs/ops/L3_v110_check_20261122/，
2017-06-07 至 2026-11-21 05:00，524 筆、3,200,800）。
這也是多單方向的第一份逐筆實證：賣出停損往下進位、賣出限價往上進位、買進停損（開盤跳過就用開盤價）都和 MC 相同。
慢測：設 TXF1_MIN_DATA。
"""
import datetime as dt
import os

import pytest

from mc_fixture import diff_rows, mc_param_vector, mc_trades
from txfcore.strategies.l3_consollong_v110 import CONFIG, DEFAULT_PARAMS, L3ConsolLongV110


def test_config_equals_live_pla_and_mc_settings():
    from txfcore.config.loader import check_against_pla, pla_inputs
    # 2026-12-03 起上架是 V1.2.0（＋CL_ArmRev）；Python 移植仍是 V1.1.0，參數檔改指研究版原檔
    assert CONFIG["pla"] == "strategies/research/L3_ConsolidationLong/L3_v1.1.0/L3_ConsolidationLong_v1.1.0.pla"
    assert check_against_pla(CONFIG) == [] and len(DEFAULT_PARAMS) == 23
    assert mc_param_vector("L3_v110") == [float(v) for v in pla_inputs(CONFIG["pla"]).values()]


def test_order_table_equals_pla_and_entry_exit_are_split():
    """下單表（進場模組＋出場模組）逐列 ＝ 上架 .pla 的每一句下單；進場單只在進場模組、出場單只在出場模組。"""
    from txfcore.config.loader import pla_orders
    from txfcore.modules.orders import ENTRY_ACTIONS, EXIT_ACTIONS
    from txfcore.strategies import l3_consollong_v110 as m
    assert {(r.label, r.action, r.kind) for r in m.ORDER_TABLE} == pla_orders(CONFIG["pla"])
    assert all(r.action in ENTRY_ACTIONS for r in m.ENTRY_ORDERS) and len(m.ENTRY_ORDERS) == 2
    assert all(r.action in EXIT_ACTIONS for r in m.EXIT_ORDERS) and len(m.EXIT_ORDERS) == 7
    labels = {r.label for r in m.ORDER_TABLE}
    assert {t["entry_label"] for t in mc_trades("L3_v110")} | {t["exit_label"] for t in mc_trades("L3_v110")} <= labels


def test_assembly_file_places_no_order_itself():
    """組裝檔不直接下單：檔裡不出現 OrderIntent、任何訊號名稱字串，只透過進出場模組。"""
    from pathlib import Path
    from txfcore.strategies import l3_consollong_v110 as m
    src = Path(m.__file__).read_text(encoding="utf-8").split('"""', 2)[2]      # 去掉檔頭說明
    assert "OrderIntent" not in src
    for r in m.ORDER_TABLE:
        assert f'"{r.label}"' not in src, r.label


@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_matches_mc_20261122_trade_by_trade():
    from txfcore.instruments.spec import TXF
    from txfcore.profiles import mc_compat
    from txfcore.quotes import fast
    from txfcore.types.mctime import mc_date_to_date

    mins = fast.load_minutes(os.environ["TXF1_MIN_DATA"]).between(1170103, (1261121, 500))
    res = mc_compat.multi_runner(L3ConsolLongV110()).run(
        mins.bars(15).to_list(), mins.bars(60).to_list(), mins.daily("last").to_list())
    ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")
    py = [(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts(t.exit_date, t.exit_time),
           t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades]
    mc = mc_trades("L3_v110")
    assert len(mc) == 524
    assert diff_rows(py, mc, {"ENGINE_STOP": "Stop Loss"}) == []
    assert round(sum(r[7] for r in py)) == 3_200_800
