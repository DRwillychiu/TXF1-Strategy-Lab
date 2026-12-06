"""第 2 步：模型數值（只算制度門檻與模型推論，不看任何歷史報酬）。

A. 開盤代為沖銷模型
   帳戶「緩衝倍數」c ＝ 權益數 ÷ 原始保證金。
   代為沖銷：風險指標 < 25%（近似為 權益 < 0.25 × 原始保證金）。
   追繳：權益 < 維持保證金（＝原始的 488/636 ≈ 76.7%；金管會說法「一般是 75%」）。
   從上次結算起，指數要跌 D 才會觸發：
       D_liq(c)  = (c − 0.25) × 原始保證金 ÷ (乘數 × 指數)
       D_call(c) = (c − 維持/原始) × 原始保證金 ÷ (乘數 × 指數)
   保證金用期交所 2026-06-18 起的金額（之後是否再調整：待確認）。
   注意：保證金是期交所依指數水準定期調整的金額，歷年「保證金佔契約價值比例」不同（歷史表：待補），
   所以這裡只算 2026 年的門檻；回測前要用歷年保證金表重算。

B. 收盤再平衡模型
   再平衡曝險 ＝ AUM × L × (L − 1) × r；正 2 與反 1 的 L(L−1) 都是 2。
   列出不同 AUM 下，指數每跌 1% 要賣的大台口數，作為「劑量反應」設計的刻度。

C. 損益兩平
   回補比例 θ（回補掉開盤過度偏離的幾成）、來回成本 10 點 → 過度偏離至少要 10 ÷ θ 點。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/step2_model.py docs/research/rebound_20261127/step2_out
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# 期交所 2026-06-17 新聞稿（6/18 一般交易時段結束後實施）：原始／維持（元）
MARGIN = {
    "TX（大台）": {"mult": 200, "initial": 636_000, "maint": 488_000},
    "MTX（小台）": {"mult": 50, "initial": 159_000, "maint": 122_000},
    "TMF（微台）": {"mult": 10, "initial": 31_800, "maint": 24_400},
}
LIQ_RATIO = 0.25          # 風險指標 25% 代為沖銷
COST_ROUND_TRIP = 10.0    # 點，每邊 5 點


def model_a(index_level: float):
    out = []
    for name, m in MARGIN.items():
        im_ratio = m["initial"] / (m["mult"] * index_level)
        maint_ratio = m["maint"] / m["initial"]
        for c in (1.0, 1.25, 1.5, 2.0, 3.0):
            d_liq = (c - LIQ_RATIO) * im_ratio
            d_call = max(c - maint_ratio, 0.0) * im_ratio
            out.append({"contract": name, "index": index_level, "cushion_c": c,
                        "initial_margin_pct_of_value": round(im_ratio * 100, 2),
                        "drop_to_margin_call_pct": round(d_call * 100, 2),
                        "drop_to_margin_call_pts": round(d_call * index_level),
                        "drop_to_forced_liq_pct": round(d_liq * 100, 2),
                        "drop_to_forced_liq_pts": round(d_liq * index_level)})
    return out


def model_b(index_level: float):
    contract_value = index_level * 200
    out = []
    for aum_e8 in (50, 200, 500, 1000, 1730):  # 億元；1,730 ≈ 00631L 1,500 + 00632R 230.8（待確認）
        per_1pct = aum_e8 * 1e8 * 2 * 0.01
        out.append({"combined_aum_e8_ntd": aum_e8,
                    "sell_ntd_per_1pct_drop": round(per_1pct),
                    "txf_contracts_per_1pct_drop": round(per_1pct / contract_value)})
    return out


def breakeven():
    return [{"theta_recovery_share": t,
             "min_overshoot_pts_to_cover_10pt_cost": round(COST_ROUND_TRIP / t, 1)}
            for t in (0.25, 0.5, 0.75, 1.0)]


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    res = {"model_a_index_37854": model_a(37854.0),
           "model_b_index_37854": model_b(37854.0),
           "breakeven": breakeven()}
    (out / "step2_model.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    for k in ("model_a_index_37854", "model_b_index_37854", "breakeven"):
        print("==", k)
        for r in res[k]:
            print(r)


if __name__ == "__main__":
    main()
