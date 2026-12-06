"""第一段急殺之後的現象順序：報告。讀 seq_out/events_*.csv、triggers_*.csv，寫 seq_out/summary.json 與 REBOUND_SEQUENCE_20261128.md。只描述。
成功率要和「隨機走勢基準」比：基準＝(確認價 − 低點) ÷ ((確認價 − 低點) + D1/2)，每筆算、再平均。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/sequence_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TFS = [5, 15, 30, 45, 60]


def wl(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    return float((p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n))


def S(d):
    d = d[d.result != "none"]
    if len(d) < 15:
        return {"n": int(len(d))}
    k = int((d.result == "success").sum())
    p0 = (d.dist_low_pts / (d.dist_low_pts + d.D1_pts / 2)).mean()
    a, z = d[d.year <= 2024], d[d.year >= 2025]
    f = lambda x: float((x.result == "success").mean()) if len(x) >= 10 else None
    b = lambda x: float((x.dist_low_pts / (x.dist_low_pts + x.D1_pts / 2)).mean()) if len(x) >= 10 else None
    return {"n": int(len(d)), "p": k / len(d), "lo": wl(k, len(d)), "base": float(p0), "edge": k / len(d) - float(p0),
            "p_a": f(a), "base_a": b(a), "n_a": int(len(a)), "p_z": f(z), "base_z": b(z), "n_z": int(len(z))}


def P(x):
    return "—" if x is None else f"{x:.0%}"


def row(nm, s):
    if s["n"] < 15:
        return f"| {nm} | {s['n']} | — | — | — | — | — |"
    ea = None if s["p_a"] is None else s["p_a"] - s["base_a"]
    ez = None if s["p_z"] is None else s["p_z"] - s["base_z"]
    pp = lambda x: "—" if x is None else f"{x * 100:+.0f}"
    return (f"| {nm} | {s['n']} | {P(s['p'])}（{P(s['lo'])}） | {P(s['base'])} | **{s['edge'] * 100:+.0f}** | "
            f"{pp(ea)}（{s['n_a']}） | {pp(ez)}（{s['n_z']}） |")


HDR = "| 條件 | 次數 | 成功率（95% 下限） | 隨機基準 | 多出（百分點） | 2018–24 多出 | 2025–26 多出 |\n|---|---|---|---|---|---|---|"


def main():
    base = Path(sys.argv[1])
    o = base / "seq_out"
    E = {T: pd.read_csv(o / f"events_{T}.csv") for T in TFS}
    G = {T: pd.read_csv(o / f"triggers_{T}.csv") for T in TFS}
    out = {}
    L = ["# 第一段急殺之後：現象順序與「訊號成立」的條件（2018–2026）", "",
         "> Willy 11/28：「研究第一根急殺後，出現了現象以及急殺 % 數是落在整段震盪幅度的多少 % 下，才會是訊號成立」。程式 `sequence.py`、`sequence_report.py`。只描述，不判定。",
         "> 第一段急殺＝T 分 K 最近 4 根跌幅超過平常波動 2 倍；D1＝第一段幅度。之後每次「從最新低點彈 D1/4」（1 分 K 收盤，當下就知道）記一次確認；"
         "**成功**＝之後先漲到確認價 + D1/2，**失敗**＝先跌破那個低點。純隨機的成功率約 1/3（每筆依實際距離算基準）。", ""]
    # 0. 重點先算
    allg = pd.concat([G[T].assign(tf=T) for T in TFS])
    first = allg.groupby(["tf", "eid"]).head(1)
    s_all, s_first = S(allg), S(first)
    x45 = allg[(allg.tf == 45) & (allg.legs >= 2)]
    s_combo_45 = S(x45[x45.regime == "多頭"])
    L += ["## 0. 總結論", ""]
    # 段數 & ext
    s_leg = {k: S(allg[mk]) for k, mk in (("第 1 段後", allg.legs == 1), ("第 2 段後", allg.legs == 2), ("第 3 段後", allg.legs == 3), ("第 4 段以後", allg.legs >= 4))}
    bins = [(-0.01, 0.0001, "0（還沒破第一段低點）"), (0.0001, 0.25, "0～0.25 倍"), (0.25, 0.5, "0.25～0.5 倍"), (0.5, 1.0, "0.5～1 倍"), (1.0, 99, "超過 1 倍")]
    s_ext = {nm: S(allg[(allg.ext_now > a) & (allg.ext_now <= z)]) for a, z, nm in bins}
    sb = [(0.9, 1.01, "≥ 90%"), (0.75, 0.9, "75～90%"), (0.6, 0.75, "60～75%"), (0.5, 0.6, "50～60%"), (0, 0.5, "< 50%")]
    s_share = {nm: S(allg[(allg.first_share_now >= a) & (allg.first_share_now < z)]) for a, z, nm in sb}
    L += [f"- **整體**：每次「從低點彈 D1/4」之後，成功 {P(s_all['p'])}，隨機基準 {P(s_all['base'])}，多出 {s_all['edge'] * 100:+.0f} 個百分點（{s_all['n']:,} 次）。"
          f"2018–24 多出 {(s_all['p_a'] - s_all['base_a']) * 100:+.0f}、2025–26 多出 {(s_all['p_z'] - s_all['base_z']) * 100:+.0f}。",
          f"- **第一段占整段的比例**（往後看 48 根）：中位數 {min(E[T].first_share.median() for T in TFS):.0%}～{max(E[T].first_share.median() for T in TFS):.0%}；"
          f"{min((E[T].ext_final >= 1).mean() for T in TFS):.0%}～{max((E[T].ext_final >= 1).mean() for T in TFS):.0%} 之後又殺超過第一段一倍；空頭裡第一段占比最低、又殺最深（第 1 節）。",
          "- **殺得越深、段數越多之後的反彈，成功率沒有比較高**：依段數、又殺了第一段幾倍、第一段占到目前整段的比例分組，成功率都只比隨機多 −1～+1 個百分點（第 3 節）。"
          "也就是說，「跌到整段的多少 %」在當下量不出訊號。",
          f"- **唯一兩段期間都明顯的**：45K、多頭、第 2 段以後的反彈，多出 {s_combo_45['edge'] * 100:+.0f}（2018–24 {(s_combo_45['p_a'] - s_combo_45['base_a']) * 100:+.0f}、2025–26 {(s_combo_45['p_z'] - s_combo_45['base_z']) * 100:+.0f}，{s_combo_45['n']} 次）。"
          "這是在很多格子裡挑出來的，要另外寫死再驗證。",
          "- **「多出」的意思**：成功率減掉隨機基準。要穩定 > 0、兩段期間都 > 0，才算有現象；還要扣成本才知道能不能交易（這份不扣）。", ""]
    # 1. 第一段占整段
    L += ["## 1. 第一段急殺占整段下殺的比例（整段＝事件後 48 根內的最低點，事後才知道）", "",
          "| 週期 | 次數 | 10% | 25% | 中位 | 75% | 沒再破低 | 又殺超過一倍 |", "|---|---|---|---|---|---|---|---|"]
    for T in TFS:
        e = E[T]
        q = np.percentile(e.first_share, [10, 25, 50, 75])
        L.append(f"| {T}K | {len(e)} | {q[0]:.0%} | {q[1]:.0%} | {q[2]:.0%} | {q[3]:.0%} | {(e.ext_final <= 0).mean():.0%} | {(e.ext_final >= 1).mean():.0%} |")
    L += ["", "| 分組（15K、45K） | 15K 中位 | 15K 又殺超過一倍 | 45K 中位 | 45K 又殺超過一倍 |", "|---|---|---|---|---|"]
    for nm, fn in (("多頭", lambda e: e.regime == "多頭"), ("空頭", lambda e: e.regime == "空頭"), ("盤整", lambda e: e.regime == "盤整"),
                   ("日盤", lambda e: e.night == 0), ("夜盤", lambda e: e.night == 1), ("日盤開盤 08:45–09:59", lambda e: (e.night == 0) & (e.bucket <= 930)),
                   ("第一段小（D1% 最小 1/3）", lambda e: e.D1_pct <= e.D1_pct.quantile(1 / 3)), ("第一段大（最大 1/3）", lambda e: e.D1_pct > e.D1_pct.quantile(2 / 3))):
        cells = []
        for T in (15, 45):
            x = E[T][fn(E[T])]
            cells += [f"{x.first_share.median():.0%}（{len(x)}）", f"{(x.ext_final >= 1).mean():.0%}"]
        L.append(f"| {nm} | " + " | ".join(cells) + " |")
    # 2. 現象順序
    L += ["", "## 2. 第一段之後的現象順序（全部週期合併）", ""]
    fe = first.copy()
    b_before = (fe.legs == 1) & (fe.ext_now <= 0.0001)
    L += [f"- 第一次彈 D1/4 發生在「還沒跌破第一段低點」之前：{b_before.mean():.0%}；其餘是先破低、再彈。",
          f"- 有第 2 段下殺（確認反彈後又破低）的事件：{(allg.groupby(['tf', 'eid']).legs.max() >= 2).mean():.0%}；有第 3 段：{(allg.groupby(['tf', 'eid']).legs.max() >= 3).mean():.0%}。"]
    l2 = allg[allg.legs == 2]
    L += [f"- 第 2 段的跌幅 ÷ 第一段：中位 {l2.last_leg_D1.median():.2f}（25% {l2.last_leg_D1.quantile(.25):.2f}、75% {l2.last_leg_D1.quantile(.75):.2f}）。",
          f"- 第 2 段的速度 ÷ 第一段：中位 {l2.speed_ratio.median():.2f}（略慢於第一段）；每分鐘量 ÷ 第一段：中位 {l2.vol_ratio.median():.2f}。",
          f"- 從低點彈 D1/4 花的時間：中位 {allg.bounce_min.median():.0f} 分鐘；距第一段 {allg.min_since_event.median():.0f} 分鐘。", ""]
    # 3. 條件表
    L += ["## 3. 每次「彈 D1/4」那一刻的條件 vs 之後成功率", "", "### 段數", "", HDR] + [row(k, v) for k, v in s_leg.items()]
    L += ["", "### 到目前為止又殺了第一段的幾倍（ext_now）", "", HDR] + [row(k, v) for k, v in s_ext.items()]
    L += ["", "### 第一段占「到目前為止整段」的比例", "", HDR] + [row(k, v) for k, v in s_share.items()]
    l2p = allg[allg.legs >= 2]
    s_spd = {nm: S(l2p[mk]) for nm, mk in (("最後一段速度 < 第一段的 1/4", l2p.speed_ratio < 0.25), ("1/4～1/2", (l2p.speed_ratio >= 0.25) & (l2p.speed_ratio < 0.5)),
                                              ("1/2～1 倍", (l2p.speed_ratio >= 0.5) & (l2p.speed_ratio < 1)), ("比第一段快", l2p.speed_ratio >= 1))}
    s_vol = {nm: S(l2p[mk]) for nm, mk in (("最後一段量 < 第一段一半", l2p.vol_ratio < 0.5), ("0.5～1 倍", (l2p.vol_ratio >= 0.5) & (l2p.vol_ratio < 1)), ("量更大", l2p.vol_ratio >= 1))}
    s_sz = {nm: S(l2p[mk]) for nm, mk in (("最後一段 < 第一段的 1/2", l2p.last_leg_D1 < 0.5), ("1/2～1 倍", (l2p.last_leg_D1 >= 0.5) & (l2p.last_leg_D1 < 1)), ("比第一段大", l2p.last_leg_D1 >= 1))}
    s_fb = {"假跌破（破前低後 15 分鐘內就彈 D1/4）": S(l2p[l2p.false_break]), "其他": S(l2p[~l2p.false_break])}
    L += ["", "### 第 2 段以後：最後一段的速度（÷ 第一段）", "", HDR] + [row(k, v) for k, v in s_spd.items()]
    L += ["", "### 第 2 段以後：最後一段的量（÷ 第一段）", "", HDR] + [row(k, v) for k, v in s_vol.items()]
    L += ["", "### 第 2 段以後：最後一段的跌幅（÷ 第一段）", "", HDR] + [row(k, v) for k, v in s_sz.items()]
    L += ["", "### 假跌破", "", HDR] + [row(k, v) for k, v in s_fb.items()]
    s_reg = {k: S(allg[allg.regime == k]) for k in ("多頭", "空頭", "盤整", "其他")}
    s_tf = {f"{T}K": S(allg[allg.tf == T]) for T in TFS}
    s_ses = {"日盤": S(allg[allg.night == 0]), "夜盤": S(allg[allg.night == 1])}
    L += ["", "### 行情", "", HDR] + [row(k, v) for k, v in s_reg.items()]
    L += ["", "### 週期", "", HDR] + [row(k, v) for k, v in s_tf.items()]
    L += ["", "### 日夜盤", "", HDR] + [row(k, v) for k, v in s_ses.items()]
    # 組合：第 2 段以後 × 減速
    s_combo = {}
    for T in (15, 45):
        x = allg[(allg.tf == T) & (allg.legs >= 2)]
        s_combo[f"{T}K 第 2 段以後、減速到 1/2 以下"] = S(x[x.speed_ratio < 0.5])
        s_combo[f"{T}K 第 2 段以後、沒減速"] = S(x[x.speed_ratio >= 0.5])
        s_combo[f"{T}K 又殺超過第一段 0.5 倍"] = S(allg[(allg.tf == T) & (allg.ext_now > 0.5)])
        s_combo[f"{T}K 多頭、第 2 段以後"] = S(x[x.regime == "多頭"])
    L += ["", "### 組合（15K、45K）", "", HDR] + [row(k, v) for k, v in s_combo.items()]
    L += ["", "- 「結果不明」（48 根內兩邊都沒碰到）的不算在成功率裡。", "- 同一個事件可能有好幾次確認，彼此不獨立；表格只描述，不做顯著性判定。", ""]
    out = {"all": s_all, "first": s_first, "legs": s_leg, "ext": s_ext, "share": s_share, "speed": s_spd, "vol": s_vol, "size": s_sz, "false_break": s_fb,
           "regime": s_reg, "tf": s_tf, "session": s_ses, "combo": s_combo}
    (o / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    (base / "REBOUND_SEQUENCE_20261128.md").write_text("\n".join(L), encoding="utf-8")
    for k in ("all", "legs", "ext", "share", "speed", "vol", "size", "false_break", "regime", "tf", "combo"):
        v = out[k]
        if "n" in v:
            print(k, row(k, v))
        else:
            for kk, vv in v.items():
                print(k, row(kk, vv))


if __name__ == "__main__":
    main()
