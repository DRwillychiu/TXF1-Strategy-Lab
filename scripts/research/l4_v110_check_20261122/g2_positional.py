"""G2 for MC reports whose 設定 sheet lists 策略參數 as one positional tuple (no per-input names).

Usage: python -I scripts/research/l4_v110_check_20261122/g2_positional.py <strategy.pla> <MC report .xls/.xlsx>
Compares the tuple, in order, with the .pla input defaults (tools/verify_settings.py pla_inputs/norm),
and prints 滑價 / 佣金 / 壓縮 / 細部資料 / 每點契約價值 / 開始-結束日期. Exit 0 = every input equal.
"""
import importlib.util, pathlib, shutil, sys, tempfile
import openpyxl

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parents[3]
_s = importlib.util.spec_from_file_location("vs", ROOT / "tools" / "verify_settings.py")
vs = importlib.util.module_from_spec(_s); _s.loader.exec_module(vs)


def main(pla, rep):
    tmp = tempfile.mkdtemp()
    wb = openpyxl.load_workbook(shutil.copy(rep, tmp + "/r.xlsx"), read_only=True, data_only=True)
    cfg = {r[0]: r[1] for r in wb["設定"].iter_rows(values_only=True) if r and r[0]}
    vals = [v.strip() for v in str(cfg["策略參數"]).strip("()").split(",")]
    inp = vs.pla_inputs(pathlib.Path(pla).read_text(encoding="ascii"))
    print(f"report strategy: {cfg.get('策略名稱')}   report params: {len(vals)}   .pla inputs: {len(inp)}")
    bad = 0 if len(vals) == len(inp) else 1
    for i, ((k, v), r) in enumerate(zip(inp.items(), vals), 1):
        same = vs.norm(v) == vs.norm(r)
        bad += not same
        print(f"  {i:2d} {k:22s} file={v:10s} report={r:10s} {'ok' if same else 'DIFF'}")
    for k in ("滑價", "佣金", "壓縮", "細部資料", "每點的契約價值", "原始資本", "開始日期", "結束日期"):
        print(f"  {k}: {cfg.get(k)}")
    print("[PASS] report inputs = .pla defaults" if not bad else f"[FAIL] {bad} difference(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
