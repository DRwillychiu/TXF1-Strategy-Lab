"""從期交所公告／新聞稿原始檔整理「臺股期貨（TX）保證金」歷次調整表，並做一致性核對。

輸入（只讀）：data/raw/taifex_margin/docs_index.json、docs/、current_indexMargingDown.csv
輸出：data/processed/tx_margin_history.csv、data/processed/tx_margin_checks.json

抽取順序（同一則公告有多個來源時，全部抽出來互相核對）：
  1) 公告頁附件「保證金調整列表 .csv」（MS950；欄位：調整後原始／維持／結算、調整前原始／維持／結算）
  2) 新聞稿或公告函 .pdf（pypdf 抽文字；在「臺股期貨」後面找 3 或 6 個千分位數字）
  3) 掃描檔（抽不到文字）→ 標記 no_text，不猜數字

核對：
  A. 同一天的公告 csv 與新聞稿 pdf 數字要一致（兩份獨立官方文件）
  B. 串接：第 k 次的「調整前」應等於第 k−1 次的「調整後」；不相等＝中間有漏掉的調整（列出缺口）
  C. 最後一次「調整後」應等於期交所現行保證金表（indexMargingDown，更新日 2026/08/12）
  D. 已知新聞數字：2024-08-22 實施 265,000→292,000；2025-08-07 實施 339,000→306,000；2026-06-18 實施 578,000→636,000

執行：
  python -I -X utf8 scripts/research/rebound_20261127/parse_taifex_margin.py docs/research/rebound_20261127/data
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

NUM = r"\d{1,3}(?:,\d{3})+|\d{4,7}"
KNOWN = [("2024-08-22", 265000, 292000), ("2025-08-07", 339000, 306000), ("2026-06-18", 578000, 636000)]


def roc_date(y, m, d):
    return f"{int(y) + 1911:04d}-{int(m):02d}-{int(d):02d}"


def effective_dates(title: str):
    """回傳 (生效日, 預計結束日或 None)。生效日＝該日一般交易時段結束後起實施。"""
    t = title.replace(" ", "")
    m = re.search(r"實施期間自(\d+)年(\d+)月(\d+)日.*?至(\d+)年(\d+)月(\d+)日", t)
    if m:
        return roc_date(*m.group(1, 2, 3)), roc_date(*m.group(4, 5, 6))
    m = re.search(r"自(\d+)年(\d+)月(\d+)日(?:一般)?交易時段結束後", t)
    if m:
        return roc_date(*m.group(1, 2, 3)), None
    m = re.search(r"順延至(\d+)月(\d+)日", t)
    return None, None


def triple(nums):
    a = sorted(nums, reverse=True)
    return {"init": a[0], "maint": a[1], "clear": a[2]}


def from_csv(b: bytes):
    for enc in ("cp950", "utf-8-sig"):
        try:
            s = b.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return None
    for row in csv.reader(io.StringIO(s)):
        if len(row) >= 9 and row[1].strip() == "TX":
            v = [int(float(x)) for x in row[3:9]]
            return {"after": {"init": v[0], "maint": v[1], "clear": v[2]},
                    "before": {"init": v[3], "maint": v[4], "clear": v[5]}, "how": "csv"}
    return None


def from_text(text: str):
    t = re.sub(r"\s+", "", text)
    if not t:
        return None
    pos = [m.start() for m in re.finditer(r"臺股期貨", t)]
    # 表頭判斷要避開「調整前後金額」這種字樣
    ma = re.search(r"(?<!前)調整後", t)
    mb = re.search(r"調整前(?!後)", t)
    hdr_after = ma.start() if ma else -1
    hdr_before = mb.start() if mb else -1
    for p in pos:
        seg = t[p:p + 160]
        nums = [int(x.replace(",", "")) for x in re.findall(NUM, seg)]
        nums = [x for x in nums if 10000 <= x <= 3000000]
        if len(nums) >= 6:
            first, second = triple(nums[0:3]), triple(nums[3:6])
            if hdr_before != -1 and hdr_after != -1 and hdr_before < hdr_after:
                return {"before": first, "after": second, "how": "text6_before_first"}
            return {"after": first, "before": second, "how": "text6"}
        if len(nums) >= 3:
            return {"after": triple(nums[0:3]), "before": None, "how": "text3"}
    return from_code_table(text, hdr_after, hdr_before)


def from_code_table(text: str, hdr_after: int = -1, hdr_before: int = -1):
    """舊格式（2017–2019 新聞稿）：表格以契約代碼「TX」開頭，下一列「保證金 96,000 74,000 71,000 83,000 …」。
    要用 layout 模式抽出的文字（保留欄位空白）。"""
    for m in re.finditer(r"(?<![A-Z])TX(?![A-Z0-9])", text):
        seg = text[m.end():m.end() + 400]
        if seg.find("保證金") < 0:
            continue
        nums = [int(x.replace(",", "")) for x in re.findall(NUM, seg)]
        nums = [x for x in nums if 10000 <= x <= 3000000]
        if len(nums) >= 6:
            first, second = triple(nums[0:3]), triple(nums[3:6])
            if hdr_before != -1 and hdr_after != -1 and hdr_before < hdr_after:
                return {"before": first, "after": second, "how": "code6_before_first"}
            return {"after": first, "before": second, "how": "code6"}
    return None


def pdf_text(p: Path) -> str:
    try:
        from pypdf import PdfReader
        pages = PdfReader(str(p)).pages
        plain = "\n".join((pg.extract_text() or "") for pg in pages)
        layout = "\n".join((pg.extract_text(extraction_mode="layout") or "") for pg in pages)
        return plain + "\n__LAYOUT__\n" + layout   # 舊格式表格要靠 layout 模式保留欄位空白
    except Exception as e:  # 壞檔或加密
        return f"__ERR__{e!r}"


def main():
    base = Path(sys.argv[1])
    raw = base / "raw" / "taifex_margin"
    docs = raw / "docs"
    idx = json.loads((raw / "docs_index.json").read_text(encoding="utf-8"))
    recs = []
    for r in idx:
        eff, until = effective_dates(r["title"])
        files = [r.get("file")] + list(r.get("attachments") or [])
        cands = []
        for fn in [f for f in files if f]:
            p = docs / fn
            if not p.exists():
                continue
            b = p.read_bytes()
            if fn.lower().endswith(".csv"):
                x = from_csv(b)
            elif fn.lower().endswith(".pdf") or b[:4] == b"%PDF":
                tx = pdf_text(p)
                x = from_text(tx) if not tx.startswith("__ERR__") else None
                if x is None and len(re.sub(r"\s+", "", tx)) < 50:
                    cands.append({"how": "no_text", "file": fn})
                    continue
            else:
                x = None  # 公告頁 html 本身不含表格
            if x:
                x["file"] = fn
                cands.append(x)
        recs.append({"announce": r["date"].replace("/", "-"), "effective": eff, "temporary_until": until,
                     "title": r["title"][:120], "cands": cands, "is_press": "newsDetail" not in r["url"]})
    # 依生效日合併（公告＋新聞稿）
    by_eff = {}
    for x in recs:
        key = x["effective"] or f"?{x['announce']}"
        by_eff.setdefault(key, []).append(x)
    table, check_a = [], []
    for key in sorted(by_eff):
        group = by_eff[key]
        vals = [c for g in group for c in g["cands"] if c.get("after")]
        no_text = [c["file"] for g in group for c in g["cands"] if c.get("how") == "no_text"]
        agree = None
        if len(vals) >= 2:
            agree = all(v["after"] == vals[0]["after"] for v in vals[1:])
            check_a.append({"effective": key, "n_sources": len(vals), "agree_after": agree})
        best = next((v for v in vals if v["how"] == "csv"), None) or next((v for v in vals if v.get("before")), None) \
            or (vals[0] if vals else None)
        table.append({"effective": key, "announce": group[0]["announce"],
                      "temporary_until": next((g["temporary_until"] for g in group if g["temporary_until"]), None),
                      "init_after": best["after"]["init"] if best else None,
                      "maint_after": best["after"]["maint"] if best else None,
                      "clear_after": best["after"]["clear"] if best else None,
                      "init_before": (best.get("before") or {}).get("init") if best else None,
                      "maint_before": (best.get("before") or {}).get("maint") if best else None,
                      "clear_before": (best.get("before") or {}).get("clear") if best else None,
                      "how": best["how"] if best else ("no_text" if no_text else "not_found"),
                      "n_sources": len(vals), "sources_agree": agree,
                      "title": group[0]["title"]})
    # 「回調」（春節後恢復）公告若抽不到數字：用下一次有「調整前」數字的公告回推（中間只隔暫時調高的視窗才可推）。
    # 暫時調高的視窗（temporary_until 有值）抽不到數字的，維持空白＝待確認，回測時這幾天排除。
    # 由後往前推：某次「回調」後的水準＝下一次調整的「調整前」；若下一筆是「暫時調高＋回調」一組，
    # 則回調後的水準＝暫時調高前的水準（回調的定義），可以再往前傳。
    for i in range(len(table) - 1, -1, -1):
        row = table[i]
        if row["init_after"] is not None or "回調" not in row["title"]:
            continue
        for nxt in table[i + 1:]:
            if nxt["init_after"] is None and nxt["temporary_until"]:
                continue                                   # 跳過暫時調高的視窗
            if nxt["init_before"] is not None:
                src = ("before", nxt["init_before"], nxt["maint_before"], nxt["clear_before"])
            elif "回調" in nxt["title"] and nxt["init_after"] is not None:
                src = ("after", nxt["init_after"], nxt["maint_after"], nxt["clear_after"])
            else:
                break
            row.update({"init_after": src[1], "maint_after": src[2], "clear_after": src[3],
                        "how": f"chain_inferred_from_{nxt['effective']}_{src[0]}"})
            break
    # B 串接
    gaps = []
    prev = None
    for row in table:
        if row["init_after"] is None:
            continue
        if prev and row["init_before"] is not None and row["init_before"] != prev["init_after"]:
            gaps.append({"between": [prev["effective"], row["effective"]],
                         "prev_after": prev["init_after"], "this_before": row["init_before"]})
        prev = row
    # C 現行表
    cur = None
    s = (raw / "current_indexMargingDown.csv").read_bytes().decode("cp950", "replace")
    for line in s.splitlines():
        if line.startswith("臺股期貨"):
            parts = line.split(",")
            cur = {"clear": int(parts[1]), "maint": int(parts[2]), "init": int(parts[3])}
    last = [r for r in table if r["init_after"] is not None][-1]
    check_c = {"current_table": cur, "last_after": {"init": last["init_after"], "maint": last["maint_after"],
                                                     "clear": last["clear_after"]},
               "match": cur == {"clear": last["clear_after"], "maint": last["maint_after"], "init": last["init_after"]}}
    # D 已知新聞數字
    check_d = []
    for eff, before, after in KNOWN:
        row = next((r for r in table if r["effective"] == eff), None)
        check_d.append({"effective": eff, "expected_before": before, "expected_after": after,
                        "got_before": row and row["init_before"], "got_after": row and row["init_after"],
                        "match": bool(row and row["init_before"] == before and row["init_after"] == after)})
    out = base / "processed"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "tx_margin_history.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0].keys()))
        w.writeheader()
        w.writerows(table)
    checks = {"n_announcements": len(recs), "n_effective_dates": len(table),
              "parsed": sum(1 for r in table if r["init_after"] is not None),
              "not_parsed": [{"effective": r["effective"], "how": r["how"], "title": r["title"][:60]}
                             for r in table if r["init_after"] is None],
              "A_two_sources": check_a, "B_chain_gaps": gaps, "C_current": check_c, "D_known": check_d}
    (out / "tx_margin_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in checks.items() if k != "A_two_sources"}, ensure_ascii=False, indent=1))
    print("A agree:", sum(1 for a in check_a if a["agree_after"]), "/", len(check_a))


if __name__ == "__main__":
    main()
