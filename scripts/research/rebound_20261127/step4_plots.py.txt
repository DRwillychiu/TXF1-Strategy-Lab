"""第 4 步樣本內結果的圖（只讀 step4_out 的輸出，不重算回測）。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/step4_plots.py docs/research/rebound_20261127/step4_out
"""
from __future__ import annotations

import csv
import json
import math
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import step4_backtest as S  # noqa: E402


def main():
    out = Path(sys.argv[1])
    res = json.loads((out / "step4_IS.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((out / "step4_IS_days.csv").open(encoding="utf-8-sig")))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    # 圖 1：局部投影（出場時點 vs 係數 b，95% 區間）
    lp = res["T10_local_projection"]
    hs = sorted(int(h) for h in lp)
    b = [lp[str(h)]["b"] for h in hs]
    se = [lp[str(h)]["se_b"] for h in hs]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    x = range(len(hs))
    ax.errorbar(list(x), b, yerr=[1.96 * s for s in se], fmt="o-", color="#B22222", capsize=4, label="實際 b（95% 區間）")
    ax.axhspan(0.17, 1.0, color="#2E8B57", alpha=0.12, label="模型預測的 b 範圍（0.17~1）")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{h // 100:02d}:{h % 100:02d}" for h in hs])
    ax.set_xlabel("13:44 進場後，出場時點（夜盤）")
    ax.set_ylabel("b（賣壓劑量 -> 之後報酬）")
    ax.set_title("2018-2023 樣本內：預測是正的（反彈），實際是負的（延續）")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "s4_fig1_local_projection.png", dpi=130)
    plt.close(fig)

    # 圖 2：逐年 b
    yb = res["T1_by_year"]
    ys = sorted(yb)
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(ys, [yb[y]["b"] for y in ys], yerr=[1.96 * yb[y]["se_b"] for y in ys], color="#B22222", capsize=4)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_title("逐年 b：6 年全部為負（通過標準要至少 4 年為正）")
    ax.set_ylabel("b")
    fig.tight_layout()
    fig.savefig(out / "s4_fig2_by_year.png", dpi=130)
    plt.close(fig)

    # 圖 3：描述性（買進 13:44、21:00 出，扣大台成本，每筆淨點數）
    ok = [r for r in rows if r["settle"] == "False" and r["has_night"] == "True" and r["exit_2100"]
          and r["D"] not in ("", "nan") and float(r["A"]) > 0]

    def net(r):
        e, x_ = float(r["p1344"]), float(r["exit_2100"])
        return x_ - e - S.cost_pts("TXF", e, x_)
    srt = sorted(ok, key=lambda r: float(r["D"]))
    q = len(srt) // 5
    groups = [("上漲日", [r for r in ok if float(r["r"]) > 0]),
              ("下跌日", [r for r in ok if float(r["r"]) < 0]),
              ("賣壓最大 20%", srt[-q:]),
              ("當日跌 2% 以上", [r for r in ok if float(r["r"]) <= -0.02])]
    labels, means, cis, ns = [], [], [], []
    for name, g in groups:
        v = [net(r) for r in g]
        m = st.mean(v)
        se_ = st.stdev(v) / math.sqrt(len(v))
        labels.append(name)
        means.append(m)
        cis.append(1.96 * se_)
        ns.append(len(v))
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(range(len(labels)), means, yerr=cis, capsize=4,
           color=["#888888", "#B22222", "#B22222", "#B22222"])
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([f"{l}\n{n} 天" for l, n in zip(labels, ns)])
    ax.set_ylabel("每筆淨點數（大台，扣 11.8 點左右）")
    ax.set_title("13:44 買、21:00 出：越該反彈的日子，虧得越多")
    fig.tight_layout()
    fig.savefig(out / "s4_fig3_descriptive.png", dpi=130)
    plt.close(fig)
    print(json.dumps({"groups": [{"name": l, "n": n, "mean_net": round(m, 1), "ci95": round(c, 1)}
                                 for l, n, m, c in zip(labels, ns, means, cis)]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
