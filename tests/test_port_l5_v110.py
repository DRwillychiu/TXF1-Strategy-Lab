"""L5_BreakoutLong V1.1.0（上架版）Python 對 MC 11/22 報表逐列相同（本週承諾）。

答案卷：tests/fixtures/mc_L5_v110_20261122_trades.csv（MC 報表 docs/ops/L5_v110_mc_20261122/，
2024-12-16 至 2026-11-21 05:00，94 列（分批出場各一列）、1,315,800）。
對上需要的兩項 MC 行為（11/23 實證）：
  1. 日 K 戳記一律 13:45（週五夜盤那根日期＝週六、也是 13:45）→ `txfcore/quotes/mc_htf.py`
  2. 進場那根的引擎停損照 MC 盤中路徑判斷 → `FillPolicy.same_bar_stop_path`（mc_compat 已開）
慢測：設 TXF1_MIN_DATA。
"""
import datetime as dt
import os

import pytest

from mc_fixture import mc_param_vector, mc_trades
from txfcore.strategies.l5_breakoutlong_v110 import CONFIG, DEFAULT_PARAMS, L5BreakoutLongV110


def test_config_equals_live_pla_and_mc_settings():
    from txfcore.config.loader import check_against_pla, pla_inputs
    assert CONFIG["pla"] == "strategies/live_simulation/L5_BreakoutLong/L5_BreakoutLong.pla"
    assert check_against_pla(CONFIG) == [] and len(DEFAULT_PARAMS) == 41
    assert mc_param_vector("L5_v110") == [float(v) for v in pla_inputs(CONFIG["pla"]).values()]


def test_all_pla_exit_labels_are_emitted_literally():
    """.pla 的每個 Sell 標籤都在出場模組裡（exits/two_leg_long 或 exits/mfe_trail；字面值或 stem＋_Bot／_Mid）。"""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    pla = re.sub(r"\{[^}]*\}", "", (root / CONFIG["pla"]).read_text(encoding="ascii"))
    py = "".join((root / f).read_text(encoding="utf-8") for f in
                 ("txfcore/modules/exits/two_leg_long.py", "txfcore/modules/exits/mfe_trail.py"))
    for lbl in sorted(set(re.findall(r'Sell \("(BL_\w+)"\)', pla))):
        stem = lbl.rsplit("_", 1)[0]
        assert f'"{lbl}"' in py or f'"{stem}"' in py, lbl



def test_order_table_equals_pla_and_entry_exit_are_split():
    """下單表（進場模組＋出場模組）逐列 ＝ 上架 .pla 的每一句下單；進場單只在進場模組、出場單只在出場模組。"""
    from txfcore.config.loader import pla_orders
    from txfcore.modules.orders import ENTRY_ACTIONS, EXIT_ACTIONS
    from txfcore.strategies import l5_breakoutlong_v110 as m
    assert {(r.label, r.action, r.kind) for r in m.ORDER_TABLE} == pla_orders(m.CONFIG["pla"])
    assert all(r.action in ENTRY_ACTIONS for r in m.ENTRY_ORDERS) and len(m.ENTRY_ORDERS) == 3
    assert all(r.action in EXIT_ACTIONS for r in m.EXIT_ORDERS) and len(m.EXIT_ORDERS) == 32
    labels = {r.label for r in m.ORDER_TABLE}
    mc = mc_trades("L5_v110")
    assert {t["entry_label"] for t in mc} | {t["exit_label"].replace("ENGINE_STOP", "Stop Loss") for t in mc} <= labels


def test_assembly_file_places_no_order_itself():
    """組裝檔不直接下單：檔裡不出現 OrderIntent、任何訊號名稱字串，只透過進出場模組。"""
    from pathlib import Path
    from txfcore.strategies import l5_breakoutlong_v110 as m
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

    mins = fast.load_minutes(os.environ["TXF1_MIN_DATA"]).between(1170103, (1261121, 500))
    res = mc_compat.multi_runner(L5BreakoutLongV110()).run(
        mins.bars(15).to_list(), mins.daily().to_list(), mins.weekly().to_list())
    ts = lambda d, t: dt.datetime.combine(mc_date_to_date(d), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")
    mc = mc_trades("L5_v110")
    py = [t for t in res.trades if ts(t.entry_date, t.entry_time) >= mc[0]["entry_dt"]]
    row = lambda e, el, ep, x, xl, xp, q, n: (e, el, round(float(ep)), x, "Stop Loss" if xl == "ENGINE_STOP" else xl,
                                             round(float(xp)), int(float(q)), round(float(n)))
    got = sorted(row(ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, ts(t.exit_date, t.exit_time),
                     t.exit_label, t.exit_price, t.quantity, t.net_ntd(TXF)) for t in py)
    exp = sorted(row(m["entry_dt"], m["entry_label"], m["entry_px"], m["exit_dt"], m["exit_label"], m["exit_px"],
                     m["qty"], m["net_ntd"]) for m in mc)
    assert len(exp) == 94
    assert got == exp
    assert sum(r[7] for r in got) == 1_315_800
