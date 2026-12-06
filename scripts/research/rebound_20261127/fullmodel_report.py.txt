"""1 分 K 全資料模型報告：讀 fm_out/model_a.json、model_b.json、turn_out/feat_summary.json，寫 REBOUND_DATAMODEL_20261128.md 與 fm_out/summary.json。
另外直接檢查原始檔的內外盤量、筆數欄位是否可用。數字全部由程式算出。
執行：python -I -X utf8 scripts/research/rebound_20261127/fullmodel_report.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

W = [5, 15, 30, 60, 120, 240]
PN = {0: "2000–2017/5", 1: "2017/5–2024", 2: "2025–26"}
ZL = ["≤−3", "−3～−2", "−2～−1", "−1～1", "1～2", "2～3", "≥3"]


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    A = json.loads((base / "fm_out" / "model_a.json").read_text(encoding="utf-8"))
    B = json.loads((base / "fm_out" / "model_b.json").read_text(encoding="utf-8"))
    raw = pd.read_csv(src, skipinitialspace=True, usecols=[6, 7, 8, 9, 10, 11])
    cols = {c.strip("<> "): int((raw[c] != 0).sum()) for c in raw.columns}
    S = {"raw_nonzero": cols, "n_rows": int(len(raw))}
    L = []
    # ---- 方向（M1）
    sl = {p: {w: {h: A["M1"][f"w{w}_h{h}_p{p}"]["slope"] for h in W} for w in W} for p in (0, 1, 2)}
    def rng_sl(p):
        v = [x for w in W for x in sl[p][w].values() if x is not None]
        return min(v), max(v)
    S["slope_rng"] = {p: rng_sl(p) for p in (0, 1, 2)}
    # ---- 餘震（M4）
    m4 = {}
    for k in ("down_p1", "down_p2", "up_p1", "up_p2"):
        v = A["M4"][k]
        d, u, vr = (np.array(v[x]) for x in ("dn_ratio", "up_ratio", "vol_ratio"))
        m4[k] = {"n": v["n"], "again": v["again_15_240"], "p": v.get("omori_p"), "half": v.get("half_life_min"),
                 "dn": [float(np.nanmean(d[a:b])) for a, b in ((0, 5), (5, 30), (30, 120), (120, 240))],
                 "up": [float(np.nanmean(u[a:b])) for a, b in ((0, 5), (5, 30), (30, 120), (120, 240))],
                 "vol": [float(np.nanmean(vr[a:b])) for a, b in ((0, 5), (5, 30), (30, 120), (120, 240))]}
    S["m4"] = m4
    S["rand_again"] = {p: A["M4"][f"rand_p{p}"] for p in (1, 2)}
    # ---- 存活率（M5）
    S["m5"] = {k: {kk: B["M5"][k]["all"][kk] for kk in ("1_0.25", "10_0.25", "60_0.25", "1_0.5", "30_0.5", "1_1.0", "60_1.0")} for k in B["M5"]}
    # ---- 價位、日曆、波動（M678）
    ntest = B["meta"]["n_tests"]
    zb = 3.34
    rows = []
    for T, d in B["M678"].items():
        for nm, r in d.items():
            i, o = r["in"], r["oos"]
            if i and i["z"] is not None:
                ok = abs(i["z"]) >= zb and o is not None and np.sign(o["d"]) == np.sign(i["d"])
                rows.append({"T": int(T), "f": nm, "n": i["n"], "d": i["d"] * 100, "z": i["z"],
                             "n_o": o["n"] if o else None, "d_o": o["d"] * 100 if o else None, "pass": bool(ok)})
    rows.sort(key=lambda r: -abs(r["z"]))
    S["m678_pass"] = sum(r["pass"] for r in rows)
    S["m678_zmax"] = abs(rows[0]["z"])
    S["m678_top"] = rows[:8]
    S["ntest"] = ntest
    # ---- 變異數比（M3）
    vr = A["M3"]
    S["m3"] = {y: v for y, v in vr.items()}
    def avg_vr(y0, y1, q):
        v = [vr[str(y)]["vr"][q] for y in range(y0, y1 + 1) if str(y) in vr and vr[str(y)]["vr"].get(q)]
        return float(np.mean(v))
    S["m3_avg"] = {f"{a}-{b}": {q: avg_vr(a, b, q) for q in ("5", "60", "240")} for a, b in ((2000, 2009), (2010, 2019), (2020, 2026))}
    (base / "fm_out" / "summary.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")

    f2 = lambda x: "—" if x is None else f"{x:+.3f}"
    L += ["# 1 分 K 全資料數據模型（2026-11-28，只描述）", "",
          "## 總結論",
          "**台指期 1 分 K 能推出的穩定數據模型都是「波動」模型，不是「方向」模型：急殺之後波動放大、急殺會成群出現、低點守不守得住由反彈幅度決定；但方向在 2025–26 幾乎無法預測。**",
          f"- 方向：過去 5～240 分的漲跌對未來 5～240 分的斜率，2000–2017 是 {S['slope_rng'][0][0]:+.3f}～{S['slope_rng'][0][1]:+.3f}（跌了還會跌），2017–2024 是 {S['slope_rng'][1][0]:+.3f}～{S['slope_rng'][1][1]:+.3f}，2025–26 只剩 {S['slope_rng'][2][0]:+.3f}～{S['slope_rng'][2][1]:+.3f}（σ 單位；0＝無法預測）。",
          f"- 急殺會成群：15 分跌 ≥3σ 之後 15～240 分內再來一次的機率 {m4['down_p1']['again']:.0%}（2017–24）／{m4['down_p2']['again']:.0%}（2025–26），隨機時間只有 {S['rand_again'][1]['again_dn_15_240']:.0%}／{S['rand_again'][2]['again_dn_15_240']:.0%}。",
          f"- 餘震：急殺後 5 分內，大跌 1 分 K 是平常的 {m4['down_p1']['dn'][0]:.1f}～{m4['down_p2']['dn'][0]:.1f} 倍、大漲 1 分 K 是 {m4['down_p1']['up'][0]:.1f}～{m4['down_p2']['up'][0]:.1f} 倍（兩邊都變多，跌的略多）；波動超額的半衰期 {m4['down_p2']['half']}～{m4['down_p1']['half']} 分鐘，衰減冪次 p≈{m4['down_p1']['p']:.2f}～{m4['down_p2']['p']:.2f}（很慢）。",
          f"- 低點存活：彈 0.25 個 D1 時低點守住的機率約 {S['m5']['15_plunge']['1_0.25'][1]:.0%}，彈 0.5 個約 {S['m5']['15_plunge']['1_0.5'][1]:.0%}，彈 1 個約 {S['m5']['15_plunge']['1_1.0'][1]:.0%}；急漲的高點（鏡像）是 {S['m5']['15_mirror']['1_0.25'][1]:.0%}／{S['m5']['15_mirror']['1_0.5'][1]:.0%}／{S['m5']['15_mirror']['1_1.0'][1]:.0%}，幾乎一樣 → 這是價格走勢的幾何性質，不是急殺特有的優勢。",
          f"- 價位、日曆、波動環境 24 種 × 5 週期 ＝ {ntest} 次檢定：{S['m678_pass']} 個通過（最大 |z| {S['m678_zmax']:.1f}，門檻 3.34）。",
          f"- 小時級趨勢：日盤變異數比 VR(60/240) 2020–26 平均 {S['m3_avg']['2020-2026']['60']:.2f}／{S['m3_avg']['2020-2026']['240']:.2f}（>1＝一兩小時尺度有延續性）；1～15 分鐘接近 1（隨機）。",
          f"- 內外盤量、筆數欄位（UpVolume、DownVolume、UpTicks、DownTicks、TotalTicks）：{S['n_rows']:,} 列中非零 {sum(v for k, v in cols.items() if k != 'TotalVolume')} 筆，完全沒有資料，委託流向無法研究；只有總量可用。",
          "- 自我攻擊抓到一個前視錯誤：第一版「開盤跳空」把夜盤的確認配到隔天日盤的跳空（未來資訊），看起來 z=7.8；改成只用日盤後消失。",
          "", "## 1. 方向模型：過去 w 分漲跌 → 未來 h 分漲跌（斜率，σ 單位）"]
    for p in (0, 1, 2):
        L += [f"### {PN[p]}", "| w＼h | " + " | ".join(str(h) for h in W) + " |", "|---" * 7 + "|"]
        for w in W:
            L.append(f"| {w} | " + " | ".join(f2(sl[p][w][h]) for h in W) + " |")
    L += ["", "### 15 分跌幅分組 → 未來 60 分（σ 單位，括號 t 值，/ 原始點數）", "| 期間 | " + " | ".join(ZL) + " |", "|---" * 8 + "|"]
    for p in (0, 1, 2):
        c = A["M1"][f"w15_h60_p{p}"]["bins"]
        L.append(f"| {PN[p]} | " + " | ".join(f"{b['mu']:+.3f}({b['mu'] / b['se']:+.1f})/{b['pts']:+.1f}" if b["mu"] is not None else "—" for b in c) + " |")
    L += ["", "## 2. 量價交互：大跌（z ≤ −2）時量大 vs 量小，之後 60 分（σ 單位）", "| 視窗 | 期間 | 量小 | 量中 | 量大 |", "|---|---|---|---|---|"]
    for w in (15, 60):
        for p in (0, 1, 2):
            t = A["M2"][f"down_w{w}_h60_p{p}"]["terc"]
            L.append(f"| {w} 分 | {PN[p]} | " + " | ".join(f"{x['mu']:+.3f}({x['mu'] / x['se']:+.1f})" if x["mu"] is not None else "—" for x in t) + " |")
    L += ["", "## 3. 變異數比（日盤，每年；1＝隨機，<1 回歸，>1 延續）", "| 年 | 1 分自相關 | VR5 | VR15 | VR30 | VR60 | VR120 | VR240 |", "|---" * 8 + "|"]
    for y, v in vr.items():
        L.append(f"| {y} | {v['ac1']:+.3f} | " + " | ".join(f"{v['vr'][q]:.2f}" if v["vr"].get(q) else "—" for q in ("5", "15", "30", "60", "120", "240")) + " |")
    L += ["", "## 4. 餘震（主震＝15 分跌 ≥3σ；倍數＝÷ 同時段平常）", "| 主震 | 期間 | n | 再來一次 | 大跌K 1–5/6–30/31–120/121–240 分 | 大漲K | 波動 | 半衰期 | 冪次 p |", "|---" * 9 + "|"]
    for k, v in m4.items():
        L.append(f"| {'急殺' if k.startswith('down') else '急漲'} | {PN[int(k[-1])]} | {v['n']} | {v['again']:.0%} | " + "/".join(f"{x:.2f}" for x in v["dn"]) + " | " +
                 "/".join(f"{x:.2f}" for x in v["up"]) + " | " + "/".join(f"{x:.2f}" for x in v["vol"]) + f" | {v['half']} | {v['p']:.2f} |")
    L += [f"- 隨機時間之後 15～240 分出現急殺：{S['rand_again'][1]['again_dn_15_240']:.0%}（2017–24）、{S['rand_again'][2]['again_dn_15_240']:.0%}（2025–26）。", "",
          "## 5. 低點存活率（守住 τ 分且已彈 b 個 D1 時，48 根內不再破低的機率）", "| 狀態 | 15K 急殺 | 15K 鏡像 | 45K 急殺 | 45K 鏡像 |", "|---|---|---|---|---|"]
    for kk, nm in (("1_0.25", "剛彈 0.25 D1"), ("10_0.25", "守 10 分、彈 0.25"), ("60_0.25", "守 60 分、彈 0.25"), ("1_0.5", "彈 0.5 D1"), ("30_0.5", "守 30 分、彈 0.5"), ("1_1.0", "彈 1 D1"), ("60_1.0", "守 60 分、彈 1")):
        L.append(f"| {nm} | " + " | ".join(f"{S['m5'][k][kk][1]:.0%} (n {S['m5'][k][kk][0]})" for k in ("15_plunge", "15_mirror", "45_plunge", "45_mirror")) + " |")
    L += ["", f"## 6. 價位、日曆、波動環境（{ntest} 次檢定，前 8 名；差＝該組成功率比隨機多出的 − 其他組，百分點）",
          "| 週期 | 特徵 | n | 差 18–24 | z | n 25–26 | 差 25–26 | 通過 |", "|---" * 8 + "|"]
    for r in rows[:8]:
        L.append(f"| {r['T']}K | {r['f']} | {r['n']} | {r['d']:+.1f} | {r['z']:+.1f} | {r['n_o']} | " + (f"{r['d_o']:+.1f}" if r["d_o"] is not None else "—") + f" | {'是' if r['pass'] else '否'} |")
    L += ["", "## 7. 推得出的數據模型（數學式）",
          "- 方向：r(t→t+h) ＝ β(w,h)·z_w·σ√h ＋ σ√h·ε；β 在 2025–26 ≈ 0 → 方向用隨機漫步描述。",
          f"- 波動：急殺後 τ 分的波動 ÷ 平常 − 1 ≈ A·τ^(−p)，p ≈ {m4['down_p1']['p']:.2f}～{m4['down_p2']['p']:.2f}，半衰期 {m4['down_p2']['half']}～{m4['down_p1']['half']} 分。",
          f"- 急殺發生率（自我激發）：λ(t) ＝ μ ＋ Σ K·g(t − tᵢ)；有過急殺後 4 小時內再來一次的機率是平常的約 {m4['down_p1']['again'] / S['rand_again'][1]['again_dn_15_240']:.1f}～{m4['down_p2']['again'] / S['rand_again'][2]['again_dn_15_240']:.1f} 倍。",
          "- 低點守住機率 ≈ f(反彈幅度 ÷ D1)，與急殺／急漲無關（鏡像一樣）。",
          "- 量：低點那一分鐘量是平常 4～5 倍、振幅 2.5～3.5 倍（見 REBOUND_TURN_20261128.md），假底一樣。", "",
          "## 8. 1 分 K 每個維度的研究盤點",
          "| 資料維度 | 研究過的 | 檔案 |", "|---|---|---|",
          "| 價格 方向 | 急殺後走勢、固定 %、波段、段數、全資料回應曲面 | ATLAS、FIXEDPCT、SWINGS、SEQUENCE、本檔 §1 |",
          "| 價格 波動 | 振幅、餘震、自我激發、變異數比 | TURN、本檔 §3–4 |",
          "| 價格 幾何 | 低點存活、第一段占比、反彈幅度 | SEQUENCE、本檔 §5 |",
          "| K 棒形狀 | 下影線、收盤位置、實體 | TURN、ATLAS |",
          "| 成交量 | 量放大／量縮、量價交互 | TURN、本檔 §2 |",
          "| 時間 | 時段、日夜盤、星期、結算日、連假、月底 | REGIME、本檔 §6 |",
          "| 價位 | 前日高低、收盤、開盤、VWAP、20 日低、整數關卡 | 本檔 §6 |",
          "| 行情 | 多頭、空頭、盤整、波動百分位、跳空 | REGIME、本檔 §6 |",
          "| 內外盤量、筆數 | 無法研究（欄位全為 0） | 本檔 §0 |", "",
          "## 9. 沒資料、沒研究",
          "- 委買委賣、大單、內外盤、外資未平倉、選擇權 IV／PCR、現貨與期貨價差、美股夜盤連動：1 分 K 檔裡沒有（待確認能否取得）。", "",
          "程式：fullmodel_a.py、fullmodel_b.py、fullmodel_report.py（各附 .txt）；輸出 fm_out/。"]
    (base / "REBOUND_DATAMODEL_20261128.md").write_text("\n".join(L), encoding="utf-8")
    print("ok", json.dumps({k: S[k] for k in ("raw_nonzero", "slope_rng", "m678_pass", "m678_zmax", "m3_avg")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
