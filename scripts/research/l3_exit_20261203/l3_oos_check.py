"""E0／W70／NB 在 2026-09-24 之後（專案樣本外起點）的逐筆與合計。只讀，不改任何策略檔。
Usage: python -I scripts/research/l3_exit_20261203/l3_oos_check.py
輸出：out/l3_oos_check_output.txt
"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import l3_noreentry_candidates as N  # noqa: E402

OOS = "2026-09-24"
sys.stdout.reconfigure(encoding="utf-8")
log = []
def P(s=""):
    print(s); log.append(s)
rows = {}
for name in ("E0", "W70", "NB"):
    r, _ = N.evaluate(name)
    rows[name] = [x for x in r if x[0] >= OOS]
    P(f"{name:4s} {OOS} 起：{len(rows[name])} 筆，合計 {sum(x[7] for x in rows[name]):+,.0f}，最後出場 {max(x[3] for x in rows[name])}")
P(f"\nNB 和 W70 樣本外逐筆相同：{rows['NB'] == rows['W70']}")
for name in ("E0", "W70"):
    P(f"\n{name} 逐筆")
    for x in rows[name]:
        P(f"  {x[0]} {x[2]:.0f} → {x[4]} {x[3]} {x[5]:.0f} {x[7]:+,.0f}")
(HERE / "out/l3_oos_check_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
