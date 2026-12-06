"""S3_S v0.2.1 檢查（2026-12-04）。v0.2.1 ＝ v0.2.0 ＋ L1–L6 已上的 2027 行事曆。

靜態（不帶參數）：
  1. .pla ＝ .txt；全 ASCII；全 CRLF
  2. 去掉註解後，v0.2.1 和 v0.2.0 逐詞相同，只多三處：Registry_Valid_Until 預設 1271231、
     Holiday_Tail[64]–[74] 11 筆、第三個週三判定後的結算順延 2 行
  3. 74 筆假日表 ＝ Python txfcore/tradecal/registry.py（已對期交所 116 年曆）＝ L1、L6 上架檔
  4. 結算順延 ＝ L6 上架檔 ＝ Python settlement.py 的 SETTLE_SKIP／SETTLE_ADD
  5. input 33 個，只有 Registry_Valid_Until 改；委託名稱、載入名不變
MC（再帶 v0.2.1 的 MC 報表 .xls）：
  6. 報表參數 ＝ v0.2.1 預設值（33 個）
  7. 和 v0.1.0 報表 MC_S3S_scan1_55_20261121.xls 在其期間（到最後一筆出場）逐筆相同；之後的交易另列

Usage:
  python -I -X utf8 scripts/research/s3s_rerun_20261120/s3s_v021_check.py [<v0.2.1 MC 報表.xls>]
"""
import re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "s16_v1260_port"))
sys.path.insert(0, str(ROOT))
from extract_mc_trades import load, fix, trades  # noqa: E402
from txfcore.tradecal.registry import HOLIDAY_TAIL, REGISTRY_VALID_UNTIL  # noqa: E402
from txfcore.tradecal.settlement import SETTLE_SKIP, SETTLE_ADD  # noqa: E402

S3 = ROOT / "strategies/research/S03_VolSqueezeShort"
V20 = S3 / "S3_S_v0.2.0/S3_S_VolSqueezeShort_v0.2.0.pla"
V21 = S3 / "S3_S_v0.2.1/S3_S_VolSqueezeShort_v0.2.1.pla"
L1 = ROOT / "strategies/live/L1_TrendLong/L1_TrendLong.pla"
L6 = ROOT / "strategies/live/L6_MACrossShort/L6_MACrossShort.pla"
REP10 = ROOT / "docs/ops/S3S_rerun_20261120/MC_S3S_scan1_55_20261121.xls"

ok = True
def chk(lab, c):
    global ok
    ok &= bool(c); print(f"[{'PASS' if c else 'FAIL'}] {lab}")

def nocom(s): return re.sub(r"\{[^}]*\}", " ", s)
def tok(s): return re.findall(r'"[^"]*"|\w+|[^\s\w]', nocom(s))
def find_all(seq, sub): return [i for i in range(len(seq) - len(sub) + 1) if seq[i:i + len(sub)] == sub]
def table(s):
    d = {int(i): int(v) for i, v in re.findall(r"Holiday_Tail\[(\d+)\]\s*=\s*(\d+)\s*;", nocom(s))}
    return [d[i] for i in sorted(d)] if sorted(d) == list(range(1, len(d) + 1)) else None
def settle(s):
    return [(int(d), v) for d, v in re.findall(r"if\s+Date\s*=\s*(\d+)\s+then\s+v_Settlement_Day\s*=\s*(True|False)\s*;", nocom(s))]
def inputs_of(txt):
    blk = nocom(txt[txt.index("\ninputs:"):])
    blk = blk[:blk.index(";")]
    return re.findall(r"(\w+)\s*\(\s*([^()]+?)\s*\)", blk)
def report_vec(path):
    for ws in load(path).worksheets:
        for r in ws.iter_rows(values_only=True):
            for c in r:
                c = fix(c)
                if isinstance(c, str) and c.startswith("(") and c.count(",") > 30:
                    return [x.strip() for x in c.strip("()").split(",")]
def same(a, b):
    try: return float(a) == float(b)
    except ValueError: return a.lower() == b.lower()

# 1. 檔案格式
b21 = V21.read_bytes()
chk(".pla ＝ .txt（逐位元組）", b21 == V21.with_suffix(".txt").read_bytes())
chk("全 ASCII", all(x < 128 for x in b21))
chk("全 CRLF（沒有單獨 LF）", b21.count(b"\n") == b21.count(b"\r\n"))
N, O = b21.decode("ascii"), V20.read_text("ascii")
chk("沒有 // 註解（去註解只需處理大括號）", "//" not in N and "//" not in O)

# 2. 和 v0.2.0 只差三處（去註解、逐詞）
rows27 = list(HOLIDAY_TAIL[63:])
chk(f"Python 假日表 2027 有 {len(rows27)} 筆（[64]–[74]）", len(rows27) == 11 and all(1270102 <= d <= 1271231 for d in rows27))
exp, T1 = tok(O), tok(N)
edits = [
    (tok("Registry_Valid_Until ( 1270101 )"), tok("Registry_Valid_Until ( 1271231 )"), "replace"),
    (tok("Holiday_Tail[63] = 1270101;"),
     tok("".join(f"Holiday_Tail[{k}] = {d};" for k, d in zip(range(64, 75), rows27))), "after"),
    (tok("v_Settlement_Day = ( DayOfWeek( Date ) = 3 ) and ( DayOfMonth( Date ) >= 15 ) and ( DayOfMonth( Date ) <= 21 );"),
     tok("if Date = 1270915 then v_Settlement_Day = False; if Date = 1270916 then v_Settlement_Day = True;"), "after"),
]
for sub, ins, how in edits:
    hits = find_all(exp, sub)
    chk(f"v0.2.0 裡定位點唯一：{' '.join(sub)[:50]}", len(hits) == 1)
    if len(hits) != 1: continue
    i = hits[0]
    if how == "replace": exp[i:i + len(sub)] = ins
    else: exp[i + len(sub):i + len(sub)] = ins
chk(f"去掉註解後 v0.2.1（{len(T1)} 詞）＝ v0.2.0（{len(tok(O))} 詞）＋ 只有這三處", exp == T1)

# 3. 假日表三方一致
t21, tl1, tl6 = table(N), table(L1.read_text("ascii")), table(L6.read_text("ascii"))
chk(f"v0.2.1 假日表 {len(t21 or [])} 筆 ＝ Python registry.py {len(HOLIDAY_TAIL)} 筆", t21 == list(HOLIDAY_TAIL))
chk("＝ L1 上架檔", t21 == tl1)
chk("＝ L6 上架檔", t21 == tl6)
arr = re.search(r"Holiday_Tail\[(\d+)\]\s*\(\s*0\s*\)", N)
loop = re.search(r"for\s+hidx\s*=\s*1\s+to\s+(\d+)", N)
chk("陣列大小與迴圈上限 ≥ 74", arr and loop and int(arr.group(1)) >= 74 and int(loop.group(1)) >= 74)

# 4. 結算順延
s21 = settle(N)
chk(f"結算順延 {s21}", s21 == [(1270915, "False"), (1270916, "True")])
chk("＝ L6 上架檔", s21 == settle(L6.read_text("ascii")))
chk("＝ Python settlement.py（SETTLE_SKIP、SETTLE_ADD）", [d for d, v in s21 if v == "False"] == list(SETTLE_SKIP)
    and [d for d, v in s21 if v == "True"] == list(SETTLE_ADD))

# 5. input、委託名稱、載入名
ni, oi = inputs_of(N), inputs_of(O)
diff_in = [(k, v0, v1) for (k, v0), (k1, v1) in zip(oi, ni) if k != k1 or not same(v0, v1)]
chk(f"input {len(ni)} 個，只有 Registry_Valid_Until {diff_in[0][1] if diff_in else '?'} → {diff_in[0][2] if diff_in else '?'}",
    len(ni) == len(oi) == 33 and diff_in == [("Registry_Valid_Until", "1270101", str(REGISTRY_VALID_UNTIL))])
lab = lambda t: set(re.findall(r'\(\s*"(S[EX]_VS_\w+)"\s*\)', t))
chk(f"委託名稱 {len(lab(N))} 個，和 v0.2.0 相同", lab(N) == lab(O) and len(lab(N)) == 12)
chk("載入名不變 STRATEGY_GEN_S3_VolSqueezeShort", "MC Load Name: STRATEGY_GEN_S3_VolSqueezeShort" in N)

# 6–7. MC 報表
if len(sys.argv) > 1:
    rep = sys.argv[1]
    vec = report_vec(rep)
    chk(f"報表參數 {len(vec or [])} 個 ＝ v0.2.1 input {len(ni)} 個", vec is not None and len(vec) == len(ni))
    if vec:
        bad = [(k, v, x) for (k, v), x in zip(ni, vec) if not same(v, x)]
        chk("報表參數值 ＝ v0.2.1 預設值（輸入全用預設）", not bad)
        if bad: print("  不同（名稱、預設、報表）：", bad)
    A, B = trades(load(str(REP10))), trades(load(rep))
    cut = max(t["exit_dt"] for t in A)
    Bc = [t for t in B if t["entry_dt"] <= cut]
    extra = [t for t in B if t["entry_dt"] > cut]
    key = lambda t: {k: v for k, v in t.items() if k != "no"}
    diff = [i + 1 for i, (x, y) in enumerate(zip(A, Bc)) if key(x) != key(y)]
    na, nb = sum(float(t["net_ntd"]) for t in A), sum(float(t["net_ntd"]) for t in Bc)
    print(f"v0.1.0：{len(A)} 筆、淨利 {na:,.0f}；v0.2.1（到 {cut}）：{len(Bc)} 筆、淨利 {nb:,.0f}")
    chk("MC 逐筆相同（進出時間、價格、委託名稱、口數、損益）", len(A) == len(Bc) and not diff)
    if diff: print("  不同的筆：", diff[:20])
    if extra:
        print(f"  {cut} 之後 v0.2.1 另有 {len(extra)} 筆（v0.1.0 報表沒有這段，不列入比對）：")
        for t in extra:
            print("   ", t["entry_dt"], t["entry_px"], t["exit_dt"], t["exit_label"], t["exit_px"], t["net_ntd"])
print("全部通過" if ok else "有失敗")
sys.exit(0 if ok else 1)
