"""低點出現在幾點：各小時「低點占比 ÷ 交易時間占比」（只讀 plunge_phenomenon/phenomenon.json）。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_phenomenon_hours.py docs/research/rebound_20261127/plunge_phenomenon
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main():
    out = Path(sys.argv[1])
    r = json.loads((out / "phenomenon.json").read_text(encoding="utf-8"))
    ms = r["minute_share_by_hour"]
    order = [15, 16, 17, 18, 19, 20, 21, 22, 23, 0, 1, 2, 3, 4, 8, 9, 10, 11, 12, 13]
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(11, 4.2))
    width = 0.27
    for j, (th, col) in enumerate((("0.01", "#9ecae1"), ("0.03", "#4C78A8"), ("0.05", "#B22222"))):
        lh = r["summary"][th]["low_hour_share"]
        vals = [lh.get(str(h), 0.0) / ms[str(h)] if ms.get(str(h)) else 0 for h in order]
        ax.bar([i + (j - 1) * width for i in range(len(order))], vals, width, color=col,
               label=f"下殺 {int(float(th) * 100)}%+（{r['summary'][th]['n']} 段）")
    ax.axhline(1, color="black", lw=0.8, ls="--")
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels([f"{h:02d}" for h in order])
    ax.set_xlabel("低點出現的小時（左邊夜盤 15–04 點，右邊日盤 08–13 點）")
    ax.set_ylabel("低點占比 ÷ 該小時交易時間占比")
    ax.set_title("2018-2026：下殺的低點集中在日盤開盤（08:46–09:59）")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "ph_fig4_low_hours.png", dpi=130)
    plt.close(fig)
    print("ok")


if __name__ == "__main__":
    main()
