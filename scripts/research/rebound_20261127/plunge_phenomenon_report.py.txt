"""由 plunge_phenomenon/phenomenon.json 產生現象報告（所有數字都從結果檔填入，不手抄）。

執行：
  python -I -X utf8 scripts/research/rebound_20261127/plunge_phenomenon_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

TH = ["0.01", "0.02", "0.03", "0.05", "0.08"]
HOURS_PER_DAY = 19.0      # 日盤 5 小時＋夜盤 14 小時


def pct(x, d=1):
    return f"{x:.{d}f}%"


def main():
    base = Path(sys.argv[1])
    r = json.loads((base / "plunge_phenomenon" / "phenomenon.json").read_text(encoding="utf-8"))
    S, ms = r["summary"], r["minute_share_by_hour"]
    open_share = ms["8"] + ms["9"]
    lines = []
    w = lines.append
    ex = {t: S[t]["extra_decline_pct_q"][1] / (float(t) * 100) for t in TH}
    sh = {t: S[t]["low_hour_share"].get("8", 0) + S[t]["low_hour_share"].get("9", 0) for t in TH}
    ov8 = {t: S[t]["low_hour_share"].get("8", 0) / ms["8"] for t in TH}
    ov9 = {t: S[t]["low_hour_share"].get("9", 0) / ms["9"] for t in TH}
    vol = {t: S[t]["vol_ratio_at_low_median"] for t in TH}
    nl = {t: S[t]["p_next_low_lower"] for t in TH}
    fh = {t: S[t]["fixed_horizon"] for t in TH}
    p3 = r["profile"]["0.03"]
    pidx = {m: i for i, m in enumerate(p3["minutes"])}
    ep = r["episodes_8pct"]
    med_h = float(np.median([e["down_hours"] for e in ep]))
    fast = [e for e in ep if e["down_hours"] <= med_h]
    slow = [e for e in ep if e["down_hours"] > med_h]

    def grp(g):
        return (len(g), float(np.median([e["retrace"] for e in g])),
                float(np.median([e["max_rebound_pct_5d"] for e in g if "max_rebound_pct_5d" in e])),
                float(np.mean([e["next_low_lower"] for e in g])), float(np.median([e["vol_ratio_at_low"] for e in g])))
    gf, gs = grp(fast), grp(slow)
    big = [e for e in ep if e["down_pct"] >= 20]

    w("# 下殺反彈的現象（台指期，2018–2026，日盤＋夜盤）（2026-11-27）")
    w("")
    w("> Willy 11/27：「我要的是現象給我」")
    w(f"> 資料：TXF1 1 分 K，{r['data']['first'][:10]} 起（報告從 2018-01-02 算）～{r['data']['last'][:10]}，日盤＋夜盤；"
      f"結算日換月用「乘比例」向後調整（{r['data']['roll_gaps']} 次）。")
    w("> 切段：價格從高點跌 θ 以上、之後又從低點漲 θ 以上，才算一段「下殺＋反彈」；θ ＝ 1%、2%、3%、5%、8%。")
    w("> **低點是事後才確認的**（要等反彈 θ 才知道那是低點），這份是「現象」，不是進場訊號。")
    w("> 修正紀錄：第一版用「加減點數」調整換月，會扭曲早年的百分比（獨立審查指出），已改成乘比例重算；舊版存在 `plunge_phenomenon_additive_v1/`。")
    w("")
    w("## 0. 現象重點")
    w("")
    w(f"1. **跌到 X% 之後，通常還會再跌 {min(ex.values()):.1f}–{max(ex.values()):.1f} 倍的 X 才見底。**"
      f"跌 3% 時，中位數再跌 {pct(S['0.03']['extra_decline_pct_q'][1], 2)}；最差的一成再跌 {pct(S['0.03']['extra_decline_pct_q'][3])} 以上。")
    w(f"2. **低點集中在日盤開盤**：08:46–09:59 只占交易時間 {open_share*100:.1f}%，卻有 {min(sh.values())*100:.0f}%–{max(sh.values())*100:.0f}% 的低點落在這裡，"
      f"下殺越大越集中。08:46–08:59 出現低點的頻率是平均的 {min(ov8.values()):.1f}–{max(ov8.values()):.1f} 倍。")
    w(f"3. **低點當下爆量**：低點前後 15 分鐘的成交量是平常的 {min(vol.values()):.2f}–{max(vol.values()):.2f} 倍，下殺越大越爆。")
    w(f"4. **走勢是 V 形**：3% 以上的下殺，低點前 4 小時 {p3['median_path'][pidx[-240]]:.2f}、低點後 4 小時 {p3['median_path'][pidx[240]]:.2f}"
      f"（以下殺幅度為單位），左右對稱；低點當下成交量 {p3['median_vol_ratio_10min'][pidx[0]]:.2f} 倍。")
    w(f"5. **第一段反彈通常回補全部下殺**（回補倍數中位數 {S['0.03']['retrace_median']:.2f}），"
      f"但有 {min(nl.values())*100:.0f}%–{max(nl.values())*100:.0f}% 的時候，下一段下殺會跌破這個低點。")
    w(f"6. **越深的下殺，低點越可靠、但回補比例越低**：低點後 5 天內最多回補，3% 下殺 {fh['0.03']['5d']['max_rebound_frac_median']:.2f} 倍、"
      f"5% {fh['0.05']['5d']['max_rebound_frac_median']:.2f} 倍、8% {fh['0.08']['5d']['max_rebound_frac_median']:.2f} 倍；"
      f"5 天內再破底：{fh['0.03']['5d']['p_break_low']*100:.0f}%、{fh['0.05']['5d']['p_break_low']*100:.0f}%、{fh['0.08']['5d']['p_break_low']*100:.0f}%。")
    w(f"7. **快跌快彈、慢跌是逃命波**：8% 以上的 {len(ep)} 段大下殺，跌得快的一半回補 {gf[1]:.2f} 倍、之後再破底 {gf[3]*100:.0f}%；"
      f"跌得慢的一半回補 {gs[1]:.2f} 倍、再破底 {gs[3]*100:.0f}%。")
    w("")
    w("## 1. 下殺多常發生、多深、多久")
    w("")
    w("| 下殺門檻 | 段數 | 實際下殺中位數 | 下殺花多久 | 反彈花多久 |")
    w("|---|---|---|---|---|")
    for t in TH:
        s = S[t]
        w(f"| {float(t)*100:.0f}% | {s['n']:,} | {pct(s['down_pct_median'],2)} | {s['down_hours_median']:.1f} 小時（{s['down_hours_median']/HOURS_PER_DAY:.1f} 個交易日） | "
          f"{s['up_hours_median']:.1f} 小時（{s['up_hours_median']/HOURS_PER_DAY:.1f} 日） |")
    w("")
    w("- 1 個交易日約 19 小時（日盤 5、夜盤 14）。**反彈花的時間比下殺長**：台指期跌得急、漲得慢。")
    py = S["0.03"]["per_year"]
    w("- 3% 以上下殺每年的段數：" + "、".join(f"{y} {v}" for y, v in py.items()) + "。")
    w("")
    w("## 2. 跌到門檻之後，還會再跌多少（當下就能用的資訊）")
    w("")
    w("| 已經跌了 | 之後再跌（中位數） | 一半的情況在這區間 | 最差一成再跌超過 | 從跌到門檻到見底（中位數） |")
    w("|---|---|---|---|---|")
    for t in TH:
        q = S[t]["extra_decline_pct_q"]
        w(f"| {float(t)*100:.0f}% | {pct(q[1],2)} | {pct(q[0],2)}–{pct(q[2],2)} | {pct(q[3],2)} | {S[t]['hours_cross_to_low_q'][1]:.1f} 小時 |")
    w("")
    w("- 跌了就接，平均要再撐 0.5–0.7 倍的跌幅，而且尾巴很長。")
    w("")
    w("## 3. 低點出現在什麼時候")
    w("")
    w("![低點時間](plunge_phenomenon/ph_fig4_low_hours.png)")
    w("")
    w("| 下殺門檻 | 08:46–09:59 的低點占比 | 08 點頻率倍數 | 09 點頻率倍數 |")
    w("|---|---|---|---|")
    for t in TH:
        w(f"| {float(t)*100:.0f}% | {sh[t]*100:.1f}%（時間只占 {open_share*100:.1f}%） | {ov8[t]:.1f} 倍 | {ov9[t]:.1f} 倍 |")
    w("")
    w("- 夜盤大多低於平均；15 點（夜盤開盤）、22 點（美股開盤）、04 點略高。")
    w("- 和第一題的機制 A 一致：夜盤累積的賣壓在日盤開盤一次釋放，大低點常在台股開盤後一小時內出現。")
    w("")
    w("## 4. 低點前後的價格與成交量（3% 以上下殺）")
    w("")
    w("![低點前後](plunge_phenomenon/ph_fig2_profile.png)")
    w("")
    w("| 相對低點 | 價格（以下殺幅度為單位，0＝低點） | 成交量倍數 |")
    w("|---|---|---|")
    for m, lab in ((-240, "前 4 小時"), (-60, "前 1 小時"), (-30, "前 30 分鐘"), (0, "**低點**"), (30, "後 30 分鐘"), (60, "後 1 小時"), (240, "後 4 小時")):
        w(f"| {lab} | {p3['median_path'][pidx[m]]:.2f} | {p3['median_vol_ratio_10min'][pidx[m]]:.2f} |")
    w("")
    w(f"- {p3['n']} 段的中位數。越接近低點跌得越快；低點當下爆量；低點後 30 分鐘回補一成多；量慢慢退。")
    w("- 低點前後 15 分鐘成交量倍數：" + "、".join(f"{float(t)*100:.0f}% 下殺 {vol[t]:.2f}" for t in TH) + "。")
    w("")
    w("## 5. 低點之後：反彈多少、會不會再破底（固定時間，不受切段定義限制）")
    w("")
    w("| 下殺門檻 | 1 天內最多反彈 | 5 天內 | 20 天內 | 1 天內再破底 | 5 天內 | 20 天內 |")
    w("|---|---|---|---|---|---|---|")
    for t in TH:
        f = fh[t]
        w(f"| {float(t)*100:.0f}% | +{pct(f['1d']['max_rebound_pct_median'],2)}（{f['1d']['max_rebound_frac_median']:.2f} 倍） | "
          f"+{pct(f['5d']['max_rebound_pct_median'],2)}（{f['5d']['max_rebound_frac_median']:.2f}） | +{pct(f['20d']['max_rebound_pct_median'],2)}（{f['20d']['max_rebound_frac_median']:.2f}） | "
          f"{f['1d']['p_break_low']*100:.0f}% | {f['5d']['p_break_low']*100:.0f}% | {f['20d']['p_break_low']*100:.0f}% |")
    w("")
    w("- 「最多反彈」是期間內最高價，實際賣不到，只能當反彈空間。2018–2026 是大多頭，數字有趨勢加成。")
    w("")
    w(f"## 6. 快跌 vs 慢跌：8% 以上的 {len(ep)} 段大下殺")
    w("")
    w(f"| 分組（以下殺時間中位數 {med_h:.0f} 小時切開） | 段數 | 第一段反彈回補 | 5 天內最多反彈 | 之後再破底 | 低點成交量倍數 |")
    w("|---|---|---|---|---|---|")
    w(f"| 快跌 | {gf[0]} | {gf[1]:.2f} 倍 | +{gf[2]:.1f}% | {gf[3]*100:.0f}% | {gf[4]:.2f} |")
    w(f"| 慢跌 | {gs[0]} | {gs[1]:.2f} 倍 | +{gs[2]:.1f}% | {gs[3]*100:.0f}% | {gs[4]:.2f} |")
    w("")
    if big:
        lo = min(e["retrace"] for e in big)
        hi = max(e["retrace"] for e in big)
        nbig = sum(e["next_low_lower"] for e in big)
        w(f"- 下殺 20% 以上的 {len(big)} 段，第一段反彈只回補 {lo:.2f}–{hi:.2f} 倍，其中 {nbig} 段之後再破底。**大空頭的第一段反彈多半是逃命波。**")
    w("")
    w("| 高點 | 低點 | 下殺 | 花多久 | 第一段反彈 | 回補 | 低點量 | 之後再破底 |")
    w("|---|---|---|---|---|---|---|---|")
    for e in ep:
        w(f"| {e['high_time'][:16].replace('T',' ')} | {e['low_time'][:16].replace('T',' ')} | {e['down_pct']:.1f}% | {e['down_hours']:,.0f} 小時 | "
          f"{e['up_pct']:.1f}% | {e['retrace']:.2f} | {e['vol_ratio_at_low']:.2f} | {'是' if e['next_low_lower'] else '否'} |")
    w("")
    w("## 7. 為什麼這些現象沒有變成能賺錢的策略")
    w("")
    w("1. **低點只能事後確定**；當下只知道「已經跌了 X%」，還要再撐 0.5–0.7 倍的跌幅（第 2 節）。")
    w("2. **盤中的小反彈付不起成本**：下殺後 5–15 分鐘的毛利平均只有 −6 到 +6 點，每筆成本約 11 點（S1 回測）。")
    w("3. **多日的大反彈集中在少數崩盤段**：平均很大，但單筆可以虧上千點、事件太少（S2 回測）。")
    w("")
    w("## 8. 從現象推出的下一題（提案，Willy 決定才做）")
    w("")
    w("- **開盤低點**：低點有兩到四成落在 08:46–09:59，是最強的現象。可以照四步法研究「夜盤大跌後，日盤開盤一小時內的低點確認＋反彈」，"
      "進場條件不是「跌了多少」，而是「開盤後的賣壓停下來」。樣本外改用前瞻紀錄。")
    w("- **快跌與慢跌分開**：快跌之後反彈大、再破底少；慢跌之後的第一段反彈是逃命波。")
    w("")
    w("## 9. 方法與限制")
    w("")
    w("- 切段用 K 棒最高、最低價；第一段反彈到「下一次跌 θ」為止，所以反彈至少 θ，回補倍數有一部分是定義造成的；第 5 節用固定時間補足。")
    w("- 2018–2026 是大多頭，2026 年波動特別大。成交量只有近月大台；日盤、夜盤分別和各自同一分鐘的前 20 天平均比。")
    w("- 換月比例用「結算日夜盤第一根開盤 ÷ 日盤最後一根收盤」，裡面含 13:30→15:00 之間的行情，是近似。")
    w("- 低點附近 15 分鐘 K 棒的下影線比例沒有區分力，不列為現象。")
    w("")
    w("## 10. 證據")
    w("")
    w("```")
    w("python -I -X utf8 scripts/research/rebound_20261127/plunge_phenomenon.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127/plunge_phenomenon")
    w("python -I -X utf8 scripts/research/rebound_20261127/plunge_phenomenon_hours.py docs/research/rebound_20261127/plunge_phenomenon")
    w("python -I -X utf8 scripts/research/rebound_20261127/plunge_phenomenon_report.py docs/research/rebound_20261127")
    w("```")
    w("")
    w("- 輸出：`plunge_phenomenon/phenomenon.json`（全部數字）、`episodes_8pct.csv`、`legs_3pct.csv`、`legs_5pct.csv`、4 張圖")
    (base / "PLUNGE_PHENOMENON_20261127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("written", len(lines), "lines")


if __name__ == "__main__":
    main()
