"""委託名稱檢查（verify.bat 的一步）：資料夾模式要能抓到重複名稱。L5 v19.9 曾有重複名稱，MC 會停掉策略。"""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_order_names", Path(__file__).resolve().parent.parent / "tools" / "check_order_names.py")
con = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(con)


def test_folder_mode_finds_duplicate_names(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "ok.pla").write_text('Sell ("X1") next bar at market;\nSell ("X2") next bar at market;', encoding="ascii")
    assert con.main([str(tmp_path)]) == 0
    (tmp_path / "a" / "dup.pla").write_text('Sell ("Y") next bar at market;\nSell ("Y") next bar at 1 stop;', encoding="ascii")
    assert con.main([str(tmp_path)]) == 1


def test_empty_input_is_a_failure(tmp_path):
    assert con.main([str(tmp_path)]) == 1


def test_spaced_verbs_are_counted(tmp_path):
    """L6 writes `sell short (` and `buy to cover (`. Those are real orders."""
    f = tmp_path / "s.pla"
    f.write_text('sell short ( "SE" ) next bar at market;\n'
                 'buy to cover ( "SX" ) next bar at market;\n', encoding="ascii")
    assert set(con.scan(str(f))) == {"SE", "SX"}
    assert con.main([str(f)]) == 0


def test_zero_statements_is_a_parser_failure(tmp_path):
    f = tmp_path / "empty.pla"
    f.write_text("// no orders\n", encoding="ascii")
    assert con.main([str(f)]) == 1


def test_live_l6_orders_are_visible():
    pla = Path(__file__).resolve().parent.parent / "strategies/live/L6_MACrossShort/L6_MACrossShort.pla"
    uses = con.scan(str(pla))
    assert "SE_MA_DeathCross" in uses and "SX_MA_Settlement" in uses
    assert all(len(v) == 1 for v in uses.values())
