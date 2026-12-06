"""L6 停單線檢查（tools/l6_stopline_check.py）：歷史重播＋人工碰線情境。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import l6_stopline_check as sl  # noqa: E402

FX = ROOT / "tests/fixtures/mc_S16_v1.28.1_b2611191_to20261119_trades.csv"


def test_history_replay_2023_never_hits_18000():
    """MC 報表交易 2023 起重播：最大回落 16,727（＝研究數字），最長連虧 5，不碰 18,000 線。"""
    r = sl.check(sl.read(str(FX), "2023-01-01"), [])
    t16 = [x for x in sl.read(str(FX), "2023-01-01") if x[0] <= "2026-11-16 12:20"]
    r16 = sl.check(t16, [])
    assert round(-r16["l6_max_dd"]) == 16727 and r16["l6_max_streak"] == 5
    assert -r["l6_max_dd"] < 18000


def test_synthetic_breaches():
    ok = sl.check([("2026-11-23", 1000.0)], [])
    assert ok["level"] == 0
    dd = sl.check([("a", 20000.0), ("b", -18000.0)], [])
    assert dd["level"] == 2 and any("回落" in m for m in dd["msgs"])
    warn = sl.check([("a", 10000.0), ("b", -15000.0)], [])
    assert warn["level"] == 1
    streak = sl.check([(f"{i:02d}", -100.0) for i in range(10)], [])
    assert streak["level"] == 2 and any("連虧" in m for m in streak["msgs"])
    acct = sl.check([("a", -5000.0)], [[("a", -10000.0)], [("b", -7500.0)]])
    assert acct["level"] == 2 and acct["acct"] == -22500


def test_cli_exit_code(tmp_path):
    f = tmp_path / "l6.csv"
    f.write_text("exit_dt,net\n2026-11-24 10:00,-9000\n2026-11-25 10:00,-9000\n", encoding="utf-8")
    assert sl.main(["--start", "2026-11-23", "--l6", str(f)]) == 2


# ---- 多方帳戶（L1＋L3）比照空方 −22,500（Willy 12/4）----
FX_L1 = ROOT / "tests/fixtures/mc_L1_v110_20261122_trades.csv"
FX_L3 = ROOT / "tests/fixtures/mc_L3_v110_20261122_trades.csv"


def test_long_account_synthetic():
    """沒給多方帳戶就不檢查；80% 預警；−22,500 停 L1、L3，不動空方。"""
    off = sl.check([("a", 0.0)], [])
    assert off["long_acct"] is None and off["level"] == 0 and off["stop"] == []
    warn = sl.check([("a", 0.0)], [], [[("a", -10000.0)], [("b", -8000.0)]])
    assert warn["level"] == 1 and any("多方帳戶" in m and "80%" in m for m in warn["msgs"])
    hit = sl.check([("a", 0.0)], [], [[("a", -12000.0)], [("b", -10500.0)]])
    assert hit["level"] == 2 and hit["long_acct"] == -22500 and hit["stop"] == ["L1", "L3"]
    both = sl.check([("a", -22500.0)], [], [[("a", -22500.0)]])
    assert both["stop"] == ["L1", "L2", "L3", "L4", "L6"]


def test_long_account_history_replay():
    """MC 報表重播：多方帳戶歷史最差的一段（2026-08-20～10-01，−20,142）會先觸發 80% 預警，沒碰到停單線。"""
    cut = "2026-10-02"
    l1 = [x for x in sl.read(str(FX_L1), "2026-08-20") if x[0] < cut]
    l3 = [x for x in sl.read(str(FX_L3), "2026-08-20") if x[0] < cut]
    r = sl.check([], [], [l1, l3])
    assert round(-r["long_acct"]) == 20142 and r["level"] == 1


def test_read_mc_report_xls_equals_csv():
    """直接讀 MC 績效報告 .xls，和同一份報表轉出的 CSV 逐筆金額相同（L1、L3 11/22 報表）。"""
    import pytest
    for xls, csv_ in (("docs/ops/L1_mc_check_20261122/MC_L1_v1.1.0_report_20261122.xls", FX_L1),
                      ("docs/ops/L3_v110_check_20261122/MC_L3_v110_20261122.xls", FX_L3)):
        p = ROOT / xls
        if not p.exists():
            pytest.skip(f"缺 {xls}")
        a = sl.read(str(p), "2017-01-01")
        b = sl.read(str(csv_), "2017-01-01")
        assert [t[0] for t in a] == [t[0][:10] for t in b]
        assert [round(t[1], 4) for t in a] == [round(t[1], 4) for t in b]


def test_cli_long_account(tmp_path, capsys):
    l6 = tmp_path / "l6.csv"
    l6.write_text("exit_dt,net\n2026-11-24 10:00,100\n", encoding="utf-8")
    l1 = tmp_path / "l1.csv"
    l1.write_text("exit_dt,net\n2026-11-24 10:00,-12000\n", encoding="utf-8")
    l3 = tmp_path / "l3.csv"
    l3.write_text("exit_dt,net\n2026-11-25 10:00,-10500\n2026-11-20 10:00,-99999\n", encoding="utf-8")
    assert sl.main(["--start", "2026-11-23", "--l6", str(l6), "--long", str(l1), "--long", str(l3)]) == 2
    out = capsys.readouterr().out
    assert "多方帳戶累計 -22,500" in out and "先在券商平掉 L1、L3 的部位" in out
    assert sl.main(["--start", "2026-11-23", "--l6", str(l6)]) == 0
    assert "多方帳戶" not in capsys.readouterr().out
