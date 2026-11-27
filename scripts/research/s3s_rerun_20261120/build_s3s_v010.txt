"""產生 S3_S v0.1.0（＝ v1.9.7 SLcap ＋ BWPctile 預設 55）。Willy 11/21「換，給換版文件」。
Usage: python -I scripts/research/s3s_rerun_20261120/build_s3s_v010.py
只改：檔頭版本說明、BWPctile 預設 40 -> 55、Regime_FastMA／SlowMA 預設 15／40 -> 60／160（MC 圖上自 7 月起的實際值，所有報表都是），inputs 區註解；檔頭註明 MC 圖上 Data3 是 240 分 K。
輸出 ASCII＋CRLF，附 .txt。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "strategies/research/S03_VolSqueezeShort/S3_S_v1.9.7_SLcap/S3_S_VolSqueezeShort_v1.9.7_SLcap.pla"
OUT = ROOT / "strategies/research/S03_VolSqueezeShort/S3_S_v0.1.0/S3_S_VolSqueezeShort_v0.1.0.pla"

s = SRC.read_bytes().decode("ascii").replace("\r\n", "\n")
rep = [
    ("  Version     : v1.9.7-RESEARCH-SLCAP (2026-11-21, research only, NOT deployed)\n"
     "                = v1.9.6-OPT-PROD + SL_Pct cap also applied to the in-position\n"
     "                  SX_VS_SL stop level (was engine-stop only = entry bar only).\n"
     "                SL_Pct default 1.5 (Willy 2026-11-21: send to MC). Set 0 = v1.9.6.\n"
     "  Prev Version: v1.9.6-OPT-PROD  (2026-07-06 PROMOTED to live_simulation, replaces v1.8.0-PROD)\n",
     "  Version     : v0.1.0 (2026-11-21, live_simulation; Willy 2026-11-21 ruling)\n"
     "                = v1.9.7 SLcap + BWPctile default 40 -> 55. No logic change.\n"
     "                Regime_FastMA / Regime_SlowMA defaults synced to the values set on the\n"
     "                  MC chart in every report since 2026-07-28: 15 / 40 -> 60 / 160.\n"
     "                MC chart Data3 = 240-minute bars (S3_S template workspace, checked\n"
     "                  2026-11-21), not Daily: 60 / 160 bars ~ 13 / 34 trading days.\n"
     "                v1.9.7 SLcap = v1.9.6-OPT-PROD + SL_Pct 1.5 cap also applied to the\n"
     "                  in-position SX_VS_SL stop level (was engine-stop only = entry bar only).\n"
     "                MC (2019-05 ~ 2026-11-20, 2 lots, slip 1000): 102 trades / Net 4,137,600.\n"
     "                Numbering: V0.x.x = not yet real-money tested (rule 2026-11-19).\n"
     "  Prev Version: v1.9.6-OPT-PROD  (2026-07-06 PROMOTED to live_simulation, replaces v1.8.0-PROD)\n"),
    ("    BWPctile                  ( 40    ),\n",
     "    BWPctile                  ( 55    ),   { v0.1.0: 40 -> 55 (MC scan 2026-11-21, plateau center). }\n"),
    ("    Regime_FastMA             ( 15    ),\n"
     "    Regime_SlowMA             ( 40    ),\n",
     "    Regime_FastMA             ( 60    ),   { v0.1.0: default synced to MC chart value (was 15). }\n"
     "    Regime_SlowMA             ( 160   ),   { v0.1.0: default synced to MC chart value (was 40). }\n"),
    ("    Config B (BWRank guard ON) + 5-param optimization. Net +770.8K / PF 1.823.\n",
     "    Config B (BWRank guard ON) + 5-param optimization. Net +770.8K / PF 1.823.\n"
     "  v0.1.0 (2026-11-21): BWPctile 40>55 (scan BWPctile 30-60 x BWLookback 80-140).\n"),
]
for a, b in rep:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
data = s.replace("\n", "\r\n").encode("ascii")
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_bytes(data)
OUT.with_suffix(".txt").write_bytes(data)
print(OUT, len(s.splitlines()), "lines")
