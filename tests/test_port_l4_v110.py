"""L4_ConsolidationShort V1.1.0（上架版）Python 對 MC 11/22 報表逐列相同（本週承諾）。

答案卷：tests/fixtures/mc_L4_v110_20261122_trades.csv（MC 報表 docs/ops/L4_v110_mc_check_20261122/，
2019-05-24 至 2026-11-21 05:00，156 列（分批出場各一列）、597,800）。
資料起點 2017-01-03 或 2019-01-02 結果相同。慢測：設 TXF1_MIN_DATA。
"""
import datetime as dt
import os

import pytest

from mc_fixture import mc_param_vector, mc_trades
from txfcore.strategies.l4_consolshort_v110 import CONFIG, DEFAULT_PARAMS, L4ConsolShortV110


def test_config_equals_live_pla_and_mc_settings():
    from txfcore.config.loader import check_against_pla, pla_inputs
    assert CONFIG["pla"] == "strategies/live/L4_ConsolidationShort/L4_ConsolidationShort.pla"
    assert check_against_pla(CONFIG) == [] and len(DEFAULT_PARAMS) == 29
    assert mc_param_vector("L4_v110") == [float(v) for v in pla_inputs(CONFIG["pla"]).values()]



def test_order_table_equals_pla_and_entry_exit_are_split():
    """下單表（進場模組＋出場模組）逐列 ＝ 上架 .pla 的每一句下單；進場單只在進場模組、出場單只在出場模組。"""
    from txfcore.config.loader import pla_orders
    from txfcore.modules.orders import ENTRY_ACTIONS, EXIT_ACTIONS
    from txfcore.strategies import l4_consolshort_v110 as m
    assert {(r.label, r.action, r.kind) for r in m.ORDER_TABLE} == pla_orders(CONFIG["pla"])
    assert all(r.action in ENTRY_ACTIONS for r in m.ENTRY_ORDERS) and len(m.ENTRY_ORDERS) == 2
    assert all(r.action in EXIT_ACTIONS for r in m.EXIT_ORDERS) and len(m.EXIT_ORDERS) == 10
    labels = {r.label for r in m.ORDER_TABLE}
    mc = mc_trades("L4_v110")
    assert {t["entry_label"] for t in mc} | {t["exit_label"].replace("ENGINE_STOP", "Stop Loss") for t in mc} <= labels


def test_assembly_file_places_no_order_itself():
    """組裝檔不直接下單：檔裡不出現 OrderIntent、任何訊號名稱字串，只透過進出場模組。"""
    from pathlib import Path
    from txfcore.strategies import l4_consolshort_v110 as m
    src = Path(m.__file__).read_text(encoding="utf-8").split('"""', 2)[2]
    assert "OrderIntent" not in src
    for r in m.ORDER_TABLE:
        assert f'"{r.label}"' not in src, r.label

@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_matches_mc_20261122_row_by_row():
    from txfcore.instruments.spec import TXF
    from txfcore.profiles import mc_compat
    from txfcore.quotes import fast
    from txfcore.types.mctime import mc_date_to_date

    mins = fast.load_minutes(os.environ["TXF1_MIN_DATA"]).between(1190102, (1261121, 500))
    res = mc_compat.multi_runner(L4ConsolShortV110()).run(
        mins.bars(15).to_list(), mins.bars(60).to_list(), mins.daily("last").to_list())
    ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")
    mc = mc_trades("L4_v110")
    py = [t for t in res.trades if ts(t.entry_date, t.entry_time) >= mc[0]["entry_dt"]]
    row = lambda e, el, ep, x, xl, xp, q, n: (e, el, round(float(ep)), x, "Stop Loss" if xl == "ENGINE_STOP" else xl,
                                             round(float(xp)), int(float(q)), round(float(n)))
    got = sorted(row(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts(t.exit_date, t.exit_time),
                     t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in py)
    exp = sorted(row(m["entry_dt"], m["entry_label"], m["entry_px"], m["exit_dt"], m["exit_label"], m["exit_px"],
                     m["qty"], m["net_ntd"]) for m in mc)
    assert len(exp) == 156
    assert got == exp
    assert sum(r[7] for r in got) == 597_800
