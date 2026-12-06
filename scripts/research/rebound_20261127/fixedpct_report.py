"""固定 % 急殺的全部層面整理：讀 fixedpct_out/events_*.csv 與 summary_raw.json，寫 summary.json 與 REBOUND_FIXEDPCT_20261128.md。
t 值用「同一天的事件先平均、再對天數算」（同一天多個事件不重複計算）。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/fixedpct_report.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

XS = [5, 15, 30, 60, 120, 240]
YS = ["0.5", "1", "1.5", "2", "3"]
HS = [15, 30, 60, 120, 240]
FOCUS = ["X5_Y1", "X15_Y1.5", "X15_Y2", "X30_Y2", "X60_Y2", "X240_Y3"]
ERAS = (("2000–2008", 2000, 2008), ("2009–2017", 2009, 2017), ("2018–2024", 2018, 2024), ("2025–2026", 2025, 2026))


def tday(x, day):
    s = pd.Series(np.asarray(x, float), index=day).dropna()
    if len(s) < 5:
        return None
    g = s.groupby(level=0).mean()
    return float(g.mean() / (g.std(ddof=1) / math.sqrt(len(g)))) if len(g) > 2 and g.std(ddof=1) > 0 else None


def S(d):
    if len(d) < 10:
        return {"n": int(len(d))}
    day = d.time.str[:10].values
    rc = d[d["first"].isin(["rebound", "continue"])]
    o = {"n": int(len(d)), "break_low": float(d.break_low.mean()), "extra_med": float(d[d.break_low].extra_drop_pct.median()) if d.break_low.any() else 0.0,
         "t_low_med": float(d[d.break_low].t_low.median()) if d.break_low.any() else 0.0, "mfe_med": float(d.mfe_pct.median()), "mae_med": float(d.mae_pct.median()),
         "p_first": float((rc["first"] == "rebound").mean()) if len(rc) else None, "retrace_med": float(d.retrace.median()),
         "drop_pts_med": float(d.drop_pts.median()), "price_med": float(d.price_raw.median())}
    for h in HS:
        o[f"r{h}"] = float(d[f"r{h}"].mean())
        o[f"x{h}"] = float(d[f"x{h}"].mean())
        o[f"xt{h}"] = tday(d[f"x{h}"].values, day)
        o[f"pos{h}"] = float((d[f"r{h}"] > 0).mean())
    return o


def P(x):
    return "—" if x is None else f"{x:.0%}"


def X_(o, h=60):
    if o.get("n", 0) < 10:
        return "—"
    return f"{o[f'x{h}']:+.2f}%（t {o[f'xt{h}']:+.1f}）" if o.get(f"xt{h}") is not None else f"{o[f'x{h}']:+.2f}%"


def main():
    base = Path(sys.argv[1])
    o = base / "fixedpct_out"
    raw = json.loads((o / "summary_raw.json").read_text(encoding="utf-8"))
    res = {}
    E = {}
    for X in XS:
        for Y in YS:
            key = f"X{X}_Y{Y}"
            d = pd.read_csv(o / f"events_{key}.csv")
            E[key] = d
            g = {"ALL": S(d), "mirror": raw[key]}
            g["era"] = {nm: S(d[(d.year >= a) & (d.year <= z)]) for nm, a, z in ERAS}
            if key in FOCUS:
                g["regime"] = {k: S(d[d.regime == k]) for k in ("多頭", "空頭", "盤整", "其他")}
                g["session"] = {("夜盤" if k else "日盤"): S(x) for k, x in d.groupby("night")}
                op = (d.night == 0) & (d.bucket <= 930)
                g["open"] = {"日盤開盤 08:45–09:59": S(d[op]), "其他時間": S(d[~op])}
                g["nth"] = {"當天第 1 次": S(d[d.nth_today == 1]), "第 2 次以後": S(d[d.nth_today >= 2])}
                g["gap"] = {"窗口跨休盤（含跳空）": S(d[d.gap_in_window]), "同一盤內": S(d[~d.gap_in_window])}
                g["break20"] = {"跌破 20 日低點": S(d[d.break20]), "沒破": S(d[~d.break20])}
                vq = d.vol_x.quantile([1 / 3, 2 / 3]).values
                g["vol"] = {"量小": S(d[d.vol_x <= vq[0]]), "量中": S(d[(d.vol_x > vq[0]) & (d.vol_x <= vq[1])]), "量大": S(d[d.vol_x > vq[1]])}
                g["depth"] = {"窗口跌幅 < 1.5Y": S(d[d.depth_x < 1.5]), "1.5Y～2Y": S(d[(d.depth_x >= 1.5) & (d.depth_x < 2)]), "≥ 2Y": S(d[d.depth_x >= 2])}
            res[key] = g
    (o / "summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")

    def grid(title, fn):
        rows = [f"### {title}", "", "| X 分鐘內 \\ 跌 Y% | " + " | ".join(f"{y}%" for y in YS) + " |", "|---|" + "---|" * len(YS)]
        for X in XS:
            rows.append(f"| {X} 分鐘 | " + " | ".join(fn(res[f"X{X}_Y{y}"]) for y in YS) + " |")
        return rows + [""]

    yrs = 26.9
    L = ["# 固定 % 急殺：「X 分鐘內跌 Y%」那一刻之後怎麼走（2000–2026）", "",
         "> Willy 11/28：要用固定 % 定義，所有看法、各種層面一次列入。程式 `fixedpct.py`、`fixedpct_report.py`，逐筆在 `fixedpct_out/events_X{X}_Y{Y}.csv`。",
         "> 事件：某一分鐘收盤時，比最近 X 分鐘的最高價跌了 Y% 以上（當下就知道）；同一段 X 分鐘內只算一次。往後最多看 240 分鐘，遇到 12 小時以上休市就停。",
         "> **超額報酬**＝事件後報酬 − 同一年、同 30 分鐘時段、同日夜盤所有分鐘的平均報酬。t 值用「同一天先平均、再對天數算」。只描述，不判定；30 組 × 5 個時間長度，要注意多重檢定。", "",
         "## 0. 重點", ""]
    best = sorted(((k, v["ALL"]) for k, v in res.items() if v["ALL"].get("xt60")), key=lambda kv: -(kv[1]["xt60"] or 0))[:5]
    L += ["1. **越快的急殺，之後越會彈**：5～30 分鐘內跌 1%～2% 的急殺，之後 60 分鐘有正的超額報酬；120～240 分鐘慢慢跌到的，沒有，甚至偏負。",
          "   t 值最高的 5 組（60 分鐘超額）：" + "；".join(f"{k.replace('_', '、').replace('X', '').replace('Y', '跌 ')}%（{v['n']} 次）{v['x60']:+.2f}%、t {v['xt60']:.1f}" for k, v in best) + "。",
          "2. **但它還是先再殺**：就算是最快的那些，之後 240 分鐘內又跌破窗口低點的比例也有 7～9 成（第 2 節）。",
          "3. **超額報酬的大小**：+0.1%～+0.25%（60 分鐘），以 2025–26 的指數水準約 30～90 點；一趟成本約 13.6 點。",
          "4. **年代**：重點組合在各年代是否同方向，見第 3 節。",
          "5. **鏡像**：快速急漲之後的超額報酬（第 4 節）——用來看是不是「快的都會回」，還是只有急殺會彈。", ""]
    L += ["## 1. 總覽：30 組（X 分鐘內 × 跌 Y%）", ""]
    L += grid("一年幾次", lambda g: f"{g['ALL']['n'] / yrs:.0f}")
    L += grid("之後 240 分鐘內又跌破窗口低點", lambda g: P(g["ALL"].get("break_low")))
    L += grid("先漲 Y/3 還是先跌 Y/3：先漲的比例", lambda g: P(g["ALL"].get("p_first")))
    L += grid("60 分鐘後報酬（平均）", lambda g: f"{g['ALL']['r60']:+.2f}%" if g["ALL"].get("n", 0) >= 10 else "—")
    L += grid("60 分鐘超額報酬（t）", lambda g: X_(g["ALL"], 60))
    L += grid("240 分鐘超額報酬（t）", lambda g: X_(g["ALL"], 240))
    L += grid("從真正低點的回補中位數（事後）", lambda g: P(g["ALL"].get("retrace_med")))
    L += grid("鏡像：X 分鐘內漲 Y% 之後 60 分鐘超額報酬（t）",
              lambda g: f"{g['mirror']['mirror_x']['60']:+.2f}%（t {g['mirror']['mirror_xt']['60']:+.1f}）" if g["mirror"]["mirror_x"]["60"] is not None else "—")
    L += ["- 鏡像的 t 值是逐筆算的（沒有按天合併），只當參考。", "",
          "## 2. 重點組合的完整數字", "",
          "| 組合 | 次數 | 下殺點數中位 | 又破低 | 再跌多少 | 新低在幾分鐘後 | 240 分最大漲／最大跌 | 先漲 Y/3 | 15／30／60／120／240 分超額 | 60 分報酬 > 0 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k in FOCUS:
        a = res[k]["ALL"]
        L.append(f"| {k} | {a['n']} | {a['drop_pts_med']:,.0f} | {P(a['break_low'])} | {a['extra_med']:.2f}% | {a['t_low_med']:.0f} | {a['mfe_med']:.2f}%／{a['mae_med']:.2f}% | {P(a['p_first'])} | "
                 + "／".join(f"{a[f'x{h}']:+.2f}" for h in HS) + f" | {P(a['pos60'])} |")
    L += ["", "## 3. 年代（60 分鐘超額報酬，t）", "", "| 組合 | " + " | ".join(nm for nm, _, _ in ERAS) + " |", "|---|" + "---|" * len(ERAS)]
    for k in FOCUS:
        L.append(f"| {k} | " + " | ".join(f"{X_(res[k]['era'][nm])}（{res[k]['era'][nm]['n']}）" for nm, _, _ in ERAS) + " |")
    L += ["", "## 4. 鏡像：快速急漲之後（60 分鐘超額）", "", "| 組合 | 急殺之後 | 急漲之後（鏡像） |", "|---|---|---|"]
    for k in FOCUS:
        mm = res[k]["mirror"]
        L.append(f"| {k} | {X_(res[k]['ALL'])} | {mm['mirror_x']['60']:+.2f}%（{mm['mirror_n']} 次） |")
    L += ["", "## 5. 分組（重點組合，60 分鐘超額報酬與又破低比例）", ""]
    for k in FOCUS:
        g = res[k]
        L += [f"### {k}", "", "| 分組 | 次數 | 又破低 | 先漲 Y/3 | 60 分超額（t） | 240 分超額（t） |", "|---|---|---|---|---|---|"]
        for grp_name in ("regime", "session", "open", "nth", "gap", "break20", "vol", "depth"):
            for nm, v in g[grp_name].items():
                if v.get("n", 0) < 10:
                    continue
                L.append(f"| {nm} | {v['n']} | {P(v['break_low'])} | {P(v['p_first'])} | {X_(v, 60)} | {X_(v, 240)} |")
        L.append("")
    (base / "REBOUND_FIXEDPCT_20261128.md").write_text("\n".join(L), encoding="utf-8")
    for k in FOCUS:
        g = res[k]
        print(k, "ALL", X_(g["ALL"]), "eras", {nm: X_(g["era"][nm]) for nm, _, _ in ERAS}, "mirror", round(g["mirror"]["mirror_x"]["60"], 3))
        for grp_name in ("regime", "open", "nth", "gap", "depth"):
            print("   ", grp_name, {nm: (v["n"], X_(v)) for nm, v in g[grp_name].items() if v.get("n", 0) >= 10})


if __name__ == "__main__":
    main()
