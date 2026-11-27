"""L4 V1.1.0 MC report vs T8 baseline (tests/fixtures/mc_L4_T8_trades.csv), row by row.

Usage: python -I scripts/research/l4_v110_check_20261122/check_l4_v110.py <MC report .xls/.xlsx> <T8 csv>
Criteria (written before reading the report): docs/ops/L4_v110_mc_check_20261122/L4_v110_mc_check_20261122.md sec. 1
Exit 0 = every T8 row found identical and no extra rows inside the T8 window; 1 = otherwise.
"""
import csv, datetime as dt, shutil, sys, tempfile, collections
import openpyxl

sys.stdout.reconfigure(encoding="utf-8")


def read_report(path):
    tmp = tempfile.mkdtemp()
    wb = openpyxl.load_workbook(shutil.copy(path, tmp + "/r.xlsx"), read_only=True, data_only=True)
    rows = list(wb["交易明細"].iter_rows(values_only=True))[3:]
    summ = {r[0]: r[1] for r in wb["策略分析"].iter_rows(values_only=True) if r and r[0]}
    out, cur = [], None
    for r in rows:
        kind = str(r[2] or "")
        if "進入" in kind:
            cur = dict(entry_dt=dt.datetime.combine(r[4].date(), r[5]), entry_label=r[3], entry_px=r[6],
                       qty=r[7], net=r[8])
        elif "離開" in kind and cur:
            cur.update(exit_dt=dt.datetime.combine(r[4].date(), r[5]), exit_label=r[3], exit_px=r[6])
            out.append(cur); cur = None
    return out, summ


def read_t8(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.append(dict(entry_dt=dt.datetime.strptime(r["entry_dt"], "%Y-%m-%d %H:%M"), entry_label=r["entry_label"],
                            entry_px=float(r["entry_px"]), exit_dt=dt.datetime.strptime(r["exit_dt"], "%Y-%m-%d %H:%M"),
                            exit_label=r["exit_label"], exit_px=float(r["exit_px"]), qty=int(r["qty"]), net=float(r["net_ntd"])))
    return out


KEYS = ("entry_dt", "entry_label", "entry_px", "exit_dt", "exit_label", "exit_px", "qty", "net")


def key(t):
    return tuple(float(t[k]) if k in ("entry_px", "exit_px", "net") else t[k] for k in KEYS)


def main(rep_path, t8_path):
    rep, summ = read_report(rep_path)
    t8 = read_t8(t8_path)
    lo, hi = t8[0]["entry_dt"], t8[-1]["exit_dt"]
    inwin = [t for t in rep if lo <= t["entry_dt"] and t["exit_dt"] <= hi]
    before = [t for t in rep if t["entry_dt"] < lo]
    after = [t for t in rep if t["exit_dt"] > hi]
    a, b = collections.Counter(map(key, t8)), collections.Counter(map(key, inwin))
    missing, extra = a - b, b - a
    print(f"report: {len(rep)} rows, net {summ.get('淨利')}, max strategy DD {summ.get('最大策略虧損')}, PF {summ.get('獲利因子')}")
    print(f"T8: {len(t8)} rows {lo} -> {hi}, net {sum(t['net'] for t in t8):,.0f}")
    print(f"report rows inside T8 window: {len(inwin)}, net {sum(t['net'] for t in inwin):,.0f}")
    print(f"report rows before T8 start ({lo.date()}): {len(before)}, net {sum(t['net'] for t in before):,.0f}")
    print(f"report rows after T8 end: {len(after)}, net {sum(t['net'] for t in after):,.0f}")
    for t in after:
        print("   ", t["entry_dt"], t["entry_px"], "->", t["exit_dt"], t["exit_label"], t["exit_px"], "qty", t["qty"], "net", t["net"])
    for k in missing: print("  MISSING (in T8, not in report):", k)
    for k in extra: print("  EXTRA (in report window, not in T8):", k)
    ok = not missing and not extra
    print("[PASS] all 135 T8 rows identical, no extra rows in window" if ok else "[FAIL]")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
