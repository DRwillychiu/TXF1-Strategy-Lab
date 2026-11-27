"""L6_MACrossShort v1.0.0（上架版）Python 對 MC 11/22 報表逐筆相同（本週承諾，標準：docs/ops/py_port_20261123/PY_PORT_criteria_20261123.md）。

答案卷：tests/fixtures/mc_L6_v100_20261122_trades.csv（由 docs/ops/account_dd_20261122/MC_L6_v1.0.0_20261122.xls 轉出，
資料 2020-02-26 至 2026-11-21 05:00，145 筆）。
慢測：設 TXF1_MIN_DATA（1 分 K，需涵蓋 2019-01-01～2026-11-21 05:00）。
"""
import csv
import os
import re
from datetime import datetime
from pathlib import Path

import pytest

from txfcore.strategies import s16_s_v1_26 as s16

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "strategies/live/L6_MACrossShort/L6_MACrossShort.pla"
FIX = ROOT / "tests/fixtures/mc_L6_v100_20261122_trades.csv"
SET = ROOT / "tests/fixtures/mc_L6_v100_20261122_settings.txt"
# v1.0.0 刪掉的 input（全部是關閉值），引擎仍需要；同 tests/test_l6_v020_clean.py
from test_l6_v020_clean import REMOVED  # noqa: E402


def _params():
    return {**{k: float(v) for k, v in REMOVED.items()}, **s16.pla_params(LIVE)}


def test_live_file_is_research_v100():
    assert LIVE.read_bytes() == s16.PLA_L6_LIVE.read_bytes()
    assert s16.pla_params(LIVE)["Build_ID"] == 2611202


def test_mc_settings_equal_pla_defaults():
    """MC 報表設定頁的參數向量（依 input 順序）＝ 上架 .pla 預設值（MC 跑的就是檔案預設）。"""
    line = next(l for l in SET.read_text(encoding="utf-8").splitlines() if l.startswith("策略參數\t"))
    vals = [v.strip() for v in line.split("\t", 1)[1].strip("()").split(",")]
    conv = lambda s: float(s.lower() == "true") if s.lower() in ("true", "false") else float(s)
    pla = list(s16.pla_params(LIVE).values())
    assert len(vals) == len(pla) == 59
    assert [conv(v) for v in vals] == [float(v) for v in pla]


@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_matches_mc_20261122_trade_by_trade():
    from txfcore.quotes.history import MC12MinuteSource
    bars = s16.aggregate_5m(MC12MinuteSource(os.environ["TXF1_MIN_DATA"], validate=False).stream(),
                            datetime(2019, 1, 1), datetime(2026, 11, 21, 5, 0))
    py = s16.run(bars, _params(), s16.holiday_tail(LIVE), settle_shift=s16.settle_shift(LIVE)).trades
    mc = list(csv.DictReader(FIX.open(encoding="utf-8")))
    got = [t for t in py if t.entry_dt.strftime("%Y-%m-%d %H:%M") >= mc[0]["entry_dt"]]
    assert len(mc) == 145
    assert len(got) == len(mc)
    for t, m in zip(got, mc):
        assert (t.entry_dt.strftime("%Y-%m-%d %H:%M"), t.entry_label, t.exit_dt.strftime("%Y-%m-%d %H:%M"),
                t.exit_label[:19]) == (m["entry_dt"], m["entry_label"], m["exit_dt"], m["exit_label"][:19]), m["no"]
        assert abs(t.entry_px - float(m["entry_px"])) < 0.5 and abs(t.exit_px - float(m["exit_px"])) < 0.5, m["no"]
        assert abs(t.net_ntd - float(m["net_ntd"])) < 1, m["no"]
    assert abs(sum(t.net_ntd for t in got) - 4_081_200) < 1


# ---- 2026-11-27 模組化組裝檔（l6_macrossshort_v100）：進出場模組分開、下單表對 .pla、逐筆對 MC ----
def test_modular_order_table_equals_pla_and_entry_exit_are_split():
    from txfcore.config.loader import pla_orders
    from txfcore.modules.orders import ENTRY_ACTIONS, EXIT_ACTIONS
    from txfcore.strategies import l6_macrossshort_v100 as m
    assert {(r.label, r.action, r.kind) for r in m.ORDER_TABLE} == pla_orders(str(LIVE.relative_to(ROOT)).replace("\\", "/"))
    assert all(r.action in ENTRY_ACTIONS for r in m.ENTRY_ORDERS) and len(m.ENTRY_ORDERS) == 3
    assert all(r.action in EXIT_ACTIONS for r in m.EXIT_ORDERS) and len(m.EXIT_ORDERS) == 13
    labels = {r.label for r in m.ORDER_TABLE}
    mc = list(csv.DictReader(FIX.open(encoding="utf-8")))
    for x in {t["entry_label"] for t in mc} | {t["exit_label"] for t in mc}:      # MC 報表訊號名稱最多 19 字
        assert any(l[:19] == x[:19] for l in labels), x


def test_modular_assembly_places_no_order_itself():
    from txfcore.strategies import l6_macrossshort_v100 as m
    src = Path(m.__file__).read_text(encoding="utf-8").split('"""', 2)[2]
    assert "OrderIntent" not in src and "OrderSpec" not in src
    for r in m.ORDER_TABLE:
        assert f'"{r.label}"' not in src, r.label


def test_modular_params_equal_live_pla():
    from txfcore.strategies import l6_macrossshort_v100 as m
    assert [float(v) for v in m.load_params().values()] == [float(v) for v in s16.pla_params(LIVE).values()]
    assert m.calendar_tables(m.CONFIG["pla"]) == (s16.holiday_tail(LIVE), s16.settle_shift(LIVE))


@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_modular_matches_mc_20261122_trade_by_trade():
    from txfcore.quotes.bars5 import aggregate_5m
    from txfcore.quotes.history import MC12MinuteSource
    from txfcore.strategies import l6_macrossshort_v100 as m
    bars = aggregate_5m(MC12MinuteSource(os.environ["TXF1_MIN_DATA"], validate=False).stream(),
                        datetime(2019, 1, 1), datetime(2026, 11, 21, 5, 0))
    py = m.run(bars).trades
    mc = list(csv.DictReader(FIX.open(encoding="utf-8")))
    got = [t for t in py if t.entry_dt.strftime("%Y-%m-%d %H:%M") >= mc[0]["entry_dt"]]
    assert len(got) == len(mc) == 145
    for t, x in zip(got, mc):
        assert (t.entry_dt.strftime("%Y-%m-%d %H:%M"), t.entry_label, t.exit_dt.strftime("%Y-%m-%d %H:%M"),
                t.exit_label[:19]) == (x["entry_dt"], x["entry_label"], x["exit_dt"], x["exit_label"][:19]), x["no"]
        assert abs(t.entry_px - float(x["entry_px"])) < 0.5 and abs(t.exit_px - float(x["exit_px"])) < 0.5, x["no"]
        assert abs(t.net_ntd - float(x["net_ntd"])) < 1, x["no"]
    assert abs(sum(t.net_ntd for t in got) - 4_081_200) < 1


@pytest.mark.skipif(not os.environ.get("TXF1_MIN_DATA"), reason="需要 1 分 K（TXF1_MIN_DATA）")
def test_bars5_copy_equals_s16_aggregate():
    """quotes/bars5.aggregate_5m（L6 組裝檔用）和 S16 研究單檔的 aggregate_5m 逐根相同（兩份防漂移）。"""
    from txfcore.quotes.bars5 import aggregate_5m
    from txfcore.quotes.history import MC12MinuteSource
    a, b = datetime(2026, 9, 1), datetime(2026, 11, 21, 5, 0)
    x = aggregate_5m(MC12MinuteSource(os.environ["TXF1_MIN_DATA"], validate=False).stream(), a, b)
    y = s16.aggregate_5m(MC12MinuteSource(os.environ["TXF1_MIN_DATA"], validate=False).stream(), a, b)
    assert len(x) == len(y) > 1000
    assert all((p.dt, p.o, p.h, p.l, p.c, p.v) == (q.dt, q.o, q.h, q.l, q.c, q.v) for p, q in zip(x, y))
