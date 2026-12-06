"""由 Hammer_Long_v0.0.11.txt 產生「預設值＝凍結值、註解精簡」的 MC 程式，並驗證邏輯一行都沒變。
原因：12/3 21:38 Willy 的 MC 報表是 16 組＝MC 參數回到程式預設值（等於 v0.0.9 支撐開）；
程式裡的預設值還是舊的，只要訊號重新加入或按預設，凍結的 10 個參數就會不見。
執行（在專案根目錄，約 1 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_frozen_build.py
預期最後一行：FROZEN_BUILD 完成：10 個預設值改成凍結值，程式本體逐字相同；自我檢查全部通過
輸出：scripts/research/rebound_20261127/Hammer_Long_v0.0.11_frozen.txt（ASCII、LF）
"""
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "Hammer_Long_v0.0.11.txt"
OUT = HERE / "Hammer_Long_v0.0.11_frozen.txt"
FROZEN = {"KeyMode": "0", "VolMode": "3", "VolLen": "10", "VolMult": "1.25", "FadeDropPct": "0.3",
          "WickMult": "1", "TrendLen": "40", "TrendShift": "7", "MinWickPct": "0.3", "MoveBar": "9999"}

HEADER = """{
    Hammer_Long v0.0.11 frozen (2026-12-03). Research only, not live.
    Same logic as v0.0.11. Input defaults = the 10 frozen values.
    Data1 = TXF1 1 min (orders). Data2 = TXF1 60 min (signals). Same session template.
    Max bars back = 100. Volume = Ticks. Data range from 2000/01/04.
}

Inputs:
    EntryQty(2), HalfQty(1),
    WaveLen(5), FadeDropPct(0.3),               { drop of the wave, pct }
    TrendLen(40), TrendShift(7), TrendMode(4),  { 4 = MA not rising, no bull order }
    AlignS(5), AlignM(10), AlignL(20),
    KeyMode(0), KeyLen(60), KeyBreakBars(3),    { 0 = support off }
    VolMode(3), VolLen(10), VolMult(1.25),      { 3 = same close time }
    CandleColor(0), WickMult(1), UpperMaxRatio(1), MinBody(1), MaxLowerWick(0),
    MinWickPct(0.3),                            { lower wick, pct of close }
    StopFrac(0.3333333), StopMode(0), LowBreakFrom(2),
    MoveBar(9999), MoveOffset(3),               { 9999 = moved stop off }
    MALen(5), TargetLen(5), EntryCheckSlip(5),
    TargetMode(1), TrailPricePct(0.5), TrailGivePct(40),
    FlatOn(true),
    DayFlatFrom(1340), DayFlatCheck(1344),
    NightFlatFrom(455), NightFlatCheck(459),
    SettleOn(true), SettleFlatFrom(1250), SettleFlatCheck(1300),
    MinHoldToFlat(60),
    DayEnd(1345), NightEnd(500),
    PrintAudit(true);

"""

src = SRC.read_text(encoding="ascii")
body = src[src.index("Variables:"):]
OUT.write_text(HEADER + body, encoding="ascii", newline="\n")
new = OUT.read_text(encoding="ascii")


def strip_comments(s):
    return re.sub(r"\{[^}]*\}", "", s)


def inputs(s):
    blk = strip_comments(s)
    blk = blk[blk.index("Inputs:") + 7:blk.index("Variables:")]
    return re.findall(r"(\w+)\(([^)]*)\)", blk)


old_in, new_in = inputs(src), inputs(new)
changed = {n: (o, v) for (n, o), (_, v) in zip(old_in, new_in) if o != v}
code_old = re.sub(r"\s+", "", strip_comments(src[src.index("Variables:"):]))
code_new = re.sub(r"\s+", "", strip_comments(new[new.index("Variables:"):]))
checks = {
    "輸入名稱與順序相同": [n for n, _ in old_in] == [n for n, _ in new_in],
    "只改了凍結的 10 個預設值": set(changed) == set(FROZEN) and all(changed[k][1] == v for k, v in FROZEN.items()),
    "Variables 以下的程式逐字相同（含註解）": src[src.index("Variables:"):] == new[new.index("Variables:"):],
    "Variables 以下去掉註解與空白後相同": code_old == code_new,
    "全部 ASCII": all(ord(c) < 128 for c in new),
}
for k, (o, v) in changed.items():
    print(f"  {k}: {o} -> {v}")
for k, v in checks.items():
    print(f"{'通過' if v else '失敗'}｜{k}")
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks.values()), "自我檢查失敗"
print(f"行數 {len(src.splitlines())} -> {len(new.splitlines())}；字元 {len(src)} -> {len(new)}")
print(f"FROZEN_BUILD 完成：{len(changed)} 個預設值改成凍結值，程式本體逐字相同；自我檢查全部通過")
