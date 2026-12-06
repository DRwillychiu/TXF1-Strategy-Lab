"""抓期交所「臺股期貨（TX）保證金調整」的官方公告與新聞稿，建立歷年保證金表。

Willy 11/27 裁決（ev_20261127185215_cc0b）：「保證金你去抓取現有有紀錄的部分即可。近期26年很頻繁調整保證金。」

來源（官方）：
  期交所「最新消息 → 歷史資料區」查詢：https://www.taifex.com.tw/cht/11/hisNews
    關鍵字「臺股期貨+保證金」、日期 2010/01/01–2026/11/27（含公告與新聞稿）
  公告頁（newsDetail）附件：保證金調整列表 .csv 或公告函 .pdf
  新聞稿 .pdf：內含「調整後／調整前」原始、維持、結算保證金表
  現行保證金：https://www.taifex.com.tw/cht/5/indexMargingDown （CSV，MS950）

禮貌抓取：單一連線、每筆間隔 ≥6 秒、已存檔不重抓、HTTP 403/429/5xx 立刻停止。
原始檔只增不改：docs/research/rebound_20261127/data/raw/taifex_margin/

用法（依序）：
  python -I -X utf8 fetch_taifex_margin.py search <raw_dir>
  python -I -X utf8 fetch_taifex_margin.py docs   <raw_dir>
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) research script; polite single-thread"
GAP_S = 6.0
BASE = "https://www.taifex.com.tw"
_last = [0.0]
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


class Refused(Exception):
    pass


def fetch(url: str, data: dict | None = None, referer: str | None = None) -> bytes:
    wait = GAP_S - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    headers = {"User-Agent": UA}
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
        headers.update({"Content-Type": "application/x-www-form-urlencoded", "Origin": BASE,
                        "Referer": referer or url})
    req = urllib.request.Request(url, data=body, headers=headers)
    for attempt in range(4):
        try:
            with _opener.open(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) or e.code >= 500:
                raise Refused(f"HTTP {e.code} {url}")
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
            time.sleep(30 * (attempt + 1))
    raise RuntimeError("unreachable")


def abs_url(u: str) -> str:
    u = html.unescape(u)
    if u.startswith("http"):
        return u
    if u.startswith("newsDetail"):
        return f"{BASE}/cht/11/{u}"
    return urllib.parse.urljoin(BASE + "/", u)


def safe_url(u: str) -> str:
    return urllib.parse.quote(u, safe=":/?=&%()+,._-~")


def fname(u: str) -> str:
    tail = urllib.parse.unquote(u.split("/")[-1].split("?")[-1])
    h = hashlib.md5(u.encode()).hexdigest()[:8]
    return f"{h}_{re.sub(r'[^0-9A-Za-z_.-]', '_', tail)[-60:]}"


def search(raw: Path):
    raw.mkdir(parents=True, exist_ok=True)
    f = raw / "hisNews_TX_margin_20100101_20261127.html"
    if not f.exists():
        fetch(f"{BASE}/cht/11/hisNews")  # 取得 session cookie
        f.write_bytes(fetch(f"{BASE}/cht/11/hisNews",
                            {"isQuery": "1", "queryStartDate": "2010/01/01", "queryEndDate": "2026/11/27",
                             "newsType": "", "queryKeyWord": "臺股期貨+保證金"},
                            referer=f"{BASE}/cht/11/hisNews"))
    s = f.read_bytes().decode("utf-8", "replace")
    rows = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", s, flags=re.S):
        t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r))).strip()
        m = re.match(r"(\d{4}/\d{2}/\d{2})\s+(.*)", t)
        links = re.findall(r'href="([^"]+)"', r)
        if m and links:
            rows.append({"date": m.group(1), "title": m.group(2), "url": abs_url(links[0])})
    (raw / "hisNews_index.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    cur = raw / "current_indexMargingDown.csv"
    if not cur.exists():
        cur.write_bytes(fetch(f"{BASE}/cht/5/indexMargingDown"))
    print("rows", len(rows), flush=True)


def docs(raw: Path):
    rows = json.loads((raw / "hisNews_index.json").read_text(encoding="utf-8"))
    ddir = raw / "docs"
    ddir.mkdir(exist_ok=True)
    log = []
    for r in rows:
        u = r["url"]
        f = ddir / fname(u)
        try:
            if not f.exists():
                f.write_bytes(fetch(safe_url(u)))
            r["file"] = f.name
            if "newsDetail" in u:  # 公告頁：再抓附件（csv 優先，pdf 也抓）
                s = html.unescape(f.read_bytes().decode("utf-8", "replace"))   # 舊公告頁的連結被跳脫成文字
                atts = [abs_url(a) for a in dict.fromkeys(re.findall(r'href="([^"]+)"', s))
                        if "/attach/" in a and re.search(r"\.(csv|pdf)$", a, flags=re.I)]
                r["attachments"] = []
                for a in atts:
                    fa = ddir / fname(a)
                    if not fa.exists():
                        fa.write_bytes(fetch(safe_url(a)))
                    r["attachments"].append(fa.name)
        except Refused as e:
            print("STOP", e, flush=True)
            break
        except urllib.error.HTTPError as e:
            r["error"] = f"HTTP {e.code}"
            print("skip", r["date"], e.code, flush=True)
        log.append(r)
        print("ok", r["date"], r["title"][:40], flush=True)
    (raw / "docs_index.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    mode, raw = sys.argv[1], Path(sys.argv[2])
    {"search": search, "docs": docs}[mode](raw)
