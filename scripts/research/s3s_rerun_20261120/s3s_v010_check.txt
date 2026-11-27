"""S3_S v0.1.0 換版前檢查：ASCII、CRLF、和 v1.9.7 的差異行（只准 3 個預設值）、inputs 預設值 ＝ MC 報表參數。
Usage: python -I -X utf8 scripts/research/s3s_rerun_20261120/s3s_v010_check.py <新.pla> <v1.9.7.pla> <MC 報表.xls>
"""
import difflib, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, fix  # noqa: E402

new, old, rep = sys.argv[1:4]
b = Path(new).read_bytes()
ok = True
def chk(lab, c):
    global ok
    ok &= bool(c); print(f"[{'PASS' if c else 'FAIL'}] {lab}")
chk("ASCII 100%", all(x < 128 for x in b))
chk("全部 CRLF（沒有單獨 LF）", b.count(b"\n") == b.count(b"\r\n"))
A = Path(old).read_text("ascii").splitlines(); B = b.decode("ascii").splitlines()
d = [l for l in difflib.unified_diff(A, B, lineterm="", n=0) if l[:1] in "+-" and not l.startswith(("+++", "---"))]
code = [l for l in d if not re.match(r"^[+-]\s{2}(Version|Prev Version|\s{14})", l) and "v0.1.0 (2026-11-21): BWPctile" not in l]
print("差異（檔頭說明除外）：", *code, sep="\n  ")
chk("程式差異只有 3 個預設值（BWPctile、Regime_FastMA、Regime_SlowMA）", sorted(code) == sorted([
    "-    BWPctile                  ( 40    ),",
    "+    BWPctile                  ( 55    ),   { v0.1.0: 40 -> 55 (MC scan 2026-11-21, plateau center). }",
    "-    Regime_FastMA             ( 15    ),",
    "-    Regime_SlowMA             ( 40    ),",
    "+    Regime_FastMA             ( 60    ),   { v0.1.0: default synced to MC chart value (was 15). }",
    "+    Regime_SlowMA             ( 160   ),   { v0.1.0: default synced to MC chart value (was 40). }"]))
txt = b.decode("ascii")
blk = txt[txt.index("\ninputs:"):]
blk = blk[:blk.index(";")]
blk = re.sub(r"\{[^}]*\}", "", blk)
dflt = [v.strip() for v in re.findall(r"\w+\s*\(\s*([^()]+?)\s*\)", blk)]
wb = load(rep)
vec = None
for ws in wb.worksheets:
    for r in ws.iter_rows(values_only=True):
        for c in r:
            c = fix(c)
            if isinstance(c, str) and c.startswith("(") and c.count(",") > 40:
                vec = [x.strip() for x in c.strip("()").split(",")]
    if vec: break
def same(a, b):
    try: return float(a) == float(b)
    except ValueError: return a.lower() == b.lower()
print(f"inputs 個數 {len(dflt)}；報表參數個數 {len(vec) if vec else '找不到'}")
bad = [(i + 1, a, x) for i, (a, x) in enumerate(zip(dflt, vec or [])) if not same(a, x)]
chk("inputs 預設值 ＝ MC 報表參數（逐個）", vec and len(dflt) == len(vec) and not bad)
if bad: print("  不同：", bad)
chk("載入名不變 STRATEGY_GEN_S3_VolSqueezeShort", "MC Load Name: STRATEGY_GEN_S3_VolSqueezeShort" in txt)
print("全部通過" if ok else "有失敗")
sys.exit(0 if ok else 1)
