"""下殺與反彈全貌總整理：讀 atlas_out/atlas.json，寫 REBOUND_ATLAS_20261128.md。數字全部由程式讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/atlas_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TFS = [5, 10, 15, 20, 30, 45, 60]
YEARS = list(range(2018, 2027))


def p(x):
    return "—" if x is None else f"{x:.0%}"


def f0(x):
    return "—" if x is None else f"{x:,.0f}"


def main():
    base = Path(sys.argv[1])
    r = json.loads((base / "atlas_out" / "atlas.json").read_text(encoding="utf-8"))
    A = {T: r[f"fast_{T}"]["ALL"] for T in TFS}
    Sl = {T: r[f"slow_{T}"]["ALL"] for T in TFS}
    L = ["# 下殺與反彈全貌總整理（2026-11-28）", "",
         "> Willy 11/28：「不結案。先再一次從頭完整研究各個時間區間發生的下殺以及反彈的各種數據，我要你先總整理給我」。"
         "程式 `atlas.py`，數字全部來自 `atlas_out/atlas.json`。台指期 1 分 K，2018-01～2026-11，日盤＋夜盤，點數為原始點數。只描述，不判定。", "",
         "## 0. 重點", "",
         f"1. **急殺之後 8 成會再破低**：{min(A[T]['new_low_share'] for T in TFS):.0%}～{max(A[T]['new_low_share'] for T in TFS):.0%}（各週期）。急殺那根的低點通常不是最低點。",
         f"2. **但從真正的最低點算，反彈幅度很大**：回補中位數 {min(A[T]['retrace_q'][1] for T in TFS):.0%}～{max(A[T]['retrace_q'][1] for T in TFS):.0%}；"
         f"1/4 的事件回補 {min(A[T]['retrace_q'][2] for T in TFS):.0%} 以上；{min(A[T]['ret100_share'] for T in TFS):.0%}～{max(A[T]['ret100_share'] for T in TFS):.0%} 的事件 16 根內完全收復（V 轉）。",
         f"3. **問題在「從哪裡開始算」**：從急殺那根收盤看，先彈 D/3 和先殺 D/3 各一半（{min(A[T]['p_rebound_first'] for T in TFS):.0%}～{max(A[T]['p_rebound_first'] for T in TFS):.0%}）。"
         "反彈很大，但它是在「又殺一段」之後才發生；在急殺當下買，會先吃到那一段續殺。",
         f"4. **緩跌比急殺更難搶**：緩跌之後回補中位數只有 {min(Sl[T]['retrace_q'][1] for T in TFS):.0%}～{max(Sl[T]['retrace_q'][1] for T in TFS):.0%}，先彈機率 {min(Sl[T]['p_rebound_first'] for T in TFS):.0%}～{max(Sl[T]['p_rebound_first'] for T in TFS):.0%}（偏向續跌）。",
         "5. **點數逐年放大**：急殺幅度、反彈點數跟著指數與波動一起變大（第 3 節），2026 年是 2018 年的數倍。", "",
         "## 1. 急殺（4 根跌 ≥ 2σ）：各週期", "",
         "| 週期 | 一年幾次 | 急殺幅度 D（點）／% | 下殺花幾分鐘 | 每分鐘殺幾點 | 事件後再破低 | 再破低多深（D 倍，中位／75%） | 新低在事件後幾分鐘 | 回補 25／50／75／90% | 反彈點數 中位／90% | 低點到高點幾分鐘 | 回補 ≥ 50% | 完全收復 | 先彈 D/3 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        a = A[T]
        rq = a["retrace_q"]
        L.append(f"| {T}K | {a['per_year']:.0f} | {f0(a['D_pts_med'])}／{a['D_pct_med']:.2f}% | {f0(a['plunge_min_med'])} | {a['speed_med']:.1f} | {p(a['new_low_share'])} | "
                 f"{a['ext_med']:.2f}／{a['ext_p75']:.2f} | {f0(a['t_low_med'])} | {p(rq[0])}／{p(rq[1])}／{p(rq[2])}／{p(rq[3])} | {f0(a['rebound_pts_med'])}／{f0(a['rebound_pts_p90'])} | "
                 f"{f0(a['t_up_med'])} | {p(a['ret50_share'])} | {p(a['ret100_share'])} | {p(a['p_rebound_first'])} |")
    L += ["", "- 「回補」＝從事件後最低點到之後最高點的漲幅 ÷（下殺起點高點 − 最低點）。超過 100% 代表漲回比下殺起點還高。", "",
          "![回補分布](atlas_out/m1_retrace_by_tf.png)", "",
          "## 2. 緩跌（16 根跌 ≥ 2.5σ、不是急殺）：各週期", "",
          "| 週期 | 一年幾次 | D（點）／% | 下殺花幾分鐘 | 再破低 | 回補 25／50／75／90% | 反彈點數 中位／90% | 先彈 D/3 |", "|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        a = Sl[T]
        rq = a["retrace_q"]
        L.append(f"| {T}K | {a['per_year']:.0f} | {f0(a['D_pts_med'])}／{a['D_pct_med']:.2f}% | {f0(a['plunge_min_med'])} | {p(a['new_low_share'])} | "
                 f"{p(rq[0])}／{p(rq[1])}／{p(rq[2])}／{p(rq[3])} | {f0(a['rebound_pts_med'])}／{f0(a['rebound_pts_p90'])} | {p(a['p_rebound_first'])} |")
    L += ["", "![先彈機率](atlas_out/m4_first_touch.png)", "", "## 3. 逐年（急殺）", ""]
    for title, fld in (("次數", "n"), ("急殺幅度中位數（點）", "D_pts_med"), ("反彈點數中位數", "rebound_pts_med"), ("回補中位數", "retrace_mid"), ("先彈 D/3", "p_rebound_first")):
        L += [f"### {title}", "", "| 週期 | " + " | ".join(str(y) for y in YEARS) + " |", "|---|" + "---|" * len(YEARS)]
        for T in TFS:
            by = r[f"fast_{T}"]["by_year"]
            cells = []
            for y in YEARS:
                s = by.get(str(y))
                if not s or not s.get("n"):
                    cells.append("—")
                elif fld == "retrace_mid":
                    cells.append(p(s["retrace_q"][1]))
                elif fld == "p_rebound_first":
                    cells.append(p(s["p_rebound_first"]))
                else:
                    cells.append(f0(s[fld]))
            L.append(f"| {T}K | " + " | ".join(cells) + " |")
        L.append("")
    L += ["![逐年](atlas_out/m2_year.png)", "", "## 4. 分組（急殺）：日夜盤、日線多空、急殺大小", "",
          "| 週期 | 分組 | 次數 | 再破低 | 回補中位數 | 回補 ≥ 50% | 先彈 D/3 |", "|---|---|---|---|---|---|---|"]
    for T in TFS:
        g = r[f"fast_{T}"]
        for grp in ("by_session", "by_regime", "by_size"):
            for nm, s in g[grp].items():
                if nm == "無資料" or not s.get("n"):
                    continue
                L.append(f"| {T}K | {nm} | {s['n']} | {p(s['new_low_share'])} | {p(s['retrace_q'][1])} | {p(s['ret50_share'])} | {p(s['p_rebound_first'])} |")
    L += ["", "- 急殺大小的分界（D%）：" + "；".join(f"{T}K {r[f'fast_{T}']['size_cuts_pct'][0]:.2f}%／{r[f'fast_{T}']['size_cuts_pct'][1]:.2f}%" for T in TFS), "",
          "## 5. 時段（急殺，15K 與 45K）", ""]
    for T in (15, 45):
        bb = r[f"fast_{T}"]["by_bucket"]
        rows = sorted(((int(k), v) for k, v in bb.items() if v.get("n", 0) >= 15), key=lambda kv: (kv[0] < 845, kv[0]))
        L += [f"### {T}K（至少 15 次的時段）", "", "| 時段 | 次數 | 發生倍數 | 再破低 | 回補中位數 | 回補 ≥ 50% | 先彈 D/3 |", "|---|---|---|---|---|---|---|"]
        L += [f"| {k // 100:02d}:{k % 100:02d} | {v['n']} | {v['lift']:.1f} | {p(v['new_low_share'])} | {p(v['retrace_q'][1])} | {p(v['ret50_share'])} | {p(v['p_rebound_first'])} |" for k, v in rows]
        L.append("")
    L += ["![時段](atlas_out/m3_bucket.png)", ""]
    (base / "REBOUND_ATLAS_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written")


if __name__ == "__main__":
    main()
