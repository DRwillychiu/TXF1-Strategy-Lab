"""L1 V1.1.0 移植考題（2026-11-23，完成定義：docs/ops/py_port_20261123/PY_PORT_criteria_20261123.md）。

答案卷：tests/fixtures/mc_L1_v110_20261122_trades.csv（由 MC 11/22 報表轉出，120 筆）。
快測：32 個 input ＝ .pla 預設值 ＝ MC 設定頁「策略參數」；假日表 74 筆。
慢測：設 TXF1_MIN_DATA（MC 匯出 1 分 K，迄 2026-11-21 05:00）才跑。
      逐筆相同：筆數、進出場時間、訊號、價格、口數、每筆淨利；總淨利 3,983,200。
"""
import datetime as dt
import os

import pytest

from mc_fixture import diff_rows, mc_param_vector, mc_trades

NAME = "L1_v110"
LOAD_FROM = 1220101          # 1 分 K 從 2022-01-01 起讀（指標暖機用）
PY_BEFORE_MC = 166           # MC 圖表起算前 Python 多出的筆數；寫死，變動即紅燈


def test_inputs_match_pla_and_mc():
    from txfcore.config.loader import check_against_pla, load_strategy, pla_inputs
    from txfcore.strategies.l1_trendlong_v110 import CFG_KEY, holiday_tails
    cfg = load_strategy(CFG_KEY, check=False)
    pla = pla_inputs(cfg["pla"])
    assert len(pla) == 32 == len(cfg["params"])
    assert check_against_pla(cfg) == []
    assert mc_param_vector(NAME) == [float(v) for v in pla.values()]
    tails = holiday_tails(cfg["pla"])
    assert len(tails) == 74 and max(tails) == 1271231



def test_order_table_equals_pla_and_entry_exit_are_split():
    """下單表（進場模組＋出場模組）逐列 ＝ 上架 .pla 的每一句下單；進場單只在進場模組、出場單只在出場模組。"""
    from txfcore.config.loader import pla_orders
    from txfcore.modules.orders import ENTRY_ACTIONS, EXIT_ACTIONS
    from txfcore.strategies import l1_trendlong_v110 as m
    assert {(r.label, r.action, r.kind) for r in m.ORDER_TABLE} == pla_orders(m.CONFIG["pla"])
    assert all(r.action in ENTRY_ACTIONS for r in m.ENTRY_ORDERS) and len(m.ENTRY_ORDERS) == 3
    assert all(r.action in EXIT_ACTIONS for r in m.EXIT_ORDERS) and len(m.EXIT_ORDERS) == 10
    labels = {r.label for r in m.ORDER_TABLE}
    mc = mc_trades("L1_v110")
    assert {t["entry_label"] for t in mc} | {t["exit_label"].replace("ENGINE_STOP", "Stop Loss") for t in mc} <= labels


def test_assembly_file_places_no_order_itself():
    """組裝檔不直接下單：檔裡不出現 OrderIntent、任何訊號名稱字串，只透過進出場模組。"""
    from pathlib import Path
    from txfcore.strategies import l1_trendlong_v110 as m
    src = Path(m.__file__).read_text(encoding="utf-8").split('"""', 2)[2]
    assert "OrderIntent" not in src
    for r in m.ORDER_TABLE:
        assert f'"{r.label}"' not in src, r.label

@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_matches_mc_v110_trade_by_trade():
    from txfcore.quotes.bars import aggregate_bars
    from txfcore.quotes.history import MC12MinuteSource
    from txfcore.strategies import l1_trendlong_v110 as L1
    from txfcore.types.mctime import mc_date_to_date

    mins = [m for m in MC12MinuteSource(os.environ["TXF1_MIN_DATA"]).stream()
            if LOAD_FROM <= m.mc_date <= 1261121]
    acct = L1.run(list(aggregate_bars(mins, 45)), mins)
    ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")
    mc = mc_trades(NAME)
    py = [(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price,
           ts(t.exit_date, t.exit_time), t.exit_label, t.exit_price, t.qty, t.net_ntd)
          for t in acct.trades]
    head = [p for p in py if p[0] < mc[0]["entry_dt"]]
    py = py[len(head):]
    assert len(head) == PY_BEFORE_MC
    assert len(py) == len(mc) == 120
    assert diff_rows(py, mc) == []
    assert sum(p[7] for p in py) == sum(float(m["net_ntd"]) for m in mc) == 3983200
