"""全部歷史急殺→反彈波段的分析報告：讀 atlas2_out/legs_*.csv，寫 atlas2_out/summary.json 與 REBOUND_SWINGS_20261128.md。數字全部由程式算出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/atlas2_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RS = ["0.5", "1", "2", "3", "5"]
MAIN = ["1", "2", "3"]
SPEED = ["急殺", "中速", "緩跌"]
REG = ["多頭", "空頭", "盤整", "其他"]
CRISES = [("2008 金融海嘯", "2008-09", "2008-11"), ("2011 美債降評", "2011-08", "2011-08"), ("2015 股災", "2015-08", "2015-08"),
          ("2018-10 股災", "2018-10", "2018-10"), ("2020-03 疫情", "2020-03", "2020-03"), ("2021-05 本土疫情", "2021-05", "2021-05"),
          ("2024-08-05 日圓套利", "2024-08", "2024-08"), ("2025-04 關稅", "2025-04", "2025-04"), ("2026-11", "2026-11", "2026-11")]


def s(d):
    if len(d) < 5:
        return {"n": int(len(d))}
    return {"n": int(len(d)), "drop_pct": float(d.drop_pct.median()), "drop_pts": float(d.drop_pts.median()), "drop_min": float(d.drop_min.median()),
            "reb_pct": float(d.reb_pct.median()), "reb_pts": float(d.reb_pts.median()), "reb_min": float(d.reb_min.median()),
            "ret_q": [float(x) for x in np.percentile(d.retrace, [25, 50, 75, 90])], "v": float(d.v_turn.mean()),
            "fail": float(d.next_low_below.mean()), "ret50": float((d.retrace >= 0.5).mean())}


def P(x):
    return "—" if x is None else f"{x:.0%}"


def row(nm, g, extra=""):
    if g["n"] < 5:
        return f"| {nm} | {g['n']} | — | — | — | — | — | — |"
    return (f"| {nm} | {g['n']} | {g['drop_pct']:.2f}%／{g['drop_pts']:,.0f} | {g['reb_pct']:.2f}%／{g['reb_pts']:,.0f} | "
            f"{P(g['ret_q'][0])}／{P(g['ret_q'][1])}／{P(g['ret_q'][2])}／{P(g['ret_q'][3])} | {P(g['v'])} | {P(g['fail'])} | {g['reb_min']:,.0f} |")


HDR = "| 分組 | 次數 | 下殺 中位（%／點） | 反彈 中位（%／點） | 回補 25／50／75／90% | V 轉 | 反彈後又破低 | 反彈花幾分鐘 |\n|---|---|---|---|---|---|---|---|"


def main():
    base = Path(sys.argv[1])
    o = base / "atlas2_out"
    D = {r: pd.read_csv(o / f"legs_{r}.csv") for r in RS}
    U = {r: pd.read_csv(o / f"legs_up_{r}.csv") for r in RS}
    for r in RS:
        D[r]["era"] = np.where(D[r].year <= 2008, "2000–2008", np.where(D[r].year <= 2017, "2009–2017", "2018–2026"))
    out = {}
    for r in RS:
        d = D[r]
        f = d[d.speed_class == "急殺"]
        g = {"ALL": s(d), "speed": {k: s(d[d.speed_class == k]) for k in SPEED}, "years": int(d.year.max() - d.year.min() + 1)}
        g["fast_regime"] = {k: s(f[f.regime == k]) for k in REG}
        g["fast_era"] = {k: s(f[f.era == k]) for k in ("2000–2008", "2009–2017", "2018–2026")}
        g["fast_year"] = {int(y): s(x) for y, x in f.groupby("year")}
        g["fast_session"] = {("夜盤" if k else "日盤"): s(x) for k, x in f[f.year >= 2018].groupby("night")}
        g["fast_bucket"] = {int(k): s(x) for k, x in f.groupby("bucket")}
        g["fast_nth"] = {k: s(f[mk]) for k, mk in (("當天第 1 段", f.nth_today == 1), ("第 2 段", f.nth_today == 2), ("第 3 段以後", f.nth_today >= 3))}
        g["fast_gap"] = {("跨休盤（含跳空）" if k else "同一盤內"): s(x) for k, x in f.groupby("gap_in_leg")}
        g["fast_break20"] = {("跌破 20 日低點" if k else "沒破 20 日低點"): s(x) for k, x in f.groupby("break_20d_low")}
        vq = f.vol_x.quantile([1 / 3, 2 / 3]).values if f.vol_x.notna().sum() > 30 else [np.inf, np.inf]
        g["fast_vol"] = {k: s(f[mk]) for k, mk in (("量小", f.vol_x <= vq[0]), ("量中", (f.vol_x > vq[0]) & (f.vol_x <= vq[1])), ("量大", f.vol_x > vq[1]))}
        g["fast_special"] = {"結算日": s(f[f.settle]), "連假前最後交易日": s(f[f.pre_holiday]), "一般日": s(f[~f.settle & ~f.pre_holiday])}
        dq = f.drop_pct.quantile([1 / 3, 2 / 3]).values
        g["fast_size"] = {k: s(f[mk]) for k, mk in (("跌幅小", f.drop_pct <= dq[0]), ("跌幅中", (f.drop_pct > dq[0]) & (f.drop_pct <= dq[1])), ("跌幅大", f.drop_pct > dq[1]))}
        g["fast_size_cuts"] = [float(x) for x in dq]
        u = U[r]
        def su(x):
            if len(x) < 5:
                return {"n": int(len(x))}
            return {"n": int(len(x)), "pb_pct": float(x.pb_pct.median()), "ret_q": [float(v) for v in np.percentile(x.retrace, [25, 50, 75, 90])],
                    "v": float(x.v_turn.mean()), "fail": float(x.next_high_above.mean())}
        g["mirror"] = {k: su(u[u.speed_class == k]) for k in ("急漲", "中速", "緩漲")}
        g["mirror_2018"] = su(u[(u.speed_class == "急漲") & (u.year >= 2018)])
        g["fast_2018"] = s(f[f.year >= 2018])
        g["mirror_gap"] = {("跨休盤（含跳空）" if k else "同一盤內"): su(x) for k, x in u[u.speed_class == "急漲"].groupby("gap_in_leg")}
        out[r] = g
    (o / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    f2 = D["2"][D["2"].speed_class == "急殺"]
    L = ["# 全部歷史的急殺 → 反彈波段（2000–2026）", "",
         "> Willy 11/28：「把所有歷史行情中有出現急殺的反彈行情，全部抓出來分析。今天的目標就是這樣」。程式 `atlas2.py`、`atlas2_report.py`，逐筆清單 `atlas2_out/legs_{門檻}.csv`。",
         "> 方法：波段法（用最高、最低價），反轉門檻 0.5%、1%、2%、3%、5%。每個下跌波段（高點→低點）接著的上漲波段就是它的反彈行情。"
         "「急殺」＝同一門檻內下殺速度（%／小時）最快的 1/3。2017-05 以前只有日盤。**波段的高低點是事後才確認的**，這份是現象全紀錄，不是進場訊號。", "",
         "## 0. 重點", ""]
    a1, a2 = out["1"], out["2"]
    m2 = a2["mirror"]["急漲"]
    L += ["> **讀表前先知道**：波段法本身會讓「回補約 100%、V 轉約 50%、之後又破低約 50%」——純隨機走勢也是這樣。所以要看的是**和對照比**："
          "同一門檻的「急漲之後的回檔」（鏡像），以及分組之間的差別。跌幅小的那組回補一定偏高（反彈至少有門檻那麼大），不能當成發現。", "",
          f"0. **和鏡像比**：門檻 2% 全期，急殺後反彈回補中位 {P(a2['speed']['急殺']['ret_q'][1])}、V 轉 {P(a2['speed']['急殺']['v'])}；急漲後回檔回補中位 {P(m2['ret_q'][1])}、V 轉 {P(m2['v'])}——"
          f"差不多。2018 年起：急殺 {P(a2['fast_2018']['ret_q'][1])}／V {P(a2['fast_2018']['v'])}（{a2['fast_2018']['n']} 次），急漲 {P(a2['mirror_2018']['ret_q'][1])}／V {P(a2['mirror_2018']['v'])}（{a2['mirror_2018']['n']} 次）——近年急殺後反彈比較強。"]
    L += [f"1. **全部抓出來的數量**：門檻 1% 共 {a1['ALL']['n']:,} 個下跌波段（急殺 {a1['speed']['急殺']['n']:,}）；2% 共 {a2['ALL']['n']:,}（急殺 {a2['speed']['急殺']['n']:,}）；"
          f"3% 共 {out['3']['ALL']['n']:,}；5% 共 {out['5']['ALL']['n']:,}。",
          f"2. **急殺的反彈比緩跌大**：門檻 2%，急殺回補中位 {P(a2['speed']['急殺']['ret_q'][1])}、V 轉 {P(a2['speed']['急殺']['v'])}；緩跌回補中位 {P(a2['speed']['緩跌']['ret_q'][1])}、V 轉 {P(a2['speed']['緩跌']['v'])}。",
          f"3. **但反彈之後又破低很常見**：門檻 2% 急殺，反彈完下一段又跌破這次低點的比例 {P(a2['speed']['急殺']['fail'])}。",
          f"4. **行情影響**：門檻 2% 急殺，多頭回補中位 {P(a2['fast_regime']['多頭'].get('ret_q', [None, None])[1])}、空頭 {P(a2['fast_regime']['空頭'].get('ret_q', [None, None])[1])}、盤整 {P(a2['fast_regime']['盤整'].get('ret_q', [None, None])[1])}；"
          f"反彈後又破低：多頭 {P(a2['fast_regime']['多頭'].get('fail'))}、空頭 {P(a2['fast_regime']['空頭'].get('fail'))}、盤整 {P(a2['fast_regime']['盤整'].get('fail'))}（不同門檻之間不一致，不算規律）。",
          "5. **分組差別多半是跌幅大小造成的**：跨休盤（含跳空）、跌破 20 日低點的急殺，表面上回補比較少，當天第 2、3 段比較多；"
          "但這些組的跌幅本來就比較大（或比較小），而回補＝反彈 ÷ 下殺，跌幅大回補自然小。同樣跌幅大小裡再比，差別大多消失、方向也不一致（見各門檻的「同樣跌幅下比較」表）；"
          "急漲之後的回檔也有一樣的「跨休盤回補較少」，所以這是波段法的性質，不是急殺特有。",
          "6. 以上都是看過資料的描述，而且波段的低點要事後才知道；要變成進場規則，得另外寫死再測。", ""]
    for r in MAIN:
        g = out[r]
        f = D[r][D[r].speed_class == "急殺"].copy()
        L += [f"## 門檻 {r}%（{g['years']} 年，一年約 {g['ALL']['n'] / g['years']:.0f} 個下跌波段）", "", "### 依下殺速度", "", HDR]
        L += [row(k, g["speed"][k]) for k in SPEED]
        cuts = pd.read_csv(o / f"legs_{r}.csv").speed_pct_h.quantile([1 / 3, 2 / 3]).values
        L += ["", f"- 急殺＝每小時跌 {cuts[1]:.2f}% 以上；緩跌＝每小時 {cuts[0]:.2f}% 以下。", ""]
        for title, key in (("急殺：依行情", "fast_regime"), ("急殺：依年代", "fast_era"), ("急殺：當天第幾段", "fast_nth"), ("急殺：跨休盤（跳空）", "fast_gap"),
                           ("急殺：跌破 20 日低點", "fast_break20"), ("急殺：成交量", "fast_vol"), ("急殺：特殊日子", "fast_special"), ("急殺：跌幅大小", "fast_size"),
                           ("急殺：日夜盤（2018 起）", "fast_session")):
            L += [f"### {title}", "", HDR] + [row(k, v) for k, v in g[key].items()] + [""]
        if key == "fast_size":
            pass
        L += [f"- 跌幅大小分界：{g['fast_size_cuts'][0]:.2f}%／{g['fast_size_cuts'][1]:.2f}%", "",
              "### 對照：急漲之後的回檔（鏡像）", "", "| 分組 | 次數 | 回檔 中位 % | 回補 25／50／75／90% | 跌回起點（V） | 回檔後又創新高 |", "|---|---|---|---|---|---|"]
        for k, v in list(g["mirror"].items()) + [("急漲（2018 起）", g["mirror_2018"])] + [(f"急漲 {kk}", vv) for kk, vv in g["mirror_gap"].items()]:
            if v["n"] < 5:
                continue
            L.append(f"| {k} | {v['n']} | {v['pb_pct']:.2f}% | {P(v['ret_q'][0])}／{P(v['ret_q'][1])}／{P(v['ret_q'][2])}／{P(v['ret_q'][3])} | {P(v['v'])} | {P(v['fail'])} |")
        L.append("")
        f["sz"] = pd.qcut(f.drop_pct, 3, labels=["跌幅小", "跌幅中", "跌幅大"])
        L += ["### 同樣跌幅下比較（回補中位數，A／B）", "", "| 比較 | 跌幅小 | 跌幅中 | 跌幅大 |", "|---|---|---|---|"]
        for nm, mk in (("跨休盤／同一盤內", f.gap_in_leg), ("跌破 20 日低點／沒破", f.break_20d_low), ("當天第 2 段以後／第 1 段", f.nth_today >= 2), ("2018 起／2017 以前", f.year >= 2018)):
            cells = []
            for z in ("跌幅小", "跌幅中", "跌幅大"):
                x = f[f.sz == z]
                a_, b_ = x[mk.loc[x.index]].retrace, x[~mk.loc[x.index]].retrace
                cells.append(f"{P(a_.median()) if len(a_) >= 5 else '—'}（{len(a_)}）／{P(b_.median()) if len(b_) >= 5 else '—'}（{len(b_)}）")
            L.append(f"| {nm} | " + " | ".join(cells) + " |")
        L.append("")
        L += ["### 急殺：逐年", "", HDR] + [row(str(y), v) for y, v in g["fast_year"].items()] + [""]
    # 時段（門檻 1%）
    L += ["## 急殺低點出現的時段（門檻 1%，至少 20 次）", "", HDR]
    L += [row(f"{k // 100:02d}:{k % 100:02d}", v) for k, v in sorted(out["1"]["fast_bucket"].items(), key=lambda kv: (kv[0] < 845, kv[0])) if v["n"] >= 20]
    L += ["", "## 歷史大急殺（門檻 3% 的下跌波段，依危機月份）", "",
          "| 事件 | 下殺開始 | 低點 | 跌幅 | 下殺點數 | 花幾小時 | 反彈 | 反彈點數 | 回補 | 反彈到高點 | V 轉 | 之後又破低 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    d3 = D["3"]
    for nm, a, z in CRISES:
        x = d3[(d3.low_time.str[:7] >= a) & (d3.low_time.str[:7] <= z)]
        for _, q in x.iterrows():
            L.append(f"| {nm} | {q.high_time[:16]} | {q.low_time[:16]} | {q.drop_pct:.1f}% | {q.drop_pts:,.0f} | {q.drop_min / 60:.1f} | {q.reb_pct:.1f}% | {q.reb_pts:,.0f} | "
                     f"{q.retrace:.0%} | {q.peak_time[:16]} | {'是' if q.v_turn else '否'} | {'是' if q.next_low_below else '否'} |")
    L += ["", "## 反彈點數最大的 30 次急殺（門檻 2%）", "",
          "| 低點時間 | 行情 | 跌幅 | 下殺點數 | 花幾分鐘 | 反彈 | 反彈點數 | 回補 | 反彈花幾分鐘 | 之後又破低 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for _, q in f2.sort_values("reb_pts", ascending=False).head(30).iterrows():
        L.append(f"| {q.low_time[:16]} | {q.regime} | {q.drop_pct:.1f}% | {q.drop_pts:,.0f} | {q.drop_min:,} | {q.reb_pct:.1f}% | {q.reb_pts:,.0f} | {q.retrace:.0%} | {q.reb_min:,} | {'是' if q.next_low_below else '否'} |")
    L += ["", "## 門檻 0.5% 與 5%（補充）", "", HDR]
    for r in ("0.5", "5"):
        for k in SPEED:
            L.append(row(f"{r}% {k}", out[r]["speed"][k]))
    (base / "REBOUND_SWINGS_20261128.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    for r in MAIN:
        g = out[r]
        print(r, {k: (g["speed"][k]["n"], round(g["speed"][k]["ret_q"][1], 2), round(g["speed"][k]["v"], 2), round(g["speed"][k]["fail"], 2)) for k in SPEED})
        print("  regime", {k: (v["n"], round(v.get("ret_q", [0, 0])[1], 2), round(v.get("fail", 0), 2)) for k, v in g["fast_regime"].items()})
        for key in ("fast_era", "fast_nth", "fast_gap", "fast_break20", "fast_vol", "fast_special", "fast_size", "fast_session"):
            print("  ", key, {k: (v["n"], round(v.get("ret_q", [0, 0])[1], 2), round(v.get("v", 0), 2), round(v.get("fail", 0), 2)) for k, v in g[key].items()})


if __name__ == "__main__":
    main()
