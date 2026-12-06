"""S3_S v0.2.0 精簡版靜態檢查（標準：docs/ops/S3S_rerun_20261120/S3S_v020_clean_criteria_20261123.md 第 1 條）。
Usage:
  靜態： python -I -X utf8 scripts/research/s3s_rerun_20261120/s3s_v020_check.py <v0.2.0.pla> <v0.1.0.pla> <v0.1.0 MC 報表.xls>
  MC 逐筆（第 3 條）：再加 <v0.2.0 MC 報表.xls>
檢查：ASCII、CRLF；v0.2.0 留下的 input 預設值 ＝ v0.1.0 報表同名參數；刪掉的 input 在報表裡等於寫死的值；
委託名稱只少 SX_VS_SL_Confirmed；載入名不變；（有第 4 個參數時）兩份報表在 v0.1.0 報表期間逐筆相同，之後的交易另列。
"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, fix, trades  # noqa: E402

ok = True
def chk(lab, c):
    global ok
    ok &= bool(c); print(f"[{'PASS' if c else 'FAIL'}] {lab}")

def inputs_of(txt):
    blk = txt[txt.index("\ninputs:"):]
    blk = re.sub(r"\{[^}]*\}", "", blk)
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

new, old, rep = sys.argv[1:4]
b = Path(new).read_bytes()
chk("ASCII 100%", all(x < 128 for x in b))
chk("全部 CRLF（沒有單獨 LF）", b.count(b"\n") == b.count(b"\r\n"))
N, O = b.decode("ascii"), Path(old).read_text("ascii")
ni, oi = inputs_of(N), inputs_of(O)
vec = report_vec(rep)
chk(f"v0.1.0 inputs {len(oi)} 個 ＝ 報表參數 {len(vec)} 個", len(oi) == len(vec))
mc = {k: v for (k, _), v in zip(oi, vec)}
bad = [(k, v, mc.get(k)) for k, v in ni if k not in mc or not same(v, mc[k])]
chk(f"v0.2.0 留下 {len(ni)} 個 input，預設值逐個 ＝ v0.1.0 MC 報表", not bad)
if bad: print("  不同：", bad)
FIXED = {"Cooldown_Days": None, "Use_Cooldown": "False", "Use_Regime_Filter": "True",
         "Regime_BlockRange": "True", "Regime_BlockWeakBull": "True", "UseMidExit": "True",
         "NightSL_Widen_On": "False", "NightSL_Mult": None, "NightSL_Start_Time": None, "NightSL_End_Time": None,
         "ConfirmSL_On": "False", "ConfirmSL_Bars": None, "BWRank_EqualGuard_On": "True", "BWRank_MinFilled": "5",
         "MidExit_ConfirmBars": "1", "MidExit_PeakMinATR": "0", "SP_Peak_Min_Pts": "0",
         "SP_Night_VolConfirm_On": "False", "SP_Night_VolAvgLen": None}
gone = sorted(set(mc) - {k for k, _ in ni})
chk(f"刪掉的 input 正好是預定的 {len(FIXED)} 個", gone == sorted(FIXED))
badf = [(k, mc[k], v) for k, v in FIXED.items() if v is not None and not same(mc[k], v)]
chk("刪掉的 input 在 MC 報表的值 ＝ v0.2.0 寫死的行為（None＝只在關掉的功能裡用到）", not badf)
if badf: print("  不同：", badf)
lab = lambda t: set(re.findall(r'\(\s*"(S[EX]_VS_\w+)"\s*\)', t))
chk("委託名稱只少 SX_VS_SL_Confirmed", lab(O) - lab(N) == {"SX_VS_SL_Confirmed"} and not lab(N) - lab(O))
chk("載入名不變 STRATEGY_GEN_S3_VolSqueezeShort", "MC Load Name: STRATEGY_GEN_S3_VolSqueezeShort" in N)
if len(sys.argv) > 4:
    A, B = trades(load(rep)), trades(load(sys.argv[4]))
    # v0.2.0 報表可能跑到更新的日期：只比 v0.1.0 報表涵蓋的期間（最後一筆出場為止），之後的交易另外列出
    cut = max(t["exit_dt"] for t in A)
    Bc = [t for t in B if t["entry_dt"] <= cut]
    extra = [t for t in B if t["entry_dt"] > cut]
    key = lambda t: {k: v for k, v in t.items() if k != "no"}
    diff = [i + 1 for i, (x, y) in enumerate(zip(A, Bc)) if key(x) != key(y)]
    na, nb = sum(float(t["net_ntd"]) for t in A), sum(float(t["net_ntd"]) for t in Bc)
    print(f"v0.1.0：{len(A)} 筆、淨利 {na:,.0f}；v0.2.0（到 {cut}）：{len(Bc)} 筆、淨利 {nb:,.0f}")
    chk(f"MC 逐筆相同（進出時間、價格、委託名稱、口數、損益）", len(A) == len(Bc) and not diff)
    if diff: print("  不同的筆：", diff[:20])
    if extra:
        print(f"  {cut} 之後 v0.2.0 另有 {len(extra)} 筆（v0.1.0 報表沒有這段，不列入比對）：")
        for t in extra: print("   ", t["entry_dt"], t["entry_px"], t["exit_dt"], t["exit_label"], t["exit_px"], t["net_ntd"])
print("全部通過" if ok else "有失敗")
sys.exit(0 if ok else 1)
