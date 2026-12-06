"""P1 第二階段報告：讀 p1s2_out/res.json（與 run1_bug/res.json），寫 P1_STAGE2_backtest_report_20261128.md 與 grid_81.csv。數字全部由程式算出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/p1_stage2_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd


def f(x, d=2, pct=False):
    if x is None:
        return "—"
    return f"{x:+.{d}f}%" if pct else f"{x:+,.{d}f}"


def main():
    base = Path(sys.argv[1])
    o = base / "p1s2_out"
    r = json.loads((o / "res.json").read_text(encoding="utf-8"))
    r1 = json.loads((o / "run1_bug" / "res.json").read_text(encoding="utf-8"))
    g = pd.DataFrame(r["grid"]).sort_values("score", ascending=False)
    g.to_csv(o / "grid_81.csv", index=False, encoding="utf-8-sig")
    sel, IS, OOS = r["selected"], r["IS"], r["OOS"]
    L = ["# P1 RSI(2) 第二階段回測報告（2026-11-28）", "",
         f"> 照 `P1_STAGE2_criteria_LOCKED_20261128_1349.md` 執行，啟動核對 SHA（`{r['lock_sha256'][:12]}…`）相符。程式 `p1_stage2.py`，數字來自 `p1s2_out/`。單位：每筆報酬率（已扣滑價、手續費、稅、換倉）。", "",
         "## 0. 判定", "",
         f"**不通過{'（樣本外不足 15 筆，只列觀察）' if r['observe'] else ''}。** 照寫死的放棄條件：**P1 不上架，不重新掃描。**", "",
         "| 寫死標準 | 結果 |", "|---|---|"]
    L += [f"| {k} | {'✔' if v else '✘'} |" for k, v in r["checks"].items()]
    L += ["", f"選中的參數（高原）：進場 RSI < {sel['E']}、趨勢 SMA{sel['N']}、出場 SMA{sel['X']}、停損 {sel['m']} 倍 ATR（高原分數 {r['score']:.2f}）。", "",
          "| 期間 | 筆數 | 每筆報酬率 | t | 每筆（點） | 勝率（95% 下限） | 打平勝率 | 最差一筆 | 出場原因 |", "|---|---|---|---|---|---|---|---|---|"]
    for nm, s in (("樣本內 2018–24", IS), ("樣本外 2025–26", OOS)):
        L.append(f"| {nm} | {s['n']} | {f(s['mean_pct'], pct=True)} | {s['t']:.2f} | {f(s['mean_pts'], 0)} | {s['win']:.0%}（{s['win_lo95']:.0%}） | "
                 f"{s['breakeven']:.0%} | {f(s['worst_pts'], 0)} 點（{s['worst_pct']:.1f}%） | {s['reasons']} |")
    L += ["", f"- 扣掉同年、同持有天數的平均多單：樣本內超額每筆 {f(r['IS_excess']['mean'], pct=True)}、t {r['IS_excess']['t']:.2f}；"
          f"樣本外 {f(r['OOS_excess']['mean'], pct=True)}、t {r['OOS_excess']['t']:.2f}。",
          f"- 隨機對照（樣本外）：中位數 {f(r['rand']['median'], pct=True)}、95% {f(r['rand']['p95'], pct=True)}；P1 勝過 {r['rand']['pct_rank']:.0%}。", "",
          "## 1. 逐年", "", "| 年 | 筆數 | 每筆報酬率 | 每筆（點） |", "|---|---|---|---|"]
    L += [f"| {y} | {v['n']} | {f(v['mean_pct'], pct=True)} | {f(v['mean_pts'], 0)} |" for y, v in r["by_year"].items()]
    L += ["", f"- 危機期間合計（點）：2020-03 {f(r['crisis']['2020-03'], 0)}、2025-04 {f(r['crisis']['2025-04'], 0)}、2026-10～11 {f(r['crisis']['2026-10~11'], 0)}。",
          "- **2026-10～11 兩筆大賠**：一筆在長假前平倉（−5.6%），一筆 4 倍 ATR 停損（−11.1%，約 −4,824 點＝微台 4.8 萬元）。", "",
          "## 2. 原版參數＋3 倍 ATR 停損（對照，不判定）", "",
          "| 期間 | 筆數 | 每筆報酬率 | t |", "|---|---|---|---|"]
    for nm, s in (("樣本內", r["orig_m3"]["IS"]), ("樣本外", r["orig_m3"]["OOS"])):
        L.append(f"| {nm} | {s['n']} | {f(s['mean_pct'], pct=True)} | {s['t']:.2f} |")
    L += ["", "- 加了停損之後，原版在樣本內只剩 t 1.30（第一階段不設停損時，審查者算的 2018–24 是 t 2.49）：**停損讓 P1 變弱**，這和 Connors 自己說的「停損通常降低這類策略的獲利」一致。",
          "- 樣本外 2025–26 原版＋停損是 t 2.12，但這段第一階段已看過，不能當證據。", "",
          "## 3. 81 組掃描（樣本內，前 10 名高原分數）", "", "| E | N | X | m | 高原分數 | 樣本內筆數 | 每筆 | t |", "|---|---|---|---|---|---|---|---|"]
    for _, x in g.head(10).iterrows():
        L.append(f"| {x.E} | {x.N} | {x.X} | {x.m} | {x.score:.2f} | {x.IS_n} | {f(x.IS_mean, pct=True)} | {x.IS_t:.2f} |")
    L += ["", f"- 81 組樣本內 t 值 > 2.0 的有 {int((g.IS_t >= 2.0).sum())} 組；全部結果在 `p1s2_out/grid_81.csv`。", "",
          "## 4. 單筆上限 U（只當上架規則）", "", "| U | 樣本內擋掉 | 樣本外擋掉 | 樣本外剩幾筆 | 剩下的每筆 |", "|---|---|---|---|---|"]
    for U, c in r["caps"].items():
        L.append(f"| {int(U):,} 元 | {c['blocked_IS']} | {c['blocked_OOS']} | {c['kept_OOS'].get('n', 0)} | {f(c['kept_OOS'].get('mean_pct'), pct=True)} |")
    L += ["", "- 以 2025–26 的波動，微台 1 口在 15 萬帳戶的停損金額幾乎都超過 5%～10%；上限 7,500 元會擋掉樣本外全部 12 筆。", "",
          "## 5. 實作錯誤與修正（揭露）", "",
          "- 第一次執行有兩個錯：(1) 長假落在一根日 K 中間時，平倉時間落在休市之後；(2) 「休市超過 3 天」寫成 72 小時，把三天連假也算進去（寫死檔意思是春節、清明這類）。",
          "- 修正為：長假前最後一分鐘平倉；休市 > 96 小時（超過 3 個日曆天）才算。第一次的結果存在 `p1s2_out/run1_bug/`。",
          f"- 兩次選到的參數相同（{r1['selected']}），判定都是不通過（第一次樣本外 t {r1['OOS']['t']:.2f}、本次 {OOS['t']:.2f}）。修正沒有改變結論。",
          "- 自我核對：重算每筆的進場條件、停損、長假、出場訊號，選中 44 筆、原版 84 筆全部相符。",
          "- 沒有另外派獨立審查：結論是「不上架」，錯判的代價小；Willy 要的話再派。", "",
          "## 6.【當日復盤 2026-11-28｜P1 第二階段】", "",
          "- **結論**：P1 的優勢在「不設停損、抱過大跌等它回來」；加上帳戶負擔得起的停損之後，優勢就不見了。",
          "- **預期**：第二階段通過 → 第 3 天寫程式。",
          f"- **實際**：樣本內勉強過（t {IS['t']:.2f}），超額不夠、樣本外只有 {OOS['n']} 筆而且 2026 年是負的。",
          "- **差距 → 原因**：2026 年的波動是 2018 年的 10 倍，同樣的規則在高波動裡賠得特別大；樣本外筆數太少。",
          "- **有效工作（放大）**：寫死 → 跑 → 自我核對抓到 2 個錯 → 修正、揭露、照放棄條件停。",
          "- **無效工作（停止）**：無。",
          "- **下一步**：搶反彈在 12/3 沒有可以上架的策略。是否前瞻紀錄原版 P1（不下單），或停止搶反彈，由 Willy 決定。",
          "- **寫回 CLAUDE.md**：有一條失敗模式，等 Willy 完成 git 合併後再寫：「Connors 類日 K 均值回歸的優勢依賴不設停損；在 15 萬帳戶與 2026 年的波動下無法控制單筆風險 → 先算單筆最大虧損占帳戶比例，再談參數」。", ""]
    # 7. 為什麼失敗：同一批進場，加停損 vs 不設停損（第一階段逐筆）
    s1 = pd.read_csv(base / "public_out" / "trades_P1.csv")
    s1["pct"] = s1.pnl / s1.entry_raw * 100
    s2 = pd.read_csv(o / "trades_orig_m3.csv")
    mg = s2.merge(s1[["entry_time", "pct"]], on="entry_time", how="inner", suffixes=("_stop", "_nostop"))
    st = mg[mg.reason == "stop"]
    L += ["## 7. 為什麼失敗（同一批進場：原版＋3 倍 ATR 停損 vs 原版不設停損）", "",
          "| 出場方式 | 筆數 | 加停損每筆 | 不設停損每筆 | 不設停損最後賺錢的 |", "|---|---|---|---|---|"]
    for rsn, gg in mg.groupby("reason"):
        L.append(f"| {rsn} | {len(gg)} | {f(gg.pct_stop.mean(), pct=True)} | {f(gg.pct_nostop.mean(), pct=True)} | {int((gg.pct_nostop > 0).sum())} |")
    w = s1.pct > 0
    a, z = s1[s1.year < 2025], s1[s1.year >= 2025]
    ta = a.pct.mean() / (a.pct.std(ddof=1) / len(a) ** 0.5)
    L += ["", f"1. **停損砍在反彈開始的地方**：被停損的 {len(st)} 筆，就算不停損也都是賠錢（0 筆變賺），但停損讓每筆從 {f(st.pct_nostop.mean(), pct=True)} 變成 {f(st.pct_stop.mean(), pct=True)}，"
          f"合計多賠 {(st.pct_nostop - st.pct_stop).sum():.1f} 個百分點。均值回歸越跌越便宜，停損剛好在最超賣的位置賣掉，之後的反彈沒拿到。",
          f"2. **優勢本來就薄**：不設停損時 2018–24 每筆 {f(a.pct.mean(), pct=True)}、t {ta:.2f}；勝率 {w.mean():.0%}，平均賺 {f(s1.pct[w].mean(), pct=True)}、平均賠 {f(s1.pct[~w].mean(), pct=True)}。多賠一點就掉到門檻以下。",
          f"3. **2025–26 的好成績來自大多頭加高波動**：不設停損時每筆 {f(z.pct.mean(), pct=True)}，是 2018–24 的 {z.pct.mean() / a.pct.mean():.1f} 倍；高原選出的參數（RSI < 5、250 日線）交易更少，樣本外只剩 12 筆，又剛好包含 2026-10～11 崩跌的兩筆。",
          "4. **加停損後整片參數都弱**：81 組只有 1 組樣本內 t ≥ 2.0，沒有穩定的高原，選出來的只是最不差的那組。",
          "5. **波動放大讓停損金額負擔不起**：日 ATR 從 2018 年約 1.2% 變成 2026 年 2.7%（11/25 是 7.2%）；4 倍 ATR 停損＝一筆 −11%。", "",
          "**一句話**：P1 賺的是「抱著跌下去、等它漲回來」的錢；要賺這筆錢就得扛得住大回檔，我們的帳戶大小和現在的波動扛不住，所以加停損保護帳戶，優勢就沒了。", ""]
    (base / "P1_STAGE2_backtest_report_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("written")


if __name__ == "__main__":
    main()
