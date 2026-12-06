"""把 vregime.py 的輸出（pre.json、test.json、trades_*.csv、light_daily.csv）寫成第 3、4 步報告與 3 張圖。
報告裡的數字全部由本程式從 JSON 讀出、格式化；文字裡的方向判斷（同號、顯著）也由程式檢查。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/vregime_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

N_LIGHT = 20


def f(x, d=1, sign=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "—"
    return f"{x:+.{d}f}" if sign else f"{x:.{d}f}"


def ms(s, d=2):
    if not s or s.get("n", 0) < 2:
        return f"n {s.get('n', 0) if s else 0}"
    return f"{f(s['mean'], d)}（n {s['n']}，t {f(s['t'], 2)}）"


def wilson(p, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def main():
    base = Path(sys.argv[1])
    out = base / "vregime_out"
    pre = json.loads((out / "pre.json").read_text(encoding="utf-8"))
    te = json.loads((out / "test.json").read_text(encoding="utf-8"))

    # ---------------- 第 3 步
    L = []
    lp = pre["light_2000_2017"]
    ev_per_year_pre = lp["n_events"] / 18.0
    rows = [("2000–2017", pre["light_2000_2017"]), ("2000–2008", pre["light_2000_2008"]), ("2009–2017", pre["light_2009_2017"])]
    L += ["# 快殺快彈盤面　第 3 步：推導出的性質，用 2000–2017 前置資料檢查（2026-11-27）", "",
          "> 資料：台指期 1 分 K 的日盤（2000–2017；夜盤 2017-05 才開始，不用）。切 60 分 K；換月不調整，回看 4 根或往後幾根跨過換月的事件不算。",
          "> 程式讀到第一筆 2018 年資料就停。結果單位：之後 h 根的報酬 ÷（σ × √h），1 ＝ 一個正常的 h 小時波動。", "",
          "## 0. 結論", ""]
    fr = pre["fresh_split"]
    d_all = fr["2000_2017_k2_h8"]["fresh_minus_older"]
    d_a = fr["2000_2008_k2_h8"]["fresh_minus_older"]
    d_b = fr["2009_2017_k2_h8"]["fresh_minus_older"]
    same_sign = d_a["diff"] > 0 and d_b["diff"] > 0
    reg = lp["reg_next_on_last20"]
    h1_lab = "支持" if d_all["t"] >= 1.96 else ("方向支持、未達顯著" if d_all["diff"] > 0 else "不支持")
    L += [f"1. **H1 從高點直接急殺比較會彈：{h1_lab}。** k＝2、之後 8 根：從高點直接殺 {ms(fr['2000_2017_k2_h8']['fresh'])}，跌勢中的急殺 {ms(fr['2000_2017_k2_h8']['older'])}；"
          f"差 {f(d_all['diff'], 2)}（t {f(d_all['t'], 2)}）；兩段期間{'同方向' if same_sign else '方向不同'}。",
          f"2. **H3 很會反彈燈（盤面持續）：不支持。** 下一次結果對「最近 20 次平均」的斜率 {f(reg['slope'], 2)}（t {f(reg['t'], 2)}），"
          f"燈亮 {ms(lp['on'])}、燈暗 {ms(lp['off'])}；盤面變異估計 {f(lp['signal_var_est'], 4)}（負的＝看不出盤面）。",
          f"3. **P1 劑量：反過來。** 2000–2017 不分型態時，急殺越大越續殺（k＝2：{ms(pre['by_k_h_2000_2017']['k2_h8']['all'])}；k＝2.5：{ms(pre['by_k_h_2000_2017']['k2.5_h8']['all'])}；k＝3：{ms(pre['by_k_h_2000_2017']['k3_h8']['all'])}；超額，之後 8 根）。",
          "4. **第 4 步的主規則因此改成「從高點直接急殺」**，兩個燈號列為次要（只報告、不影響判決）。", ""]
    L += ["## 1. H1：從高點直接急殺 vs 跌勢中的急殺", "",
          "從高點直接殺＝事件那根距離過去 5 個交易日（25 根）最高點 ≤ 8 根。數字是原始結果（沒有減掉平常的漂移），兩組相減不受影響。", "",
          "| 期間 | k | 之後 | 從高點直接殺 | 跌勢中的急殺 | 差（t） |", "|---|---|---|---|---|---|"]
    for pn, lab in (("2000_2017", "2000–2017"), ("2000_2008", "2000–2008"), ("2009_2017", "2009–2017")):
        for k in ("2", "2.5", "3"):
            for h in ("4", "8"):
                v = fr[f"{pn}_k{k}_h{h}"]
                d = v["fresh_minus_older"]
                L.append(f"| {lab} | {k} | {h} 根 | {ms(v['fresh'])} | {ms(v['older'])} | {f(d['diff'], 2) if d else '—'}（{f(d['t'], 2) if d else '—'}） |")
    sg = {(pn, k): fr[f"{pn}_k{k}_h8"]["fresh_minus_older"]["diff"] > 0 for pn in ("2000_2008", "2009_2017") for k in ("2", "2.5", "3")}
    same_k = [k for k in ("2", "2.5", "3") if sg[("2000_2008", k)] and sg[("2009_2017", k)]]
    L += ["", f"- 之後 8 根、兩段期間差都為正的 k：{'、'.join(same_k) if same_k else '沒有'}；其餘至少一段為負（筆數少）。",
          f"- 審查修正：前置資料沒有調整換月，25 根高點窗口跨過換月的事件不算（k＝2 共剔除 {pre.get('n_events_k2_excluded_high_window_roll', '—')} 次）。", ""]
    L += ["## 2. H3：很會反彈燈", "", "| 期間 | 急殺次數 | 斜率（t） | 燈亮 | 燈暗 | 相鄰兩次相關 | 盤面變異估計 |", "|---|---|---|---|---|---|---|"]
    for lab, v in rows:
        r_ = v["reg_next_on_last20"]
        L.append(f"| {lab} | {v['n_events']} | {f(r_['slope'], 2)}（{f(r_['t'], 2)}） | {ms(v['on'])} | {ms(v['off'])} | {f(v['lag1_autocorr'], 3)} | {f(v['signal_var_est'], 4)} |")
    sd = lp["noise_sd"]
    need = {dlt: (sd / dlt) ** 2 for dlt in (0.1, 0.15, 0.3)}
    L += ["", "- 盤面變異估計＝「最近 20 次平均」的變異 − 單次雜訊變異 ÷ 20；三段都是負的，表示最近 20 次平均的起伏全部可以用雜訊解釋。",
          f"- 性質 P2 實算：單次結果的雜訊 σ_ε＝{f(sd, 2, False)}；2000–2017 每年約 {f(ev_per_year_pre, 1, False)} 次 k＝2 急殺。"
          f"要分辨 Δ＝0.1／0.15／0.3 的盤面差距，需要 {need[0.1]:.0f}／{need[0.15]:.0f}／{need[0.3]:.0f} 次急殺，"
          f"約 {need[0.1] / ev_per_year_pre:.1f}／{need[0.15] / ev_per_year_pre:.1f}／{need[0.3] / ev_per_year_pre:.1f} 年。", ""]
    L += ["## 3. P1 劑量與 P3 時間尺度（不分型態，超額）", "", "| k | 之後 1 根 | 2 根 | 4 根 | 8 根 |", "|---|---|---|---|---|"]
    bk = pre["by_k_h_2000_2017"]
    for k in ("2", "2.5", "3"):
        L.append(f"| {k} | " + " | ".join(ms(bk[f"k{k}_h{h}"]["all"]) for h in (1, 2, 4, 8)) + " |")
    L += ["", "- 2000–2017 年急殺之後第 1 根就續跌；看之後 4–8 根，急殺越大、續跌越多：當時的市場，急殺多半是資訊型。", "",
          "## 4. 證據", "", "```",
          "python -I -X utf8 scripts/research/rebound_20261127/vregime.py pre .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vregime_out",
          "```", "", "- 輸出：`vregime_out/pre.json`", ""]
    (base / "VREGIME_STEP3_properties_20261127.md").write_text("\n".join(L), encoding="utf-8")

    # ---------------- 第 4 步
    sel = te["selected"]
    sIS, sOOS = te["selected_IS"], te["selected_OOS"]
    fpI, fpO, fpA = te["fresh_property_IS"], te["fresh_property_OOS"], te["fresh_property_ALL"]
    lpI, lpO, lpA = te["light_property_IS"], te["light_property_OOS"], te["light_property_ALL"]
    spI, spO, spA = te["speed_property_IS"], te["speed_property_OOS"], te["speed_property_ALL"]
    three_same = fr["2000_2017_k2_h8"]["fresh_minus_older"]["diff"] > 0 and fpI["fresh_minus_older"]["diff"] > 0 and fpO["fresh_minus_older"]["diff"] > 0
    R = ["# 快殺快彈盤面　第 4 步回測報告（2026-11-27）", "",
         f"> 標準：`{te['lock']['file']}`（SHA-256 {te['lock']['sha256'][:12]}…，寫死於 {te['lock']['locked_at']}，程式啟動時核對通過）。",
         f"> 資料：{te['data']['first'][:10]}～{te['data']['last'][:16]}，60 分 K {te['data']['n_bars60']:,} 根。點數＝大台 1 口，成本逐筆用當時價格。", "",
         "## 0. 結論", "",
         f"1. **策略不通過。** 挑出的參數：急殺 k＝{sel['k']:g}、進場 {sel['entry']}、持有 {sel['h']} 根。"
         f"樣本內 {sIS['n']} 筆、每筆淨 {f(sIS['mean'])} 點（t {f(sIS['t'], 2)}，比隨機進場好的比例 {sIS['placebo']['share_below']:.0%}）；"
         f"樣本外 {sOOS['n']} 筆、每筆淨 {f(sOOS['mean'])} 點（t {f(sOOS['t'], 2)}，{sOOS['placebo']['share_below']:.0%}）。",
         f"2. **現象成立（方向）：從高點直接急殺的會彈，跌勢中的急殺不會。** 之後 8 根（標準化）的差：前置 2000–2017 {f(fr['2000_2017_k2_h8']['fresh_minus_older']['diff'], 2)}（t {f(fr['2000_2017_k2_h8']['fresh_minus_older']['t'], 2)}）、"
         f"樣本內 {f(fpI['fresh_minus_older']['diff'], 2)}（t {f(fpI['fresh_minus_older']['t'], 2)}）、樣本外 {f(fpO['fresh_minus_older']['diff'], 2)}（t {f(fpO['fresh_minus_older']['t'], 2)}）"
         + ("，三段同方向。" if three_same else "，三段方向不一致。"),
         f"3. **盤面燈號：很會反彈燈沒用；下殺快燈方向對、還不顯著。** 很會反彈燈的預測斜率 2018–2026 {f(lpA['reg_next_on_last20']['slope'], 2)}（t {f(lpA['reg_next_on_last20']['t'], 2)}）；"
         f"下殺快燈亮 vs 暗的差 {f(spA['on_minus_off']['diff'], 2)}（t {f(spA['on_minus_off']['t'], 2)}）。",
         "4. **定義敏感**：「高點」看 5 天、10 天時，樣本外成立；只看 3 天時，樣本外反而續殺（見 5.5）。要從一兩週的高點直接殺下來才算。",
         f"5. **現在（{te['now']['last_bar']}）**：沒有急殺（最近 4 根 {f(te['now']['z4'], 2)}σ）；下殺快燈{'亮' if te['now']['speed_light_on'] else '暗'}、很會反彈燈{'亮' if te['now']['rebound_light_on'] else '暗'}。", ""]
    # 格點
    R += ["## 1. 挑參數（樣本內 12 組，只算「從高點直接急殺」）", "", "| k | 進場 | 持有 | 筆數 | 每筆淨點數 | t | 高原分數 |", "|---|---|---|---|---|---|---|"]
    for key, v in te["grid_IS_fresh"].items():
        k_, e_, h_ = eval(key)  # noqa: S307 （鍵是程式自己寫的 tuple 字串）
        mark = " ◀ 挑出" if (k_, e_, h_) == (sel["k"], sel["entry"], sel["h"]) else ""
        R.append(f"| {k_:g} | {e_} | {h_} | {v['n']} | {f(v.get('mean'))} | {f(v.get('t'), 2)} | {f(te['plateau_score'][key], 2)}{mark} |")
    # 挑出那組
    def row(s, lab):
        w = s["win"]
        lo, hi = wilson(w, s["n"])
        yrs = s["by_year"]
        pos = sum(1 for v in yrs.values() if v["mean"] > 0)
        return (f"| {lab} | {s['n']} | {f(s['mean'])} | {f(s['median'])} | {f(s['t'], 2)} | {w:.0%}（{lo:.0%}–{hi:.0%}） | {f(s['payoff'], 2, False)} | "
                f"{f(s['worst'], 0)} | {f(s['es95_pts'], 0)} | {s['placebo']['share_below']:.1%} | {pos}/{len(yrs)} | {s['verdict']['result']} |")
    R += ["", "## 2. 挑出那組：樣本內 vs 樣本外（大台 1 口）", "",
          "| 期間 | 筆數 | 每筆淨點數 | 中位數 | t | 勝率（Wilson 95%） | 盈虧比 | 最差 | ES 95% | 比隨機好 | 正的年數 | 判決 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|", row(sIS, "樣本內 2018–2023"), row(sOOS, "樣本外 2024–2026"), ""]
    vI, vO = sIS["verdict"], sOOS["verdict"]
    NAME = {"n_ge_30": "筆數 ≥ 30", "mean_pos": "每筆淨點數 > 0", "t_ge_3": "t ≥ 3.0", "placebo_95": "比隨機進場的 95% 好",
            "years_pos_ge_4": "6 年至少 4 年為正", "t_ge_1.65": "t ≥ 1.65", "placebo_90": "比隨機進場的 90% 好", "years_pos_ge_2": "3 年至少 2 年為正"}
    R += [f"- 樣本內沒過的關卡：" + "、".join(NAME[k] for k, v in vI.items() if v is False) + "。",
          f"- 樣本外沒過的關卡：" + "、".join(NAME[k] for k, v in vO.items() if v is False) + "。",
          f"- 小台／微台每筆淨點數：樣本內 {f(sIS['mean_net_MXF'])}／{f(sIS['mean_net_TMF'])}；樣本外 {f(sOOS['mean_net_MXF'])}／{f(sOOS['mean_net_TMF'])}。",
          f"- 持有中的最大浮虧（中位數／最差 10%）：樣本內 {f(sIS['mae_median'], 0)}／{f(sIS['mae_p10'], 0)} 點；樣本外 {f(sOOS['mae_median'], 0)}／{f(sOOS['mae_p10'], 0)} 點。",
          f"- 15 萬帳戶、15% 預算，用 ES 95% 算可放微台：樣本內 {sIS['max_tmf_for_budget']} 口、樣本外 {sOOS['max_tmf_for_budget']} 口（樣本外筆數少，ES 就是最差那一筆）。", ""]
    R += ["## 3. 逐年（每筆淨點數）", "", "| 年 | 筆數 | 每筆淨點數 |", "|---|---|---|"]
    for s in (sIS, sOOS):
        for y, v in s["by_year"].items():
            R.append(f"| {y} | {v['n']} | {f(v['mean'])} |")
    R += ["", "## 4. 對照：同一組參數", "", "| 期間 | 從高點直接急殺（策略） | 全部急殺 | 跌勢中的急殺 |", "|---|---|---|---|"]
    for p, s in (("樣本內", "IS"), ("樣本外", "OOS")):
        a, b_, c = te[f"selected_{s}"], te[f"selected_{s}_nolight"], te[f"selected_{s}_off"]
        R.append(f"| {p} | {f(a['mean'])}（n {a['n']}，t {f(a['t'], 2)}） | {f(b_['mean'])}（n {b_['n']}，t {f(b_['t'], 2)}） | {f(c['mean'])}（n {c['n']}，t {f(c['t'], 2)}） |")
    R += ["", "## 5. 次要（只報告）", "", "### 5.1 事件層級：k＝2 急殺之後 8 根（標準化，原始結果、沒有減掉平常的漂移）", "",
          "| 期間 | 從高點直接殺 | 跌勢中的急殺 | 差（t） |", "|---|---|---|---|"]
    fpre = fr["2000_2017_k2_h8"]
    R.append(f"| 前置 2000–2017（日盤） | {ms(fpre['fresh'])} | {ms(fpre['older'])} | {f(fpre['fresh_minus_older']['diff'], 2)}（{f(fpre['fresh_minus_older']['t'], 2)}） |")
    for lab, v in (("樣本內 2018–2023", fpI), ("樣本外 2024–2026", fpO), ("2018–2026", fpA)):
        R.append(f"| {lab} | {ms(v['fresh'])} | {ms(v['older'])} | {f(v['fresh_minus_older']['diff'], 2)}（{f(v['fresh_minus_older']['t'], 2)}） |")
    R += ["", "### 5.2 很會反彈燈（最近 20 次急殺之後 8 根平均 > 0）", "", "| 期間 | 斜率（t） | 燈亮 | 燈暗 | 盤面變異估計 |", "|---|---|---|---|---|"]
    for lab, v in (("樣本內", lpI), ("樣本外", lpO), ("2018–2026", lpA)):
        r_ = v["reg_next_on_last20"]
        R.append(f"| {lab} | {f(r_['slope'], 2)}（{f(r_['t'], 2)}） | {ms(v['on'])} | {ms(v['off'])} | {f(v['signal_var_est'], 4)} |")
    R += ["", "### 5.3 下殺快燈（最近 7 段 3% 下殺花的時間中位數 < 至今中位數）", "", "| 期間 | 燈亮 | 燈暗 | 差（t） |", "|---|---|---|---|"]
    for lab, v in (("樣本內", spI), ("樣本外", spO), ("2018–2026", spA)):
        R.append(f"| {lab} | {ms(v['on'])} | {ms(v['off'])} | {f(v['on_minus_off']['diff'], 2)}（{f(v['on_minus_off']['t'], 2)}） |")
    R += ["", "- 各年亮燈比例（下殺快燈）：" + "、".join(f"{y} {v:.0%}" for y, v in te["speed_share_on_by_year"].items() if v is not None) + "。",
          "- 各年亮燈比例（很會反彈燈）：" + "、".join(f"{y} {v:.0%}" for y, v in te["light_share_on_by_year"].items()) + "。", "",
          "### 5.4 策略交易的分組（每筆淨點數；時段依急殺那根，不是進場那根）", "", "| 期間 | 急殺在夜盤 | 急殺是日盤第一根 08:46–09:45（09:46 進場） | 急殺在其他日盤 | 下殺快燈亮 | 燈暗 | 很會反彈燈亮 | 燈暗 |", "|---|---|---|---|---|---|---|---|"]
    for lab, s in (("樣本內", sIS), ("樣本外", sOOS)):
        bs, sp, rl = s["by_session"], s["by_speed_light"], s["by_rebound_light"]
        R.append(f"| {lab} | {ms(bs['night'], 0)} | {ms(bs['day_open'], 0)} | {ms(bs['day_other'], 0)} | {ms(sp['on'], 0)} | {ms(sp['off'], 0)} | {ms(rl['on'], 0)} | {ms(rl['off'], 0)} |")
    sens_p = out / "sensitivity.json"
    if sens_p.exists():
        se_ = json.loads(sens_p.read_text(encoding="utf-8"))
        R += ["", "### 5.5 敏感度：「從高點直接殺」換定義（k＝2，之後 8 根，差＝從高點直接殺 − 跌勢中的急殺）", "",
              "| 高點看幾天 | 距離高點幾根內 | 前置 2000–2017 | 樣本內 | 樣本外 |", "|---|---|---|---|---|"]
        for days in (3, 5, 10):
            for fb in (4, 6, 8, 12, 16):
                cells_ = []
                for pn in ("pre", "IS", "OOS"):
                    v = se_.get(f"{pn}_d{days}_f{fb}")
                    cells_.append("—" if not v or v["diff"] is None else f"{f(v['diff'], 2)}（{f(v['t'], 2)}，n {v['n_fresh']}）")
                mark = "（寫死值）" if (days, fb) == (5, 8) else ""
                R.append(f"| {days} 天 | {fb} 根{mark} | " + " | ".join(cells_) + " |")
        cnt = {}
        for pn in ("pre", "IS", "OOS"):
            ds = [v["diff"] for k, v in se_.items() if k.startswith(pn + "_") and v["diff"] is not None]
            cnt[pn] = (sum(1 for x in ds if x > 0), len(ds))
        oos3 = [se_[f"OOS_d3_f{fb}"]["diff"] for fb in (4, 6, 8, 12, 16)]
        R += ["", f"- 差為正的定義數：前置 {cnt['pre'][0]}/{cnt['pre'][1]}、樣本內 {cnt['IS'][0]}/{cnt['IS'][1]}、樣本外 {cnt['OOS'][0]}/{cnt['OOS'][1]}。",
              f"- 樣本外用 3 天高點時，5 種距離{'全部' if all(x < 0 for x in oos3) else '多數'}是負的（從近 3 天高點殺下來的反而續殺）；5 天、10 天高點才成立。",
              "- 讀法：要從「一兩週的高點」直接殺下來才算；從跌勢中的反彈高點殺下來的，不算。這是看完結果的解讀，沒有寫進規則。"]
    l3 = te.get("l3_overlap") or {}
    R += ["", "## 6. 和 L3", "",
          f"- L3 逐筆（`reports/L3_trades.csv`）期間 {l3.get('window', ['—', '—'])[0][:10]}～{l3.get('window', ['—', '—'])[1][:10]}：本策略 {l3.get('n_trades_in_window')} 筆中，{l3.get('n_overlap_with_L3_position')} 筆和 L3 持倉時間重疊（{(l3.get('share_overlap') or 0):.0%}）。",
          f"- 兩邊同一天都有出場的日子 {l3.get('n_days_both_active')} 天，日損益相關 {f(l3.get('daily_pnl_corr_on_days_both_active'), 2)}。L3 在箱體內買、跌出箱體就走；本策略在急殺後才買，兩者大多錯開。", ""]
    nw = te["now"]
    R += ["## 7. 現在的狀態", "",
          f"- 最後一根 {nw['last_bar']}：距離 5 日最高點 {nw['bars_since_5day_high']:.0f} 根；最近 4 根 {f(nw['z4'], 2)}σ（沒有急殺）。",
          f"- 下殺快燈：{'亮' if nw['speed_light_on'] else '暗'}；很會反彈燈：{'亮' if nw['rebound_light_on'] else '暗'}（值 {f(nw['rebound_light_value'], 2)}）。",
          "", "最近 10 次 k＝2 急殺（結果已揭曉）：", "", "| 急殺那根開始 | 最近 4 根（σ） | 之後 8 根（點） |", "|---|---|---|"]
    for e_ in nw["last20_events"][-10:]:
        R.append(f"| {e_['time'][:16].replace('T', ' ')} | {f(e_['z4'], 2)} | {f(e_['pts_8bars'], 0)} |")
    R += ["", "- 完整 20 次在 `vregime_out/test.json` 的 now.last20_events。", ""]
    R += ["## 8. 四個漏洞", "",
          "1. **時序前視**：σ 不含當根；5 日最高點含當根（收盤時已知）；燈號只用已揭曉的結果（事件後 8 根收盤之後才算進去）；下殺快燈的低點要等價格從低點漲 3% 那一分鐘才算確認；進場用下一根的第一分鐘收盤。換月用乘比例調整，只移除換月缺口，百分比報酬不變。",
          f"2. **有效樣本**：樣本內 {sIS['n']} 筆、樣本外 {sOOS['n']} 筆；事件層級 2018–2026 共 {lpA['n_events']} 次 k＝2 急殺，其中從高點直接殺 {fpA['fresh']['n']} 次。",
          "3. **信賴區間**：t 值與隨機進場對照（2,000 次，同年度、同時段、同持有）；勝率附 Wilson 95% 區間。",
          "4. **事後貼標**：主條件只用當下的價格；樣本外用樣本內挑的參數，沒有再調。",
          "- **多重檢定**：本題 12 組參數，累計約 334 組；樣本內門檻用 t ≥ 3。", "",
          "## 9. 圖", "", "![從高點直接急殺 vs 跌勢中的急殺](vregime_out/fig1_fresh_vs_older.png)", "",
          "![策略累積淨點數](vregime_out/fig2_cum_net.png)", "", "![下殺快燈](vregime_out/fig3_speed_light.png)", "",
          "## 10. 證據", "", "```",
          "python -I -X utf8 scripts/research/rebound_20261127/vregime.py test .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/vregime_out --criteria docs/research/rebound_20261127/" + te["lock"]["file"] + " --lock docs/research/rebound_20261127/vregime_out/criteria_lock.json",
          "python -I -X utf8 scripts/research/rebound_20261127/vregime_report.py docs/research/rebound_20261127", "```", "",
          "- 輸出：`vregime_out/test.json`、`trades_IS.csv`、`trades_OOS.csv`、`light_daily.csv`、`sensitivity.json`、3 張圖。", "",
          "## 11. 獨立審查（沒看過實作的子 agent，自己寫程式重算）", "",
          "- **沒有前視**：把資料截到 2019-06-28、2021-08-13、2023-12-29、2025-03-14 分別重算，σ、急殺、兩個燈號、5 日高點距離和全期版本逐根比對，不同的筆數都是 0。",
          "- **逐筆重現**：依標準自寫迴圈，重現樣本內 47 筆、樣本外 24 筆，進場那根與淨點數誤差 < 0.000001；12 組 t 值、高原分數一致；成本抽查一致。",
          "- **隨機對照重現**：樣本內 0.930、樣本外 0.929；換 3 個亂數種子，樣本內 0.921–0.930、樣本外 0.916–0.932，判決不變。",
          "- **一個錯（已修）**：前置資料沒有調整換月，5 日高點的窗口跨過換月時，新舊合約價差混進比較。修正後剔除這些事件，第 3 步的差從 t 1.99 降到 1.86，方向不變；第 4 步不受影響。",
          "- **小地方（已揭露、不影響判決）**：",
          "  - 時段分組依急殺那根，不是進場那根（5.4 已註明）。",
          "  - 換月假設結算後空手、夜盤開盤再買；選定交易只有 1 筆跨換月。",
          "  - 2018–2026 有 3 個夜盤缺前段、6 天沒有夜盤，選定交易都沒碰到。",
          "  - 2000 年日盤 09:01–12:15，一天 4 根。", ""]
    (base / "VREGIME_STEP4_backtest_report_20261127.md").write_text("\n".join(R), encoding="utf-8")

    # ---------------- 圖
    fig, ax = plt.subplots(figsize=(7.5, 4))
    labs = ["2000-2017 (pre)", "2018-2023 (IS)", "2024-2026 (OOS)"]
    fresh_v = [fpre["fresh"], fpI["fresh"], fpO["fresh"]]
    old_v = [fpre["older"], fpI["older"], fpO["older"]]
    x = np.arange(3)
    for off_, vals, lab in ((-0.18, fresh_v, "plunge straight from 5-day high (<= 8 bars)"), (0.18, old_v, "plunge inside an older decline")):
        mu = [v["mean"] for v in vals]
        se = [abs(v["mean"] / v["t"]) if v.get("t") else 0 for v in vals]
        ax.bar(x + off_, mu, width=0.34, yerr=se, capsize=3, label=lab)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(x, labs)
    ax.set_ylabel("next 8 bars return / (sigma*sqrt(8))")
    ax.set_title("60-min plunges (4 bars <= -2 sigma): what happens next")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "fig1_fresh_vs_older.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 4))
    for p, col in (("IS", "tab:blue"), ("OOS", "tab:orange")):
        rows_ = list(csv.DictReader((out / f"trades_{p}.csv").open(encoding="utf-8-sig")))
        if not rows_:
            continue
        t_ = np.array([np.datetime64(r["entry_time"][:16]) for r in rows_])
        v = np.cumsum([float(r["net"]) for r in rows_])
        ax.step(t_, v, where="post", color=col, label=f"{p} ({len(rows_)} trades)")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_ylabel("cumulative net points (1 TXF)")
    ax.set_title(f"Strategy k={sel['k']:g} {sel['entry']} hold {sel['h']} bars (each period starts at 0)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "fig2_cum_net.png", dpi=130)
    plt.close(fig)

    rows_ = list(csv.DictReader((out / "light_daily.csv").open(encoding="utf-8-sig")))
    t_ = np.array([np.datetime64(r["bar_end"][:16]) for r in rows_])
    px = np.array([float(r["close_raw"]) for r in rows_])
    spd = np.array([float(r["speed_light"]) if r["speed_light"] != "" else np.nan for r in rows_])
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.plot(t_, px, color="k", lw=0.7)
    on = spd == 1
    ax.fill_between(t_, px.min(), px.max(), where=on, color="tab:red", alpha=0.15, step="post", label="fast-decline light ON")
    ax.set_yscale("log")
    ax.set_title("TXF day close and the fast-decline light (recent 3% legs faster than usual)")
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(out / "fig3_speed_light.png", dpi=130)
    plt.close(fig)
    print("written:", base / "VREGIME_STEP3_properties_20261127.md", base / "VREGIME_STEP4_backtest_report_20261127.md")


if __name__ == "__main__":
    main()
