"""機制 B 的第一環：ETF 每天實際增減的大台口數，符不符合再平衡公式？（2025-11～2026-11 逐日清單）

公式（L＝槓桿倍數：00631L＝2、00632R＝−1）：
  當天要增減的曝險（元）＝ (L² − L) × 前一日規模 × 指數報酬 ＋ L × 申購買回淨額
  指數報酬 ≈ 基金淨值報酬 ÷ L；申購買回淨額 ＝（今日單位數 − 昨日單位數）× 今日淨值
實際：台指期口數變化 × 期貨價格 × 200（清單是當日收盤後的持倉，所以變化＝當天的交易）
期貨價格用 00632R 的期貨曝險 ÷ 口數 ÷ 200（00632R 全部是台指期）。
00631L 在 2026-03-25 分割（單位數暴增、淨值等比下降），那天排除。
00631L 另有台積電現貨（約三到四成曝險），所以台指期只承擔部分再平衡，係數預期小於 1。

輸出：step4_out/etf_flow_check.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/step4_etf_flow_check.py docs/research/rebound_20261127/data docs/research/rebound_20261127/step4_out
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np

LEV = {"00631L": 2.0, "00632R": -1.0}
START = "20251126"


def main():
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows = list(csv.DictReader((data / "processed" / "etf_pcf.csv").open(encoding="utf-8-sig")))
    by = {}
    for r in rows:
        if r["tran_date"] >= START:
            by.setdefault(r["ticker"], {})[r["tran_date"]] = r
    price = {d: float(r["fut_value_ntd"]) / (abs(float(r["tx_qty"])) * 200)
             for d, r in by.get("00632R", {}).items() if float(r["tx_qty"]) != 0 and r["fut_value_ntd"]}
    res = {}
    for t, L in LEV.items():
        ds = sorted(by[t])
        reb, flow, act, dates = [], [], [], []
        skipped = []
        for d0, d1 in zip(ds[:-1], ds[1:]):
            # 只用相鄰交易日（中間不能缺一天）
            g = (dt.datetime.strptime(d1, "%Y%m%d") - dt.datetime.strptime(d0, "%Y%m%d")).days
            a, b = by[t][d0], by[t][d1]
            u0, u1 = float(a["units"]), float(b["units"])
            n0, n1 = float(a["nav"]), float(b["nav"])
            if u1 / u0 > 1.5 or n1 / n0 < 0.6:                 # 分割日
                skipped.append({"date": d1, "why": "split"})
                continue
            if g > 4 or d1 not in price:
                skipped.append({"date": d1, "why": f"gap{g}" if g > 4 else "no_price"})
                continue
            A0 = float(a["fund_size_ntd"])
            r_fund = n1 / n0 - 1
            r_idx = r_fund / L
            F = (u1 - u0) * n1
            reb.append((L * L - L) * A0 * r_idx)
            flow.append(L * F)
            act.append((float(b["tx_qty"]) - float(a["tx_qty"])) * price[d1] * 200)
            dates.append(d1)
        y = np.array(act)
        X = np.column_stack([np.array(reb), np.array(flow)])
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        u = y - X @ beta
        s2 = (u @ u) / (len(y) - 2)
        se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
        pred = X @ beta
        r2 = 1 - (u @ u) / (y @ y)        # 無截距：對 0 的 R²
        rb = np.array(reb)
        big = np.abs(rb) > np.percentile(np.abs(rb), 75)
        sign_ok = float(np.mean(np.sign(y[big]) == np.sign(rb[big])))
        res[t] = {"n_days": len(y), "beta_rebalance": float(beta[0]), "t_rebalance": float(beta[0] / se[0]),
                  "beta_flow": float(beta[1]), "t_flow": float(beta[1] / se[1]), "r2_uncentered": float(r2),
                  "sign_agree_top25pct_rebalance_days": sign_ok, "skipped": skipped,
                  "median_abs_actual_contracts": float(np.median(np.abs(y) / (np.array([price[d] for d in dates]) * 200))),
                  "median_abs_rebalance_contracts": float(np.median(np.abs(rb) / (np.array([price[d] for d in dates]) * 200)))}
    (out / "etf_flow_check.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    for t, v in res.items():
        print(t, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in v.items() if k != "skipped"}, "skipped", len(v["skipped"]))


if __name__ == "__main__":
    main()
