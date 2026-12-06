"""Hammer_Long 全版本績效對照（v0.0.3 → v0.0.11）＋ v0.0.11 是不是附近最強的設定（2026-12-03）。
執行（在專案根目錄，約 1 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_versions.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：VERSIONS 完成：10 個版本 × 2 個期間、附近設定 11 組；自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V011_VERSIONS_20261203.md、.csv；附近設定逐筆在 hammer_v011/nb/<tag>/
口徑：2 口、扣滑價每口每邊 5 點、單位點。正式口徑＝大台 2 口／本金 200 萬（Willy 12/3 裁決）。
年化報酬率（單利，和 MC 報表同算法）＝期間淨利 ÷ 200 萬 ÷ 年數；年數＝期間開始日到 2026-12-03 的天數 ÷ 365.25。
v0.0.11 用 MC 等價的逐筆：Python 多出的 2020-01-30 16:01 那一組（MC 暖機沒有）拿掉，2020 起要等於 MC 的 72 組、9,850 點。
變化率＝(新 − 舊) ÷ |舊| × 100，只寫百分比（Willy 12/3）；正號＝數值變大（MDD、虧損變大是變差）。
"""
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
REF = Path(__file__).resolve().parent / "hammer_v011_ref.py"
DATA = sys.argv[1]
END = pd.Timestamp("2026-12-03")
PT, CAP = 200, 2_000_000
WARM = pd.Timestamp("2020-01-30 16:01")        # MC 暖機沒有的那一組（12/3 已和 MC 報表核對）

# 版本、逐筆檔、數字來源、這一版改了什麼
VERS = [
    ("v0.0.3", "hammer_v003/default", "Python", "修上引線、停損全出、資料範圍"),
    ("v0.0.4", "hammer_v004/default", "Python", "改用 60 分 K（Data2）、收盤前清倉"),
    ("v0.0.5", "hammer_v005/mc_export", "Python", "結算日 12:50 清倉"),
    ("v0.0.6", "hammer_v006/hold60", "Python", "離清倉不足 60 分不進場"),
    ("v0.0.7", "hammer_v007/default", "Python", "紅黑槌子都做、移動停損扣 3 點"),
    ("v0.0.8", "hammer_v008/default", "Python", "均線多頭排列時不做"),
    ("v0.0.9 支撐開", "hammer_v009/mc_default", "MC 已對上", "加支撐條件（預設開）"),
    ("v0.0.9 支撐關", "hammer_v009/mc_key0", "MC 已對上", "同上，支撐關＝今早基準"),
    ("v0.0.10 候選", "hammer_v010/optcheck/candidate", "Python", "同時段比量＋參數最佳化"),
    ("v0.0.11", "hammer_v011/fix/final", "MC 已對上", "下引線 ≥ 0.3%、拿掉第 2 根移動停損"),
]
PERIODS = [("2020–2026", pd.Timestamp("2020-01-01")), ("2025–2026", pd.Timestamp("2025-01-01"))]
BASE_MORNING = "v0.0.9 支撐關"

FINAL = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
             WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999)
NB = [("v0.0.11 定案", "final", {}),
      ("下引線 0.2%", "wick0.2", dict(MinWickPct=0.2)),
      ("下引線 0.25%", "wick0.25", dict(MinWickPct=0.25)),
      ("下引線 0.35%", "wick0.35", dict(MinWickPct=0.35)),
      ("下引線 0.4%", "wick0.4", dict(MinWickPct=0.4)),
      ("離清倉不足 120 分不進場", "hold120", dict(MinHoldToFlat=120)),
      ("離清倉不足 180 分不進場", "hold180", dict(MinHoldToFlat=180)),
      ("進場價 −300 點保險停損", "cap300", dict(CapPts=300.0)),
      ("進場價 −400 點保險停損", "cap400", dict(CapPts=400.0)),
      ("進場價 −500 點保險停損", "cap500", dict(CapPts=500.0)),
      ("出一半後剩下那口保本", "be2", dict(BE2=1))]


def run(job):
    tag, par = job
    args = [f"{k}={v}" for k, v in {**FINAL, **par}.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=nb/{tag}"],
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode


def load(path, mc_equiv=False):
    t = pd.read_csv(DOC / path / "trades.csv", parse_dates=["entry_time"])
    if mc_equiv:
        t = t[t.entry_time != WARM]
    return t.sort_values("entry_time").reset_index(drop=True)


def stat(t, start):
    t = t[t.entry_time >= start]
    s = t.net_pts.reset_index(drop=True)
    win, loss = s[s > 0], s[s <= 0]
    eq = s.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    run_ = mx = 0
    for v in (s <= 0):
        run_ = run_ + 1 if v else 0
        mx = max(mx, run_)
    m = t.groupby(t.entry_time.dt.strftime("%Y-%m")).net_pts.sum()
    y = t.groupby(t.entry_time.dt.year).net_pts.sum()
    years = (END - start).days / 365.25
    top5 = s.sort_values(ascending=False).head(5).sum()
    return {
        "交易組數": len(s),
        "勝率 %": round(100 * len(win) / len(s), 1),
        "合計點數": round(s.sum(), 0),
        "合計金額（大台 2 口，元）": round(s.sum() * PT, 0),
        "年化報酬率 %（大台 2 口／200 萬）": round(100 * s.sum() * PT / CAP / years, 2),
        "每組平均點數": round(s.mean(), 1),
        "獲利因子": round(win.sum() / -s[s < 0].sum(), 2),
        "扣掉最大一筆後點數": round(s.sum() - s.max(), 0),
        "扣掉最大五筆後點數": round(s.sum() - top5, 0),
        "最大五筆佔合計 %": round(100 * top5 / s.sum(), 1) if s.sum() > 0 else float("nan"),
        "賺錢組平均點數": round(win.mean(), 1),
        "賠錢組平均點數": round(loss.mean(), 1),
        "賺賠比": round(win.mean() / -loss.mean(), 2),
        "最大一筆獲利點數": round(s.max(), 0),
        "最大一筆虧損點數": round(s.min(), 0),
        "最大回撤點數（平倉後）": round(dd, 0),
        "最大回撤佔 200 萬 %": round(100 * dd * PT / CAP, 2),
        "合計 ÷ 最大回撤": round(s.sum() / dd, 2) if dd > 0 else float("nan"),
        "最長連續虧損組數": mx,
        "賺錢月份數／有交易月份數": f"{int((m > 0).sum())}／{len(m)}",
        "賺錢年數／有交易年數": f"{int((y > 0).sum())}／{len(y)}",
    }


PCT_PT = {"勝率 %", "年化報酬率 %（大台 2 口／200 萬）", "最大回撤佔 200 萬 %", "最大五筆佔合計 %"}
LOWER_BETTER = {"最大回撤點數（平倉後）", "最大回撤佔 200 萬 %", "最長連續虧損組數", "最大五筆佔合計 %"}
NEG_KEYS = {"賠錢組平均點數", "最大一筆虧損點數"}


def change(k, o, n):
    """回傳 (變化文字, 方向)。"""
    if isinstance(o, str) or k == "交易組數":
        if k == "交易組數":
            return f"{100 * (n - o) / o:+.1f}%".replace("-", "−"), "—"
        return "—", "—"
    if pd.isna(o) or pd.isna(n):
        return "—", "—"
    txt = "—" if o == 0 else f"{100 * (n - o) / abs(o):+.1f}%".replace("-", "−")   # 只寫百分比（Willy 12/3）
    good = (n < o) if k in LOWER_BETTER else (n > o)
    return txt, ("持平" if n == o else ("變好" if good else "變差"))


def fmt(v):
    if isinstance(v, str):
        return v
    if pd.isna(v):
        return "—"
    if float(v).is_integer():
        return f"{int(v):,}".replace("-", "−")
    return f"{v:,.2f}".rstrip("0").rstrip(".").replace("-", "−")


# ---------- 1. 附近設定：在 v0.0.11 定案上一次只改一項 ----------
with ThreadPoolExecutor(max_workers=4) as ex:
    rcs = list(ex.map(run, [(tag, par) for _, tag, par in NB]))
assert all(rc == 0 for rc in rcs), f"附近設定有 {sum(rc != 0 for rc in rcs)} 組執行失敗"
same_final = load("hammer_v011/nb/final").equals(load("hammer_v011/fix/final"))

# ---------- 2. 各版本兩期間 ----------
res = {}
for pname, start in PERIODS:
    for vname, path, _, _ in VERS:
        res[(pname, vname)] = stat(load(path, mc_equiv=(vname == "v0.0.11")), start)

lines = ["# Hammer_Long｜全版本績效對照（v0.0.3 → v0.0.11，2026-12-03）", "",
         "口徑：2 口、扣滑價每口每邊 5 點、單位點。**正式口徑：大台 2 口／本金 200 萬**（Willy 12/3 裁決）。",
         "年化報酬率（單利，和 MC 報表同算法）＝期間淨利 ÷ 200 萬 ÷ 年數；資料到 2026-12-03。",
         "「MC 已對上」＝和 Willy 的 MC 報表逐筆相同；「Python」＝只有 Python（推論）。"
         "v0.0.11 已拿掉 MC 暖機沒有的 2020-01-30 那一組，數字＝MC 報表。", "",
         "## 各版本改了什麼", "", "| 版本 | 數字來源 | 這一版改了什麼 |", "|---|---|---|"]
lines += [f"| {v} | {src} | {d} |" for v, _, src, d in VERS]
csv_rows = []
for pname, _ in PERIODS:
    keys = list(res[(pname, VERS[0][0])].keys())
    lines += ["", f"## {pname} 完整績效", "", "| 指標 | " + " | ".join(v for v, *_ in VERS) + " |",
              "|---|" + "---|" * len(VERS)]
    for k in keys:
        lines.append(f"| {k} | " + " | ".join(fmt(res[(pname, v)][k]) for v, *_ in VERS) + " |")
        csv_rows.append({"期間": pname, "指標": k, **{v: res[(pname, v)][k] for v, *_ in VERS}})
    # 每一版對上一版（合計點數、年化）
    lines += ["", f"### {pname}：每一版對上一版", "",
              "| 版本 | 合計點數 | 對上一版 | 年化報酬率 % | 對上一版 | 獲利因子 | 對上一版 | 最大回撤點數 | 對上一版 |",
              "|---|---|---|---|---|---|---|---|---|"]
    for i, (v, *_) in enumerate(VERS):
        r = res[(pname, v)]
        if i == 0:
            c = ["—"] * 4
        else:
            p = res[(pname, VERS[i - 1][0])]
            c = [change(k, p[k], r[k])[0] for k in
                 ("合計點數", "年化報酬率 %（大台 2 口／200 萬）", "獲利因子", "最大回撤點數（平倉後）")]
        lines.append(f"| {v} | {fmt(r['合計點數'])} | {c[0]} | {fmt(r['年化報酬率 %（大台 2 口／200 萬）'])} | {c[1]} | "
                     f"{fmt(r['獲利因子'])} | {c[2]} | {fmt(r['最大回撤點數（平倉後）'])} | {c[3]} |")
    # v0.0.11 對各版（全部指標）
    lines += ["", f"### {pname}：v0.0.11 對各版的變化率", "",
              "| 指標 | " + " | ".join(f"對 {v}" for v, *_ in VERS[:-1]) + " |", "|---|" + "---|" * (len(VERS) - 1)]
    n11 = res[(pname, "v0.0.11")]
    for k in keys:
        cells = []
        for v, *_ in VERS[:-1]:
            txt, d = change(k, res[(pname, v)][k], n11[k])
            cells.append(txt)
        lines.append(f"| {k} | " + " | ".join(cells) + " |")

# 逐年
lines += ["", "## 逐年點數（2020–2026；2026 算到 12/3）", "",
          "| 年度 | " + " | ".join(v for v, *_ in VERS) + " |", "|---|" + "---|" * len(VERS)]
ytab = {}
for v, p, *_ in VERS:
    t = load(p, mc_equiv=(v == "v0.0.11"))
    t = t[t.entry_time >= "2020-01-01"]
    ytab[v] = t.groupby(t.entry_time.dt.year).net_pts.agg(["count", "sum"])
for yr in range(2020, 2027):
    cells = []
    for v, *_ in VERS:
        if yr in ytab[v].index:
            cells.append(f"{fmt(ytab[v].loc[yr, 'sum'])}（{int(ytab[v].loc[yr, 'count'])} 組）")
        else:
            cells.append("0（0 組）")
    lines.append(f"| {yr} | " + " | ".join(cells) + " |")

# ---------- 3. v0.0.11 是不是附近最強 ----------
nb_rows = []
for label, tag, _ in NB:
    t = load(f"hammer_v011/nb/{tag}", mc_equiv=True)
    a, b = stat(t, pd.Timestamp("2025-01-01")), stat(t, pd.Timestamp("2020-01-01"))
    old = t[(t.entry_time >= "2020-01-01") & (t.entry_time < "2025-01-01")].net_pts.sum()
    nb_rows.append({"設定": label, "25–26 組數": a["交易組數"], "25–26 勝率 %": a["勝率 %"],
                    "25–26 合計": a["合計點數"], "25–26 年化 %": a["年化報酬率 %（大台 2 口／200 萬）"],
                    "25–26 獲利因子": a["獲利因子"], "25–26 扣最大一筆": a["扣掉最大一筆後點數"],
                    "25–26 最大回撤": a["最大回撤點數（平倉後）"], "25–26 最大一筆虧損": a["最大一筆虧損點數"],
                    "20–24 合計": round(old, 0), "20–26 合計": b["合計點數"],
                    "20–26 年化 %": b["年化報酬率 %（大台 2 口／200 萬）"], "20–26 最大回撤": b["最大回撤點數（平倉後）"]})
nb = pd.DataFrame(nb_rows)
better = {"25–26 勝率 %": 1, "25–26 合計": 1, "25–26 年化 %": 1, "25–26 獲利因子": 1, "25–26 扣最大一筆": 1,
          "25–26 最大回撤": -1, "25–26 最大一筆虧損": 1, "20–24 合計": 1, "20–26 合計": 1, "20–26 年化 %": 1,
          "20–26 最大回撤": -1}
f0 = nb.iloc[0]
wins = {c: int(((nb[c] - f0[c]) * s > 0).sum()) for c, s in better.items()}      # 幾個替代設定比定案好
beats = []        # 每個替代設定比定案好的指標數
for i in range(1, len(nb)):
    beats.append(sum(int((nb.iloc[i][c] - f0[c]) * s > 0) for c, s in better.items()))
nb["比定案好的指標數（共 11 項）"] = [None] + beats
dominate = [nb.iloc[i]["設定"] for i in range(1, len(nb))
            if all((nb.iloc[i][c] - f0[c]) * s >= 0 for c, s in better.items())
            and any((nb.iloc[i][c] - f0[c]) * s > 0 for c, s in better.items())]
lines += ["", "## v0.0.11 是不是附近最強？（在 v0.0.11 上一次只改一項，同一份資料、同一口徑）", "",
          "「每項都不比定案差、至少一項更好」＝完全勝過定案。粗體＝該欄最好。", "",
          "| " + " | ".join(nb.columns) + " |", "|---|" + "---|" * (len(nb.columns) - 1)]
for _, r in nb.iterrows():
    cells = []
    for c in nb.columns:
        v = r[c]
        s = fmt(v) if c != "比定案好的指標數（共 11 項）" else ("—" if pd.isna(v) else str(int(v)))
        if c in better:
            best = nb[c].max() if better[c] > 0 else nb[c].min()
            if v == best:
                s = f"**{s}**"
        cells.append(s)
    lines.append("| " + " | ".join(cells) + " |")
lines += ["", "完全勝過定案的設定：" + ("、".join(dominate) if dominate else "沒有"), ""]

# 勝過定案的設定，差在哪幾組（2020 起）
fin = load("hammer_v011/nb/final", mc_equiv=True).set_index("entry_time")
fin = fin[fin.index >= "2020-01-01"]
for label, tag, _ in NB[1:]:
    if label not in dominate and tag != "hold180":
        continue
    alt = load(f"hammer_v011/nb/{tag}", mc_equiv=True).set_index("entry_time")
    alt = alt[alt.index >= "2020-01-01"]
    j = fin[["exits", "net_pts"]].join(alt[["exits", "net_pts"]], how="outer", lsuffix="_定案", rsuffix="_替代")
    d = j[(j.net_pts_定案.fillna(1e9) != j.net_pts_替代.fillna(1e9))]
    lines += [f"### {label}：和定案不同的組（2020 起，共 {len(d)} 組，合計差 "
              f"{fmt(round(d.net_pts_替代.fillna(0).sum() - d.net_pts_定案.fillna(0).sum(), 0))} 點）", "",
              "| 進場時間 | 定案出場 | 定案點數 | 替代出場 | 替代點數 |", "|---|---|---|---|---|"]
    for ts, r in d.iterrows():
        lines.append(f"| {ts:%Y-%m-%d %H:%M} | {r.exits_定案 if isinstance(r.exits_定案, str) else '沒進場'} | "
                     f"{fmt(r.net_pts_定案) if pd.notna(r.net_pts_定案) else '—'} | "
                     f"{r.exits_替代 if isinstance(r.exits_替代, str) else '沒進場'} | "
                     f"{fmt(r.net_pts_替代) if pd.notna(r.net_pts_替代) else '—'} |")
    lines.append("")

(DOC / "HAMMER_V011_VERSIONS_20261203.md").write_text("\n".join(lines), encoding="utf-8")
pd.DataFrame(csv_rows).to_csv(DOC / "HAMMER_V011_VERSIONS_20261203.csv", index=False, encoding="utf-8-sig")
nb.to_csv(DOC / "HAMMER_V011_NEIGHBORS_20261203.csv", index=False, encoding="utf-8-sig")
print("\n".join(lines))

# ---------- 自我檢查：和已交付、已對 MC 的數字一致 ----------
r11a, r11b = res[("2020–2026", "v0.0.11")], res[("2025–2026", "v0.0.11")]
r9a, r9b = res[("2020–2026", BASE_MORNING)], res[("2025–2026", BASE_MORNING)]
r10b = res[("2025–2026", "v0.0.10 候選")]
checks = {
    "定案在新資料重跑和 fix/final 逐筆相同": same_final,
    "v0.0.11 2020 起＝MC 72 組、9,850 點": r11a["交易組數"] == 72 and r11a["合計點數"] == 9850,
    "v0.0.11 2025–26＝33 組、9,593 點、PF 3.19": (r11b["交易組數"], r11b["合計點數"], r11b["獲利因子"]) == (33, 9593, 3.19),
    "v0.0.11 年化 49.98％／14.23％": r11b["年化報酬率 %（大台 2 口／200 萬）"] == 49.98 and r11a["年化報酬率 %（大台 2 口／200 萬）"] == 14.23,
    "v0.0.9 支撐關 2025–26＝12 組、1,422、年化 7.41": (r9b["交易組數"], r9b["合計點數"], r9b["年化報酬率 %（大台 2 口／200 萬）"]) == (12, 1422, 7.41),
    "v0.0.9 支撐關 2020 起＝39 組、1,251": (r9a["交易組數"], r9a["合計點數"]) == (39, 1251),
    "v0.0.10 候選 2025–26＝52 組、8,697": (r10b["交易組數"], r10b["合計點數"]) == (52, 8697),
    "v0.0.8＝v0.0.9 支撐關（支撐關時逐筆相同）": res[("2020–2026", "v0.0.8")] == r9a,
}
for k, v in checks.items():
    print(f"{'通過' if v else '失敗'}｜{k}")
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks.values()), "自我檢查失敗"
print(f"VERSIONS 完成：{len(VERS)} 個版本 × {len(PERIODS)} 個期間、附近設定 {len(NB)} 組；自我檢查全部通過")
