"""L3 V1.1.0 MC report check (2026-11-22).

Usage:
  python scripts/research/l3_v110_check_20261122/l3_v110_check.py <V1.1.0 report> [<portfolio report>]

Reports are MC Excel exports (xlsx content, may be named .xls; copied to a temp .xlsx before reading).
Checks:
  1. report parameters (MC "策略參數" tuple) == .pla input defaults, in order
  2. trades up to 2026-09-24 == baseline L3_182 (v18.2 = v18.4): 522 trades, net 3,352,800
     (L3_182 file is not in the repo; numbers from docs/ops/L3_v18.2_verification_20260929.md)
  3. max strategy drawdown == -631,200 (L3_182)
  4. optional: every CL_ trade in the portfolio report has the same entry/exit date, price, exit name
Exit code 0 = all PASS.
"""
import importlib.util, pathlib, re, shutil, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
PLA = ROOT / "strategies" / "live" / "L3_ConsolidationLong" / "L3_ConsolidationLong.pla"
BASE_N, BASE_NET, BASE_DD, CUT = 522, 3352800, -631200, "2026-09-25"

_s = importlib.util.spec_from_file_location("mc_report", ROOT / "tools" / "mc_report.py")
mc = importlib.util.module_from_spec(_s)
_s.loader.exec_module(mc)


def as_xlsx(p):
    d = pathlib.Path(tempfile.mkdtemp())
    q = d / "r.xlsx"
    shutil.copyfile(p, q)
    return q


def num(s):
    s = str(s).strip().lower()
    try:
        return float(s)
    except ValueError:
        return s


def pla_inputs():
    src = re.sub(r"\{.*?\}", "", PLA.read_text(encoding="ascii"), flags=re.S)
    body = re.search(r"inputs:(.*?);", src, flags=re.S).group(1)
    return re.findall(r"(\w+)\(([^)]*)\)", body)


def portfolio_cl(path):
    import openpyxl
    ws = openpyxl.load_workbook(as_xlsx(path), read_only=True).worksheets[1]
    rows = list(ws.iter_rows(values_only=True))
    out = []
    for i, r in enumerate(rows):
        if isinstance(r[4], str) and r[4].startswith("CL_") and str(r[3]).startswith("進入"):
            x = rows[i + 1]
            out.append((r[5].date().isoformat(), r[7], x[5].date().isoformat(), x[7], x[4]))
    return out


def main(rep, pf=None):
    r = mc.read(as_xlsx(rep))
    fails = []
    # 1 parameters
    vals = [v.strip() for v in str(r["settings"].get("策略參數", "")).strip("()").split(",")]
    ins = pla_inputs()
    bad = [(n, d, v) for (n, d), v in zip(ins, vals) if num(d) != num(v)]
    print(f"[{'PASS' if len(ins) == len(vals) and not bad else 'FAIL'}] params: file {len(ins)} / report {len(vals)}, mismatch {bad}")
    if len(ins) != len(vals) or bad: fails.append("params")
    print(f"      strategy name {r['settings'].get('策略名稱')}, range {r['settings'].get('開始日期')} ~ {r['settings'].get('結束日期')}")
    print(f"      slippage {r['settings'].get('滑價')}, commission {r['settings'].get('佣金')}, detail {r['settings'].get('細部資料')}")
    # 2 baseline part
    t = r["trades"]
    pre = [x for x in t if x[0] < CUT]
    n, net = len(pre), sum(x[5] for x in pre)
    ok = (n, net) == (BASE_N, BASE_NET)
    print(f"[{'PASS' if ok else 'FAIL'}] trades to 2026-09-24: {n} / {net:,} (baseline {BASE_N} / {BASE_NET:,})")
    if not ok: fails.append("baseline")
    # 3 drawdown
    dd = r["summary"]["最大策略虧損"]
    print(f"[{'PASS' if dd == BASE_DD else 'FAIL'}] max strategy drawdown {dd:,} (baseline {BASE_DD:,})")
    if dd != BASE_DD: fails.append("dd")
    # summary + new trades
    s = r["summary"]
    print(f"      whole report: {len(t)} trades, net {s['淨利']:,}, PF {s['獲利因子']:.3f}")
    post = [x for x in t if x[0] >= CUT]
    for x in post:
        print(f"      new trade: in {x[0][:10]} @{x[1]}  out {x[2][:10]} @{x[3]}  {x[4]}  {x[5]:,}")
    print(f"      new trades total {sum(x[5] for x in post):,}")
    # 4 portfolio
    if pf:
        p = portfolio_cl(pf)
        mine = {(a[:10], b, c[:10], d, e) for a, b, c, d, e, _ in t}
        miss = [k for k in p if k not in mine]
        extra = [k for k in mine if p and k[0] >= p[0][0] and k not in set(p)]
        ok = not miss and not extra
        print(f"[{'PASS' if ok else 'FAIL'}] portfolio report CL_ trades {len(p)}: missing {len(miss)}, extra {len(extra)}")
        if not ok: fails.append("portfolio")
    print("ALL PASS" if not fails else f"FAIL: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
