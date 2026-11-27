"""上架 .pla（L5 2026-11-26 起模擬，不列） 的完整下單清單（每一句下單：訊號名稱、進／出、單別、價位式子、口數、綁哪條腿）＋單別統計。
來源只有 strategies/live/ 的 .pla（去掉註解後逐句解析），不推論。
用法：python tools/order_inventory.py <輸出.md>
"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = [("L1", "L1_TrendLong", "45 分", "開（盤中逐筆）"), ("L2", "L2_TrendShort", "60 分", "關"),
        ("L3", "L3_ConsolidationLong", "15 分", "關"), ("L4", "L4_ConsolidationShort", "15 分", "關"),
        ("L6", "L6_MACrossShort", "5 分", "關")]  # L5 2026-11-26 降為模擬，移出
PAT = re.compile(r'\b(buy\s*to\s*cover|sell\s*short|buy|sell)\s*\(\s*"([^"]+)"\s*\)(.*?)\b(stop|limit|market)\b', re.I | re.S)
ACT = {"buy": ("進場", "買進"), "sellshort": ("進場", "賣出放空"), "sell": ("出場", "賣出"), "buytocover": ("出場", "買回")}
KIND = {"stop": "停損單（觸價）", "limit": "限價單", "market": "市價單"}


def statements(name):
    txt = (ROOT / "strategies/live" / name / f"{name}.pla").read_text(encoding="utf-8", errors="replace")
    txt = re.sub(r"//[^\n]*", "", re.sub(r"\{.*?\}", "", txt, flags=re.S))
    rows = []
    for act, label, mid, kind in PAT.findall(txt):
        mid = " ".join(mid.split())
        q = re.search(r"(\S+)\s+contracts?\b", mid, re.I)
        leg = re.search(r'from\s+entry\s*\(\s*"([^"]+)"', mid, re.I)
        px = re.search(r"\bat\s+(.*)$", mid, re.I)
        when = "這一根收盤" if re.search(r"this\s+bar", mid, re.I) else "下一根"
        side, verb = ACT[re.sub(r"\s+", "", act).lower()]
        rows.append(dict(label=label, side=side, verb=verb, kind=kind.lower(),
                         px=(px.group(1).strip() if px and kind.lower() != "market" else "—"),
                         qty=(q.group(1) if q else "全部"), leg=(leg.group(1) if leg else "—"), when=when))
    engine = bool(re.search(r"\bSetStopLoss\s*\(", txt, re.I))
    return rows, engine


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    L = ["# 六支上架策略的完整下單清單（2026-11-23，由 .pla 逐句解析）", "",
         "> 來源：`strategies/live/<策略>/<策略>.pla`。程式：`tools/order_inventory.py`。「價位式子」是 .pla 原文的變數名。",
         "> 同一個訊號名稱在 .pla 出現多句（不同條件分支）時各列一列。", ""]
    summ, detail = [], []
    for key, name, tf, iog in LIVE:
        rows, engine = statements(name)
        c = Counter((r["side"], r["kind"]) for r in rows)
        uniq = len({r["label"] for r in rows})
        summ.append(f"| {key} | {tf} | {iog} | {uniq} | {c[('進場', 'market')]} | {c[('進場', 'stop')]} | {c[('進場', 'limit')]} | "
                    f"{c[('出場', 'market')]} | {c[('出場', 'stop')]} | {c[('出場', 'limit')]} | {'有' if engine else '無'} |")
        detail += [f"## {key} {name}（{len(rows)} 句、{uniq} 個訊號名稱）", "",
                   "| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |", "|---|---|---|---|---|---|---|---|"]
        detail += [f"| {r['label']} | {r['side']} | {r['verb']} | {KIND[r['kind']]} | {r['px']} | {r['qty']} | {r['leg']} | {r['when']} |" for r in rows]
        if engine:
            detail.append("| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |")
        detail.append("")
    L += ["## 一、單別統計（訊號名稱個數與各單別句數）", "",
          "| 策略 | 操作週期 | 盤中下單 | 訊號名稱 | 進場市價 | 進場停損單 | 進場限價 | 出場市價 | 出場停損單 | 出場限價 | 引擎停損 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"] + summ + ["", "## 二、逐句清單", ""] + detail
    Path(sys.argv[1]).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:6] + L[6:6 + 12]))


if __name__ == "__main__":
    main()
