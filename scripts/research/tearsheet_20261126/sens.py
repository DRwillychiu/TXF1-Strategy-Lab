"""參數敏感度：每個連續型參數各調 −20%／+20%，其他不動，重跑全期（標準：docs/ops/tearsheet_20261126/TEARSHEET_criteria_20261126.md 第 5 項）。
Usage: python -X utf8 scripts/research/tearsheet_20261126/sens.py L2
輸出：out/sens_<策略>.json
"""
import json, re, sys
import ts_engine as E

EXC = re.compile(r"(_On$|^On_|Gate|Mode|Form$|Kill|Holiday|Registry|Valid|Flat_Time|Block_End|Start_Date|Build|Lots|Log|UseClose|Require|_Pat$|Group|Persist|Night|Fri|Manual)")
name = sys.argv[1]
fd = E.Feed(name)
base_p = fd.defaults()
skip = set()
if name == "L6":
    from test_l6_v020_clean import REMOVED
    skip = set(REMOVED)
base = fd.run(); bs = E.stats(base)
res = {"strategy": name, "base": bs, "params": {}}
print(name, "base", bs, flush=True)
for k, v in base_p.items():
    if k in skip or isinstance(v, bool) or not isinstance(v, (int, float)) or v == 0 or EXC.search(k):
        continue
    isint = float(v).is_integer() and abs(v) >= 3
    row = {"value": v}
    for tag, f in (("lo", 0.8), ("hi", 1.2)):
        nv = v * f
        if isint:
            nv = round(nv)
            if nv == v: nv = v + (1 if f > 1 else -1)
            nv = type(v)(nv)
        try:
            tr = fd.run({k: nv}); st = E.stats(tr)
            st["same_as_base"] = (tr == base)
        except Exception as ex:
            st = {"error": f"{type(ex).__name__}: {ex}"[:200]}
        st["value"] = nv; row[tag] = st
    res["params"][k] = row
    print(f"  {k}={v}: lo {row['lo'].get('value')} net {row['lo'].get('net')} | hi {row['hi'].get('value')} net {row['hi'].get('net')}", flush=True)
(E.OUT / f"sens_{name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("done", name, len(res["params"]), "params", flush=True)
