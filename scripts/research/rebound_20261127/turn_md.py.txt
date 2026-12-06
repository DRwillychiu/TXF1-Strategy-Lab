"""把 turn_out/feat_summary.json 寫成 REBOUND_TURN_20261128.md（數字全部來自程式輸出）。
執行：python -I -X utf8 scripts/research/rebound_20261127/turn_md.py docs/research/rebound_20261127
"""
import json, sys
from pathlib import Path

base = Path(sys.argv[1]); S = json.loads((base / "turn_out" / "feat_summary.json").read_text(encoding="utf-8"))
TF = ["5", "15", "30", "45", "60"]; P = S["prof"]
def rg(k, gs=("all_s", "all_f"), f="{:.1f}"):
    v = [P[t][g][k] for t in TF for g in gs if g in P[t]]; return f"{f.format(min(v))}–{f.format(max(v))}"
allf = [r for t in TF for r in S["feat"][t]]
L = ["# 反彈前後的變化（2026-11-28，只描述）", "",
     "## 總結論", "**低點那一分鐘量和振幅最大、賣壓轉弱、出現下影線；但「之後被跌破的假底」在確認之前長得一模一樣，分得出來的差別都在確認之後才出現。**",
     f"- 量：低點前 30～60 分鐘約平常 {rg('vol_-60_-31')} 倍，低點那分鐘 {rg('vol_0')} 倍（5 週期、多空盤整的高峰都在低點那分鐘），之後退量。",
     f"- 振幅：低點那分鐘 {rg('rng_0')} 倍。",
     f"- 上漲 K 的量占比：低點前 10 分 {rg('up_-10_-1', f='{:.0%}')}，低點那根 {rg('up_0', f='{:.0%}')}；收盤位置 {rg('clv_0', f='{:.2f}')}（前 10 分 {rg('clv_-10_-1', f='{:.2f}')}）。",
     f"- 確認之後：守住的低點後 10 分上漲量占 {rg('up_1_10', ('all_s',), '{:.0%}')}，假底 {rg('up_1_10', ('all_f',), '{:.0%}')}；5K、15K 假底的量與振幅 30～60 分後仍偏高。",
     f"- 空頭：低點前振幅已是平常 {rg('rng_-60_-31', ('bear_s','bear_f'))} 倍（多頭 {rg('rng_-60_-31', ('bull_s','bull_f'))}），低點量較小（{rg('vol_0', ('bear_s','bear_f'))} vs {rg('vol_0', ('bull_s','bull_f'))}）。",
     f"- 確認當下 17 個特徵 × 5 週期 = 85 次檢定：{sum(r['pass'] for r in allf)} 個通過（|z|≥3.24 且 2025–26 同向）；最大 |z| {max(abs(r['z']) for r in allf):.2f}。",
     "", "## 方法", "- 樣本：sequence.py 的反彈確認（低點彈 D1/4），結果非 none 者；成功＝先漲 D1/2，假底＝先破低。",
     "- 平常＝同盤別、同一分鐘前 20 個交易日中位數；跨盤別的分鐘不計。",
     "- 特徵分 5 組，切點只用 2018–24；2025–26 套同切點；z 用日期叢集 bootstrap 1000 次。",
     "- 未研究（資料沒有，待確認）：委買委賣、大單、外資未平倉、選擇權 IV／PCR、期現價差。", "",
     "## 軌跡摘要（守住 / 假底）", "| 週期 | 群 | n | 前60–31量 | 前10量 | 低點量 | 後1–10量 | 後31–60量 | 低點振幅 | 後31–60振幅 | 前10上漲量 | 後1–10上漲量 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
for t in TF:
    for g in ("all", "bull", "bear", "range"):
        for r_ in ("s", "f"):
            d = P[t].get(f"{g}_{r_}")
            if d:
                L.append(f"| {t}K | {g}_{r_} | {d['n']} | {d['vol_-60_-31']} | {d['vol_-10_-1']} | {d['vol_0']} | {d['vol_1_10']} | {d['vol_31_60']} | {d['rng_0']} | {d['rng_31_60']} | {d['up_-10_-1']:.0%} | {d['up_1_10']:.0%} |")
L += ["", "## 確認當下特徵（最高 1/5 − 最低 1/5，成功率比隨機多出的百分點）", "| 特徵 | 週期 | 5 組（18–24） | 5 組（25–26） | 差 18–24 | 差 25–26 | z | 通過 |", "|---|---|---|---|---|---|---|---|"]
for r in sorted(allf, key=lambda r: -abs(r["z"])):
    L.append(f"| {r['f']} | {r['T']}K | {r['ins']} | {r['oos']} | {r['sp_in']} | {r['sp_oos']} | {r['z']} | {'是' if r['pass'] else '否'} |")
L += ["", "## 行情別成功率（比隨機多出，百分點）", "| 週期 | 多頭 | 空頭 | 盤整 |", "|---|---|---|---|"]
for t in TF:
    b = S["by_reg"][t]; L.append(f"| {t}K | {b['多頭']['edge']:+} (n {b['多頭']['n']}) | {b['空頭']['edge']:+} (n {b['空頭']['n']}) | {b['盤整']['edge']:+} (n {b['盤整']['n']}) |")
L += ["", "程式：turn_profile.py、turn_report.py、turn_md.py（各附 .txt）；輸出 turn_out/。"]
(base / "REBOUND_TURN_20261128.md").write_text("\n".join(L), encoding="utf-8"); print("ok", len(L))
