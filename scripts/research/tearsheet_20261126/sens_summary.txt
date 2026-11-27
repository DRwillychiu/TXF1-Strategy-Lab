"""彙整參數敏感度（out/sens_<策略>.json）→ 紅燈清單。標準：TEARSHEET_criteria 第 5 項。
Usage: python -X utf8 scripts/research/tearsheet_20261126/sens_summary.py
紅燈 A（脆弱）：任一方向淨利比原值掉超過 30%。
紅燈 B（孤立最佳點）：兩側都比原值差超過 15%。
另列「兩側都比原值好超過 15%」（原值落在谷底）與「兩側都和原值逐筆相同」（這個範圍內沒作用）。
輸出：out/sens_summary.json ＋螢幕表。
"""
import json

import ts_engine as E

out = {}
for name in ["L1", "L3", "L5", "L2", "L4", "L6"]:
    f = E.OUT / f"sens_{name}.json"
    if not f.exists():
        print(name, "尚未完成")
        continue
    d = json.loads(f.read_text(encoding="utf-8"))
    base = d["base"]["net"]
    rows = []
    for k, r in d["params"].items():
        lo, hi = r["lo"], r["hi"]
        if "error" in lo or "error" in hi:
            rows.append({"param": k, "value": r["value"], "flag": "錯誤", "note": lo.get("error") or hi.get("error")})
            continue
        cl, ch = (lo["net"] - base) / abs(base), (hi["net"] - base) / abs(base)
        same = lo.get("same_as_base") and hi.get("same_as_base")
        flag = []
        if same:
            flag.append("無作用")
        else:
            if min(cl, ch) < -0.30:
                flag.append("A脆弱")
            if cl < -0.15 and ch < -0.15:
                flag.append("B孤立最佳點")
            if cl > 0.15 and ch > 0.15:
                flag.append("谷底")
        rows.append({"param": k, "value": r["value"], "lo_value": lo["value"], "hi_value": hi["value"],
                     "lo_net": lo["net"], "hi_net": hi["net"], "lo_chg": round(cl, 3), "hi_chg": round(ch, 3),
                     "lo_mdd": lo["mdd_closed"], "hi_mdd": hi["mdd_closed"], "lo_n": lo["trades"], "hi_n": hi["trades"],
                     "flag": "、".join(flag)})
    red = [r for r in rows if r["flag"] and r["flag"] not in ("無作用",)]
    out[name] = {"base": d["base"], "n_params": len(rows), "n_red": len([r for r in rows if "A" in r["flag"] or "B" in r["flag"]]),
                 "n_noop": len([r for r in rows if r["flag"] == "無作用"]), "rows": rows}
    print(f"\n== {name} 基準淨利 {base}，測 {len(rows)} 個參數；紅燈 {out[name]['n_red']} 個；範圍內無作用 {out[name]['n_noop']} 個")
    for r in sorted(red, key=lambda r: min(r.get("lo_chg", 0), r.get("hi_chg", 0))):
        if r["flag"] == "錯誤":
            print(f"  {r['param']}: 錯誤 {r['note']}")
            continue
        print(f"  {r['param']}={r['value']}: −20%→{r['lo_value']} 淨利 {r['lo_net']}（{r['lo_chg']:+.0%}） | +20%→{r['hi_value']} 淨利 {r['hi_net']}（{r['hi_chg']:+.0%}）  [{r['flag']}]")
(E.OUT / "sens_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
