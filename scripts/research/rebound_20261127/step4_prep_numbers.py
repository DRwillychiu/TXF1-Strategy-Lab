"""第 4 步前的數字更新（只用外部資料，不讀 2018 以後的 TXF1 價格）。

1. 機制 A：用期交所逐次保證金，算「只放原始保證金（c=1）」帳戶的追繳、代為沖銷門檻（占指數 %）。
   指數水準用 00632R 清單的期貨曝險 ÷ 台指期口數 ÷ 200 反推（00632R 幾乎全部是台指期空單），不讀價格檔。
2. 機制 B：兩檔 ETF 合計規模、每跌 1% 要賣的大台口數，逐年統計。

輸入：data/processed/tx_margin_history.csv、data/processed/etf_pcf.csv
輸出：step4_prep/prep_numbers.json

執行：
  python -I -X utf8 scripts/research/rebound_20261127/step4_prep_numbers.py docs/research/rebound_20261127/data docs/research/rebound_20261127/step4_prep
"""
from __future__ import annotations

import csv
import json
import statistics as st
import sys
from bisect import bisect_right
from pathlib import Path


def main():
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    mrows = [r for r in csv.DictReader((data / "processed" / "tx_margin_history.csv").open(encoding="utf-8-sig"))
             if r["init_after"] and not r["effective"].startswith("?")]
    mrows.sort(key=lambda r: r["effective"])
    mdates = [r["effective"] for r in mrows]
    erows = list(csv.DictReader((data / "processed" / "etf_pcf.csv").open(encoding="utf-8-sig")))
    by_date = {}
    for r in erows:
        by_date.setdefault(r["tran_date"], {})[r["ticker"]] = r
    series = []
    for d in sorted(by_date):
        x = by_date[d]
        if "00632R" not in x or "00631L" not in x:
            continue
        r = x["00632R"]
        tx = abs(float(r["tx_qty"])) + 4 * abs(float(r["mtx_qty"] or 0)) / 4  # mtx 口數另計，這裡只看 TX
        if tx <= 0:
            continue
        # 00632R 期貨曝險裡也可能有 NYF；只用 TX 口數反推會高估指數，改用基金規模 ÷ 口數近似（−1 倍、全用 TX）
        p_idx = float(r["fund_size_ntd"]) / (abs(float(r["tx_qty"])) * 200)
        A = float(x["00631L"]["fund_size_ntd"]) + float(r["fund_size_ntd"])
        q1 = 2 * A * 0.01 / (p_idx * 200)
        iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        i = bisect_right(mdates, iso) - 1
        m = mrows[i] if i >= 0 else None
        thr = None
        if m:
            init, maint = int(m["init_after"]), int(m["maint_after"])
            thr = {"init": init, "maint": maint,
                   "call_pct": round((init - maint) / (p_idx * 200) * 100, 2),
                   "liq_pct": round(0.75 * init / (p_idx * 200) * 100, 2),
                   "init_pct_of_value": round(init / (p_idx * 200) * 100, 2)}
        series.append({"date": iso, "year": int(d[:4]), "index_implied": round(p_idx), "aum_total_e8": round(A / 1e8, 1),
                       "aum_00631L_e8": round(float(x["00631L"]["fund_size_ntd"]) / 1e8, 1),
                       "aum_00632R_e8": round(float(r["fund_size_ntd"]) / 1e8, 1),
                       "contracts_per_1pct_drop": round(q1), "margin": thr})
    years = {}
    for s in series:
        years.setdefault(s["year"], []).append(s)
    summary = {}
    for y, ss in sorted(years.items()):
        summary[y] = {"n": len(ss),
                      "aum_total_e8_median": round(st.median(x["aum_total_e8"] for x in ss)),
                      "aum_00631L_share_median": round(st.median(x["aum_00631L_e8"] / x["aum_total_e8"] for x in ss), 3),
                      "contracts_per_1pct_median": round(st.median(x["contracts_per_1pct_drop"] for x in ss)),
                      "index_implied_median": round(st.median(x["index_implied"] for x in ss)),
                      "call_pct_median": st.median(x["margin"]["call_pct"] for x in ss if x["margin"]) if any(x["margin"] for x in ss) else None,
                      "liq_pct_median": st.median(x["margin"]["liq_pct"] for x in ss if x["margin"]) if any(x["margin"] for x in ss) else None}
    res = {"note": "指數水準由 00632R 規模 ÷（TX 口數 × 200）近似；00632R 早年也有少量 NYF，會略為高估指數（低估口數）",
           "by_year": summary, "latest": series[-1] if series else None}
    (out / "prep_numbers.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
