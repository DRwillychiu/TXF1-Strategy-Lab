"""抓元大投信 ETF 每日申購買回清單（PCF），取得基金規模、受益權單位、持有台指期口數。

Willy 11/27 裁決（ev_20261127185215_cc0b）：兩份公開資料都要抓。
來源：元大投信網站申購買回清單頁（https://www.yuantaetfs.com/tradeInfo/pcf/00631L）背後的公開介面
      https://etfapi.yuantaetfs.com/ectranslation/api/bridge  FuncId=PCF/Daily
      參數 date＝公告日（YYYYMMDD）；回傳的 trandate＝資料所屬交易日（公告日的前一交易日）。

禮貌抓取：單一連線、每筆間隔 ≥5 秒、已存檔的日期不重抓；HTTP 403/429/5xx 立刻停止；
         網路中斷（逾時、連線錯誤）最多重試 3 次，每次等 30 秒以上。
原始檔只增不改：docs/research/rebound_20261127/data/raw/yuanta_pcf/<代號>/<公告日>.json

抓取計畫（3 段，依序執行，不平行；11/27 19:30 因伺服器每筆約 8 秒，改成樣本內先抓）：
  1) 每月：2018-01 到 2023-12，每月第一個星期三（樣本內；這段規模小、變化慢）
  2) 每週：2024-01-01 到 2025-11-26 的每個星期三
  3) 逐日：2025-11-27 到 2026-11-27 的每個平日（用來核對 ETF 實際下單口數）
  遇假日介面回空，記成 .empty，不重抓。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/fetch_yuanta_pcf.py docs/research/rebound_20261127/data/raw/yuanta_pcf
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://etfapi.yuantaetfs.com/ectranslation/api/bridge"
UA = "Mozilla/5.0 (research script; polite single-thread)"
GAP_S = 5.0
TICKERS = ("00631L", "00632R")


class Refused(Exception):
    pass


def query(ticker: str, ann_date: str) -> dict | None:
    params = {"APIType": "ETFAPI", "CompanyName": "YUANTAFUNDS", "PageName": f"/tradeInfo/pcf/{ticker}",
              "DeviceId": "null", "FuncId": "PCF/Daily", "AppName": "ETF", "Device": "3", "Platform": "ETF",
              "ticker": ticker, "date": ann_date}
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read().decode("utf-8", "replace")
                return json.loads(body) if body.strip() else None
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) or e.code >= 500:
                raise Refused(f"HTTP {e.code} at {ticker} {ann_date}")
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 3:
                raise
            print(f"  network error {e!r}; retry in {30 * (attempt + 1)} s", flush=True)
            time.sleep(30 * (attempt + 1))
    return None


def weekdays(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


def wednesdays(start: dt.date, end: dt.date):
    d = start + dt.timedelta(days=(2 - start.weekday()) % 7)
    while d <= end:
        yield d
        d += dt.timedelta(days=7)


def main():
    out = Path(sys.argv[1])
    plan = []
    for d in wednesdays(dt.date(2018, 1, 1), dt.date(2023, 12, 31)):
        if d.day <= 7:                       # 每月第一個星期三
            plan.append(d)
    for d in wednesdays(dt.date(2024, 1, 1), dt.date(2025, 11, 26)):
        plan.append(d)
    for d in weekdays(dt.date(2025, 11, 27), dt.date(2026, 11, 27)):
        plan.append(d)
    todo = [(t, d) for d in plan for t in TICKERS
            if not (out / t / f"{d:%Y%m%d}.json").exists() and not (out / t / f"{d:%Y%m%d}.empty").exists()]
    print(f"plan {len(plan)} dates x {len(TICKERS)} tickers; to fetch {len(todo)}; gap {GAP_S}s; "
          f"est {len(todo) * GAP_S / 60:.0f} min", flush=True)
    n_ok = n_empty = 0
    last = 0.0
    for k, (t, d) in enumerate(todo, 1):
        wait = GAP_S - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.time()
        try:
            data = query(t, f"{d:%Y%m%d}")
        except Refused as e:
            print(f"STOP refused: {e}", flush=True)
            break
        (out / t).mkdir(parents=True, exist_ok=True)
        if not data or not data.get("PCF"):
            n_empty += 1
            (out / t / f"{d:%Y%m%d}.empty").write_text("", encoding="utf-8")
        else:
            n_ok += 1
            (out / t / f"{d:%Y%m%d}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        if k % 50 == 0:
            print(f"{k}/{len(todo)} ok={n_ok} empty={n_empty} last={t} {d}", flush=True)
    print(f"done ok={n_ok} empty={n_empty}", flush=True)


if __name__ == "__main__":
    main()
