"""基準逐筆交易＋自我檢查（MC 起算日～2026-11-21 05:00 要和 MC 答案卷筆數、淨利相同）。
Usage: python -X utf8 scripts/research/tearsheet_20261126/run_base.py L2 [L3 ...]
"""
import json, sys, time
import ts_engine as E

for name in sys.argv[1:]:
    t0 = time.time(); fd = E.Feed(name); t1 = time.time()
    tr = fd.run(); t2 = time.time()
    E.save(name, tr)
    mc = E.mc_fixture(name)
    seg = [t for t in tr if t[0] >= mc[0]["entry_dt"] and t[3] <= E.MC_END]
    ok = len(seg) == len(mc) and round(sum(t[7] for t in seg)) == round(sum(float(m["net_ntd"]) for m in mc))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: python {len(seg)} / {round(sum(t[7] for t in seg))}  mc {len(mc)} / {round(sum(float(m['net_ntd']) for m in mc))}"
          f"  | all {E.stats(tr)}  first {tr[0][0]} last {tr[-1][0]}  feed {t1-t0:.0f}s run {t2-t1:.0f}s")
    print("   params:", json.dumps(fd.defaults(), ensure_ascii=False, default=str))
