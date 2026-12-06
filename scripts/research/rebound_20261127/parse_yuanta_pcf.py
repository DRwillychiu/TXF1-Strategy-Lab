"""把元大 PCF 原始檔（fetch_yuanta_pcf.py 抓的 JSON）整理成每日表，並做金標準核對。

輸入：data/raw/yuanta_pcf/<代號>/<公告日>.json（只讀，不改）
輸出：data/processed/etf_pcf.csv（每列一個代號、一個資料交易日）
      data/processed/etf_pcf_checks.json（金標準核對與缺漏統計）

欄位：
  ticker, ann_date（公告日）, tran_date（資料所屬交易日）, fund_size_ntd（totalav，基金淨資產）,
  units（osunit）, nav, tx_qty（臺股期貨口數合計，正＝多、負＝空）, mtx_qty（小型臺指口數）,
  fut_value_ntd（期貨曝險金額）, stk_value_ntd（股票市值）, tx_months（持有的 TX 月份）

金標準（新聞或官方公開數字，見第 4 步資料報告）：
  00631L 2026-05-19 清單台指期 160.87%（經濟日報轉述）
  00632R 2026-07-09 基金淨資產 24,217,147,873；臺股期貨 −2,650 口（元大公告，搜尋結果轉述）
  00632R 2026-07-17 臺股期貨 −2,920 口；總淨值 25,267,325,354（同上）

執行：
  python -I -X utf8 scripts/research/rebound_20261127/parse_yuanta_pcf.py docs/research/rebound_20261127/data
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

GOLD = [
    {"ticker": "00632R", "tran_date": "20260709", "field": "fund_size_ntd", "value": 24217147873},
    {"ticker": "00632R", "tran_date": "20260709", "field": "tx_qty", "value": -2650},
    {"ticker": "00632R", "tran_date": "20260717", "field": "tx_qty", "value": -2920},
    {"ticker": "00632R", "tran_date": "20260717", "field": "fund_size_ntd", "value": 25267325354},
]


def parse_one(p: Path) -> dict | None:
    d = json.loads(p.read_text(encoding="utf-8"))
    pcf = d.get("PCF") or {}
    if not pcf:
        return None
    fw = (d.get("FundWeights") or {})
    fut = fw.get("FutureWeights") or []
    summ = fw.get("Summary") or {}
    tx = sum(float(f.get("qty") or 0) for f in fut if (f.get("code") or "").upper() == "TX")
    mtx = sum(float(f.get("qty") or 0) for f in fut if (f.get("code") or "").upper() in ("MTX", "MXF"))
    months = sorted({str(f.get("ym")) for f in fut if (f.get("code") or "").upper() == "TX"})
    return {"ticker": pcf.get("markcd"), "ann_date": pcf.get("anndate"), "tran_date": pcf.get("trandate"),
            "fund_size_ntd": pcf.get("totalav"), "units": pcf.get("osunit"), "nav": pcf.get("nav"),
            "tx_qty": tx, "mtx_qty": mtx, "fut_value_ntd": summ.get("futvalues"),
            "stk_value_ntd": summ.get("stkvalues"), "tx_months": "|".join(months), "src": p.name}


def main():
    base = Path(sys.argv[1])
    raw = base / "raw" / "yuanta_pcf"
    rows, empties = [], {}
    for tdir in sorted(x for x in raw.iterdir() if x.is_dir()):
        empties[tdir.name] = len(list(tdir.glob("*.empty")))
        for p in sorted(tdir.glob("*.json")):
            r = parse_one(p)
            if r:
                rows.append(r)
    # 同一交易日可能被不同公告日查到（假日查詢會回最近一筆），去重保留第一筆
    seen, uniq, dup = set(), [], 0
    for r in sorted(rows, key=lambda x: (x["ticker"], x["tran_date"], x["ann_date"])):
        k = (r["ticker"], r["tran_date"])
        if k in seen:
            dup += 1
            continue
        seen.add(k)
        uniq.append(r)
    out = base / "processed"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "etf_pcf.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(uniq[0].keys()))
        w.writeheader()
        w.writerows(uniq)
    idx = {(r["ticker"], r["tran_date"]): r for r in uniq}
    gold = []
    for g in GOLD:
        r = idx.get((g["ticker"], g["tran_date"]))
        got = r[g["field"]] if r else None
        gold.append({**g, "got": got, "match": (got is not None and abs(float(got) - g["value"]) < 0.5)})
    summary = {}
    for t in sorted({r["ticker"] for r in uniq}):
        rs = [r for r in uniq if r["ticker"] == t]
        summary[t] = {"n_days": len(rs), "first": rs[0]["tran_date"], "last": rs[-1]["tran_date"],
                      "fund_size_first": rs[0]["fund_size_ntd"], "fund_size_last": rs[-1]["fund_size_ntd"],
                      "tx_qty_first": rs[0]["tx_qty"], "tx_qty_last": rs[-1]["tx_qty"],
                      "empty_queries": empties.get(t, 0)}
    checks = {"rows": len(uniq), "duplicates_dropped": dup, "gold": gold, "summary": summary}
    (out / "etf_pcf_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
