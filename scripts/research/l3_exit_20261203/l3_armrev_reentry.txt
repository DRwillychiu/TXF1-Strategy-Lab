"""L3 V1.2.0（W70）反轉 K 出場之後的「二次進場」：有多少筆、賺賠多少。

二次進場 ＝ CL_ArmRev 出場後的下一筆進場，發生在 V1.1.0（E0）同一筆單原本出場之前
（也就是 V1.1.0 還抱著單、不可能再進場的期間）。
另列：W70 有、E0 沒有（同一進場時間）的全部單。
不改 txfcore/ tests/ strategies/ config/ 任何檔案。

Usage: python -I scripts/research/l3_exit_20261203/l3_armrev_reentry.py
輸出：out/l3_armrev_reentry_output.txt、out/l3_armrev_reentry.csv
"""
from __future__ import annotations

import collections
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import l3_armrev_candidates as A  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    e0_rows, e0 = A.evaluate("E0")
    w_rows, w = A.evaluate("W70")
    P(f"E0 筆 {e0['all']['n']} 淨 {e0['all']['ntd']:,}｜W70 筆 {w['all']['n']} 淨 {w['all']['ntd']:,}")
    e0_by_entry = {r[0]: r for r in e0_rows}
    out = []
    for i, r in enumerate(w_rows):
        if r[4] != "CL_ArmRev" or i + 1 >= len(w_rows):
            continue
        nxt = w_rows[i + 1]
        orig = e0_by_entry.get(r[0])
        if orig is None:
            continue
        if nxt[0] < orig[3]:   # 下一筆進場早於 E0 原本出場 → V1.1.0 不會有的二次進場
            out.append((r, nxt, orig))
    P(f"\n反轉 K 出場後、V1.1.0 原單還沒出場前就再進場：{len(out)} 筆（反轉 K 出場共 "
      f"{sum(1 for r in w_rows if r[4] == 'CL_ArmRev')} 筆）")
    if out:
        tot = sum(n[7] for _, n, _ in out)
        wins = sum(1 for _, n, _ in out if n[7] > 0)
        P(f"這些二次進場合計 {tot:+,.0f} 元（大台 2 口），賺 {wins} 筆、賠 {len(out) - wins} 筆；"
          f"出場方式 {dict(collections.Counter(n[4] for _, n, _ in out))}")
        P("\n反轉K出場時間｜出場價｜二次進場時間｜進場價｜二次出場｜出場價｜二次損益｜V1.1.0原單出場｜原單損益")
        for r, n, o in out:
            P(f"{r[3]}｜{r[5]:.0f}｜{n[0]}｜{n[2]:.0f}｜{n[4]} {n[3]}｜{n[5]:.0f}｜{n[7]:+,.0f}｜{o[4]} {o[3]}｜{o[7]:+,.0f}")
    extra = [r for r in w_rows if r[0] not in e0_by_entry]
    P(f"\nW70 有、E0 沒有的單（同一進場時間比對）：{len(extra)} 筆，合計 {sum(r[7] for r in extra):+,.0f} 元")
    with (HERE / "out/l3_armrev_reentry.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["armrev_exit", "armrev_px", "re_entry", "re_entry_px", "re_exit_label", "re_exit", "re_exit_px",
                     "re_ntd", "e0_exit_label", "e0_exit", "e0_ntd"])
        for r, n, o in out:
            wr.writerow([r[3], r[5], n[0], n[2], n[4], n[3], n[5], n[7], o[4], o[3], o[7]])
    (HERE / "out/l3_armrev_reentry_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
