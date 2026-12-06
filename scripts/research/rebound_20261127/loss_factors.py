"""搶反彈「一定會虧錢的因素」量化（11/28 Willy：停損連續觸發、進場太晚）。只描述已跑過的交易，不產生新策略。

資料：vfail_out/trades_{10,15,30}.csv（VFAIL，2025–26，一次一個部位）；v2526_out/events_fast_{T}.csv（近底 D/4 觸發，2025–26）
A. 停損連續觸發：停損率、上一筆停損後這一筆再停損的機率、最長連續停損 vs 獨立丟銅板的模擬（2000 次）、同一天第 2 筆以後的表現
B. 進場太晚：VFAIL 進場離最低點幾成 D 分三組；近底觸發離低點幾分鐘分三組；固定停利 50% 回補時，晚進場對盈虧比、打平勝率的影響（公式，程式算）
C. 進場太早：第一次反彈 D/4 就買，之後跌破低點的比例
輸出：loss_out/loss.json；報告 LOSS_FACTORS_20261128.md
執行：
  python -I -X utf8 scripts/research/rebound_20261127/loss_factors.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TFS = [10, 15, 30]
RNG = np.random.default_rng(20261128)


def longest(x):
    best = cur = 0
    for v in x:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def pc(x):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.0%}"


def main():
    base = Path(sys.argv[1])
    out = base / "loss_out"
    out.mkdir(exist_ok=True)
    res = {"A": {}, "B": {}, "B2": {}, "C": {}, "formula": []}
    for T in TFS:
        d = pd.read_csv(base / "vfail_out" / f"trades_{T}.csv")
        st = (d.reason == "stop").values
        prev = np.r_[False, st[:-1]]
        sim = [longest(RNG.random(len(st)) < st.mean()) for _ in range(2000)]
        d["day"] = pd.to_datetime(d.entry_time).dt.date
        d["nth"] = d.groupby("day").cumcount() + 1
        res["A"][T] = {"n": int(len(d)), "stop_rate": float(st.mean()),
                       "p_stop_after_stop": float(st[1:][prev[1:]].mean()), "p_stop_after_other": float(st[1:][~prev[1:]].mean()),
                       "longest": int(longest(st)), "longest_sim_median": float(np.median(sim)), "longest_sim_p95": float(np.percentile(sim, 95)),
                       "first_of_day": {"n": int((d.nth == 1).sum()), "mean": float(d[d.nth == 1].pnl.mean()), "stop": float(st[d.nth == 1].mean())},
                       "later_of_day": {"n": int((d.nth > 1).sum()), "mean": float(d[d.nth > 1].pnl.mean()) if (d.nth > 1).any() else None,
                                        "stop": float(st[d.nth > 1].mean()) if (d.nth > 1).any() else None}}
        lo = np.minimum(d.L1, d.L2)
        late = (d.entry - lo) / d.D
        q = np.nanpercentile(late, [33.3, 66.7])
        g = {}
        for nm, mk in (("早", late <= q[0]), ("中", (late > q[0]) & (late <= q[1])), ("晚", late > q[1])):
            s = d[mk]
            g[nm] = {"n": int(len(s)), "late_med": float(late[mk].median()), "win": float((s.reason == "target").mean()), "mean": float(s.pnl.mean())}
        res["B"][T] = g
        e = pd.read_csv(base / "v2526_out" / f"events_fast_{T}.csv")
        e = e[e.triggered.astype(bool) & e.res_R1.isin(["target", "stop"])]
        q2 = np.nanpercentile(e.t_up, [33.3, 66.7])
        g2 = {}
        for nm, mk in (("快（離低點時間短）", e.t_up <= q2[0]), ("中", (e.t_up > q2[0]) & (e.t_up <= q2[1])), ("慢（離低點時間長）", e.t_up > q2[1])):
            s = e[mk]
            g2[nm] = {"n": int(len(s)), "t_up_med": float(s.t_up.median()), "win": float((s.res_R1 == "target").mean()),
                      "mean": float((s.pnl_R1_pts - s.cost_pts).mean())}
        res["B2"][T] = g2
        e_all = pd.read_csv(base / "v2526_out" / f"events_fast_{T}.csv")
        e_all = e_all[e_all.triggered.astype(bool) & e_all.res_R1.notna()]
        res["C"][T] = {"n": int(len(e_all)), "broke_low": float(e_all.broke_low.astype(bool).mean())}
    # 公式：停利＝最低點 + 0.5D，停損＝最低點 − D/16；進場在最低點 + x·D；成本 c 點（微台約 3.6 點手續費稅＋10 點滑價）
    D, c = 398.0, 13.6
    for x in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35):
        win = (0.5 - x) * D - c
        loss = (x + 1 / 16) * D + c
        res["formula"].append({"x": x, "win_pts": win, "loss_pts": loss, "rr": win / loss, "breakeven": loss / (win + loss)})
    (out / "loss.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    A, B, B2, C, F = res["A"], res["B"], res["B2"], res["C"], res["formula"]
    L = ["# 搶反彈：哪些因素一定會讓我們虧錢（2026-11-28）", "",
         "> Willy 11/28：「那些因素絕對會讓我造成虧錢？我目前想到的是：1. 停損連續觸發 2. 進場點位太晚」。程式 `loss_factors.py`，數字來自 `loss_out/loss.json`（2025–26 的 VFAIL 與近底觸發交易）。", "",
         "## 1. 停損連續觸發", "",
         "| 週期 | 筆數 | 停損率 | 上一筆停損後再停損 | 上一筆沒停損後停損 | 最長連續停損 | 丟銅板會出現的最長（中位數／95%） | 當天第 1 筆每筆 | 當天第 2 筆以後每筆 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        a = A[T]
        L.append(f"| {T}K | {a['n']} | {pc(a['stop_rate'])} | {pc(a['p_stop_after_stop'])} | {pc(a['p_stop_after_other'])} | {a['longest']} | "
                 f"{a['longest_sim_median']:.0f}／{a['longest_sim_p95']:.0f} | {a['first_of_day']['mean']:+.1f}（{a['first_of_day']['n']}） | "
                 f"{(a['later_of_day']['mean'] or 0):+.1f}（{a['later_of_day']['n']}） |")
    L += ["", "## 2. 進場太晚", "", "### 2.1 VFAIL：進場離最低點幾成 D（分三組）", "",
          "| 週期 | 早（中位數）勝率／每筆 | 中 | 晚 |", "|---|---|---|---|"]
    for T in TFS:
        g = B[T]
        L.append(f"| {T}K | " + " | ".join(f"{g[k]['late_med']:.2f}D：{pc(g[k]['win'])}／{g[k]['mean']:+.1f}（{g[k]['n']}）" for k in ("早", "中", "晚")) + " |")
    L += ["", "### 2.2 近底觸發：低點到觸發花幾分鐘（分三組）", "", "| 週期 | 快 | 中 | 慢 |", "|---|---|---|---|"]
    for T in TFS:
        g = B2[T]
        L.append(f"| {T}K | " + " | ".join(f"{g[k]['t_up_med']:.0f} 分：{pc(g[k]['win'])}／{g[k]['mean']:+.1f}（{g[k]['n']}）" for k in g) + " |")
    L += ["", "### 2.3 公式：停利固定回補 50% 時，晚進場的代價（D＝398 點，15K 中位數；成本 13.6 點）", "",
          "| 進場在最低點上方 | 停利賺 | 停損賠 | 盈虧比 | 打平勝率 |", "|---|---|---|---|---|"]
    L += [f"| {f['x']:.2f}D（{f['x'] * D:.0f} 點） | {f['win_pts']:.0f} | {f['loss_pts']:.0f} | {f['rr']:.2f} | {pc(f['breakeven'])} |" for f in F]
    L += ["", "## 3. 進場太早", "", "| 週期 | 第一次反彈 D/4 就買的筆數 | 之後跌破低點 |", "|---|---|---|"]
    L += [f"| {T}K | {C[T]['n']} | {pc(C[T]['broke_low'])} |" for T in TFS]
    (base / "LOSS_FACTORS_20261128.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps({"A": A, "B": B, "B2": B2, "C": C}, ensure_ascii=False, default=float)[:3000])
    for f in F:
        print(f)


if __name__ == "__main__":
    main()
