"""三個商品（大台 TXF、小台 MXF、微台 TMF）每口來回成本，換算成指數點數。

成本＝手續費（Willy 11/27：大台 32、小台 15、微台 12 元／口／邊；和 txfcore/instruments/spec.py 相同）
     ＋期交稅（契約金額 × 十萬分之二，每邊；txfcore/costs/fees.py）
     ＋滑價（每邊 5 點，三商品相同；txfcore/costs/slippage.py 的設定值，非量測值）
只用專案既有的成本模組計算，不另寫一套。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/cost_table.py docs/research/rebound_20261127/step4_prep
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from txfcore.costs.fees import FUTURES_TAX_RATE, round_trip_cost, tax  # noqa: E402
from txfcore.costs.slippage import DEFAULT_TICKS  # noqa: E402
from txfcore.instruments.spec import MXF, TMF, TXF  # noqa: E402


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for level in (20000.0, 30000.0, 37854.0, 45000.0):
        for inst in (TXF, MXF, TMF):
            rt_money = round_trip_cost(inst, level, level, 1)        # 手續費＋稅，來回
            fee_tax_pts = rt_money / inst.big_point_value
            slip_pts = 2 * DEFAULT_TICKS
            rows.append({"index_level": level, "product": inst.name if hasattr(inst, "name") else str(inst),
                         "point_value_ntd": inst.big_point_value, "fee_per_side_ntd": inst.fee_per_side,
                         "tax_per_side_ntd": round(tax(inst, level), 2),
                         "fee_tax_round_trip_ntd": round(rt_money, 2),
                         "fee_tax_round_trip_pts": round(fee_tax_pts, 3),
                         "slippage_round_trip_pts": slip_pts,
                         "total_round_trip_pts": round(fee_tax_pts + slip_pts, 3)})
    res = {"tax_rate": FUTURES_TAX_RATE, "slippage_ticks_per_side": DEFAULT_TICKS, "table": rows}
    (out / "cost_table.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        if r["index_level"] == 37854.0:
            print(r)


if __name__ == "__main__":
    main()
