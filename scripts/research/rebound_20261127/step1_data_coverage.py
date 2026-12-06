"""第 1 步：資料涵蓋檢查＋制度規模估算（不看任何報酬）。

用途：
  1. 數 TXF1 1 分 K 每年的交易日、日盤／夜盤 K 棒數、日盤第一根時間，確認哪些年份能測哪些機制。
  2. 用公式估算槓桿／反向 ETF 收盤再平衡需要的台指期口數（AUM 數字是新聞轉述，標待確認）。
  3. 數 2026 年 TXF1 日盤平均成交量，當作再平衡口數的比較基準。

不計算任何前瞻報酬或訊號績效（第 1 步只找機制，不找訊號）。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/step1_data_coverage.py ^
      .cache/quotes_merged/TXF1_1min_merged_20261125.txt ^
      docs/research/rebound_20261127/step1_out
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


def session_of(hhmm: int) -> str:
    # 日盤 08:45–13:45；夜盤 15:00–05:00（K 棒時間為結束時間）
    if 846 <= hhmm <= 1345:
        return "day"
    if hhmm >= 1501 or hhmm <= 500:
        return "night"
    return "other"


def scan(path: Path):
    years = defaultdict(lambda: {"days": set(), "day_bars": 0, "night_bars": 0,
                                 "other_bars": 0, "first_day_bar": defaultdict(int)})
    first_night_date = None
    day_first = {}  # date -> earliest day-session hhmm
    vol_2026_day = defaultdict(int)
    vol_2026_last15 = defaultdict(int)  # 13:31–13:45（現貨收盤後到期貨日盤收盤）
    with path.open("r", encoding="utf-8-sig", errors="replace") as f:
        next(f)
        for line in f:
            p = line.split(",")
            if len(p) < 9:
                continue
            d = p[0].strip()
            t = p[1].strip()
            hhmm = int(t[0:2]) * 100 + int(t[3:5])
            y = int(d.split("/")[0])
            s = session_of(hhmm)
            rec = years[y]
            rec["days"].add(d)
            rec[f"{s}_bars"] += 1
            if s == "night" and hhmm >= 1501 and first_night_date is None:
                first_night_date = d
            if s == "day":
                cur = day_first.get(d)
                if cur is None or hhmm < cur:
                    day_first[d] = hhmm
                if y == 2026:
                    vol_2026_day[d] += int(float(p[8]))
                    if 1331 <= hhmm <= 1345:
                        vol_2026_last15[d] += int(float(p[8]))
    for d, hm in day_first.items():
        years[int(d.split("/")[0])]["first_day_bar"][hm] += 1
    return years, first_night_date, vol_2026_day, vol_2026_last15


def rebalance_estimate(index_level: float):
    """槓桿 ETF 每日再平衡需求 = AUM × L × (L − 1) × 當日報酬。
    L=2（正2）與 L=−1（反1）的 L(L−1) 都是 +2：跌的那天兩者都要「賣」曝險，漲的那天都要「買」。
    AUM 來源（待確認，皆為新聞／第三方轉述）：
      00631L：1,500 億（證交所 e添富，2026-05-22，經濟日報轉述）
      00632R：230.8 億（Pocket，2026-11-12）
    """
    aum = {"00631L": (1500e8, 2.0), "00632R": (230.8e8, -1.0)}
    contract_value = index_level * 200  # 大台每點 200 元
    rows = []
    for r in (-0.01, -0.02, -0.03, -0.05):
        total = 0.0
        for name, (a, lev) in aum.items():
            total += a * lev * (lev - 1) * r
        rows.append({"index_return": r,
                     "rebalance_ntd": round(total),
                     "txf_contracts": round(total / contract_value)})
    return rows


def main():
    src = Path(sys.argv[1])
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    years, first_night, vol26, vol26_l15 = scan(src)
    rows = []
    for y in sorted(years):
        r = years[y]
        fdb = r["first_day_bar"]
        top = max(fdb.items(), key=lambda kv: kv[1])[0] if fdb else None
        rows.append({"year": y, "trading_days": len(r["days"]),
                     "day_bars": r["day_bars"], "night_bars": r["night_bars"],
                     "other_bars": r["other_bars"],
                     "most_common_first_day_bar": f"{top // 100:02d}:{top % 100:02d}" if top else ""})
    with (out / "coverage_by_year.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    vols = sorted(vol26.values())
    med = vols[len(vols) // 2] if vols else 0
    mean = sum(vols) / len(vols) if vols else 0
    l15 = list(vol26_l15.values())
    l15_mean = sum(l15) / len(l15) if l15 else 0
    reb = rebalance_estimate(37854.0)  # 11/25 15:04 收盤，見 RANGE_LONG 報告
    summary = {"source": str(src), "first_night_session_date": first_night,
               "txf1_2026_day_volume_mean": round(mean), "txf1_2026_day_volume_median": med,
               "txf1_2026_days": len(vols),
               "txf1_2026_1331_1345_volume_mean": round(l15_mean), "rebalance_estimate_index_37854": reb}
    (out / "step1_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        print(r)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
