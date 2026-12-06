"""產生 S3_S v0.2.1 ＝ v0.2.0 ＋ L1–L6 已上的同一份 2027 行事曆（2026-12-04）。

只改三處（和 L1–L5 V1.1.0、L6 的 2027 改法相同）：
  1. Holiday_Tail[64]–[74] 加 11 筆 2027 假日尾盤（期交所 116 年曆，台期交字第1150003597號）
  2. Registry_Valid_Until 預設 1270101 → 1271231
  3. 第三個週三判定後加結算順延兩行（2027-09-15 休市 → 9/16 結算；docs/decisions/settle_table_20261120.md）
另改檔頭版本說明。原檔 v0.2.0 不動，結果另存 S3_S_v0.2.1/（.pla 與內容相同的 .txt，全 ASCII、CRLF）。

Usage: python -I -X utf8 scripts/research/s3s_rerun_20261120/s3s_v021_build.py
檢查另跑 s3s_v021_check.py。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "strategies/research/S03_VolSqueezeShort/S3_S_v0.2.0/S3_S_VolSqueezeShort_v0.2.0.pla"
DST = ROOT / "strategies/research/S03_VolSqueezeShort/S3_S_v0.2.1"

ROWS_2027 = [1270202, 1270227, 1270403, 1270430, 1270609, 1270915,
             1270928, 1271009, 1271023, 1271224, 1271231]

OLD_HEAD = """\
  Version     : v0.2.0 (2026-11-23 cleanup; renamed 2026-11-26 from V1.0.0 per Willy
                rule "no real money yet -> V0.x.x")
                = v0.1.0 settled parameters and code only. Trades identical to v0.1.0.
"""
NEW_HEAD = """\
  Version     : v0.2.1 (2026-12-04) = v0.2.0 + the 2027 calendar already in L1-L6:
                Holiday_Tail[64]-[74] (TAIFEX 116-yr calendar, letter 1150003597),
                Registry_Valid_Until 1271231, settlement 2027-09-15 -> 2027-09-16.
                No other change; no bar before 2027 is affected.
                Chart input after the switch: Registry_Valid_Until = 1271231.
  v0.2.0      : 2026-11-23 cleanup (renamed 2026-11-26 from V1.0.0 per Willy
                rule "no real money yet -> V0.x.x")
                = v0.1.0 settled parameters and code only. Trades identical to v0.1.0.
"""
OLD_EVID = "102 trades / Net 4,137,600. v0.2.0 must reproduce it trade by trade.\n"
NEW_EVID = "102 trades / Net 4,137,600. v0.2.1 must reproduce it trade by trade.\n"
OLD_PREV = "  Prev Version: v0.1.0 = v1.9.7 SLcap + BWPctile 55 (2026-11-21).\n"
NEW_PREV = "  Prev Version: v0.2.0 (2026-11-23); v0.1.0 = v1.9.7 SLcap + BWPctile 55 (2026-11-21).\n"

OLD_REG = "    Registry_Valid_Until      ( 1270101 ), { holiday table valid until (MC date) }\n"
NEW_REG = "    Registry_Valid_Until      ( 1271231 ), { holiday table valid until (MC date) }\n"

OLD_TAIL = """\
    Holiday_Tail[63] = 1270101;

    { 2027 onward: rebuild from TAIFEX 116-yr calendar and extend Registry_Valid_Until }
end;
"""
NEW_TAIL = ("    Holiday_Tail[63] = 1270101;\n\n"
            "    { --- 2027 (TAIFEX official 116-yr calendar, letter 1150003597) --- }\n"
            + "".join(f"    Holiday_Tail[{i}] = {d};\n" for i, d in enumerate(ROWS_2027, start=64))
            + "\n    { 2028 onward: rebuild from TAIFEX 117-yr calendar and extend Registry_Valid_Until }\n"
            "end;\n")

OLD_SETTLE = """\
{ Monthly settlement day = 3rd Wednesday }
v_Settlement_Day = ( DayOfWeek( Date ) = 3 ) and
                   ( DayOfMonth( Date ) >= 15 ) and
                   ( DayOfMonth( Date ) <= 21 );
"""
NEW_SETTLE = """\
{ Monthly settlement day = 3rd Wednesday; deferral table for a closed 3rd Wed (2027 only) }
v_Settlement_Day = ( DayOfWeek( Date ) = 3 ) and
                   ( DayOfMonth( Date ) >= 15 ) and
                   ( DayOfMonth( Date ) <= 21 );
if Date = 1270915 then v_Settlement_Day = False;  { Settle_Skip 2027-09-15 closed }
if Date = 1270916 then v_Settlement_Day = True;   { Settle_Add  2027-09-16 deferred }
"""

raw = SRC.read_bytes()
assert all(b < 128 for b in raw) and raw.count(b"\n") == raw.count(b"\r\n"), "v0.2.0 應為 ASCII＋CRLF"
txt = raw.decode("ascii").replace("\r\n", "\n")
for old, new in [(OLD_HEAD, NEW_HEAD), (OLD_EVID, NEW_EVID), (OLD_PREV, NEW_PREV),
                 (OLD_REG, NEW_REG), (OLD_TAIL, NEW_TAIL), (OLD_SETTLE, NEW_SETTLE)]:
    assert txt.count(old) == 1, f"找不到或不唯一：{old[:60]!r}"
    txt = txt.replace(old, new)

out = txt.replace("\n", "\r\n").encode("ascii")
DST.mkdir(exist_ok=True)
for ext in (".pla", ".txt"):
    (DST / f"S3_S_VolSqueezeShort_v0.2.1{ext}").write_bytes(out)
n_new, n_old = out.count(b"\r\n"), raw.count(b"\r\n")
print(f"寫出 {DST.relative_to(ROOT)}：.pla ＝ .txt，{n_new} 行（v0.2.0 {n_old} 行）")
