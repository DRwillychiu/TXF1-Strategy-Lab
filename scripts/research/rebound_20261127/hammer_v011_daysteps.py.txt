"""Hammer_Long 2026-12-03 一整天的優化，一步一步重跑：每一步讓年化、MDD、勝率變多少（v0.0.9 → v0.0.11）。
另附：拿掉其中一項（其他維持 v0.0.11）會少多少；以及 v0.0.3～v0.0.11 各版的 MDD、年化、勝率變化率。
執行（在專案根目錄，約 1 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_daysteps.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：DAYSTEPS 完成：逐步 8 步、拿掉一項 8 組、版本 10 個；自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V011_DAYSTEPS_20261203.md、.csv；逐筆在 hammer_v011/days/<tag>/
口徑：2 口（點數＝2 口加總）、扣滑價每口每邊 5 點；正式口徑大台 2 口／本金 200 萬（Willy 12/3 裁決）。
年化報酬率（單利，和 MC 報表同算法）＝期間淨利（元）÷ 200 萬 ÷ 年數；年數＝期間開始日到 2026-12-03 的天數 ÷ 365.25。
MDD＝平倉後最大回撤（逐組損益累加的高點到低點；不含持倉中的浮動損益）。
放量和同時段比（VolMode 3）的各步，拿掉 2020-01-30 16:01 那一組：MC 暖機沒有這組（12/3 已和 v0.0.11 的 MC 報表核對）。
變化率＝(新 − 舊) ÷ |舊| × 100，只寫百分比（Willy 12/3）；正號＝數值變大（MDD 變大是變差）。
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
WARM = pd.Timestamp("2020-01-30 16:01")
PERIODS = [("2025–2026", pd.Timestamp("2025-01-01")), ("2020–2026", pd.Timestamp("2020-01-01"))]

# 今天的順序（和 12/3 實際做的順序相同）；每一步累加
STEPS = [
    ("0", "今早 MC 版 v0.0.9（支撐開）", "上午 MC 裡的預設", {}),
    ("1", "支撐關（今早基準）", "KeyMode 2 → 0", dict(KeyMode=0)),
    ("2", "放量改成和同時段比", "VolMode 1 → 3（VolLen 20、VolMult 1.5）", dict(VolMode=3, VolLen=20, VolMult=1.5)),
    ("3", "最佳化 A：放量與跌幅", "VolLen 20 → 10、VolMult 1.5 → 1.25、FadeDropPct 0.3763 → 0.3",
     dict(VolLen=10, VolMult=1.25, FadeDropPct=0.3)),
    ("4", "最佳化 B：槌子形狀", "WickMult 2 → 1（下引線 ≥ 實體 1 倍）", dict(WickMult=1.0)),
    ("5", "最佳化 C：趨勢（＝v0.0.10 候選）", "TrendLen 20 → 40、TrendShift 5 → 7", dict(TrendLen=40, TrendShift=7)),
    ("6", "v0.0.11 第 1 項：槌子最小尺寸", "MinWickPct 0 → 0.3（下引線 ≥ 收盤 0.3%）", dict(MinWickPct=0.3)),
    ("7", "v0.0.11 第 2 項：拿掉第 2 根移動停損（＝v0.0.11）", "MoveBar 2 → 9999", dict(MoveBar=9999)),
]
FINAL = {}
for *_, p in STEPS:
    FINAL.update(p)
# 拿掉一項：其他維持 v0.0.11，只把這一項改回今早的值
LOO = [
    ("支撐關", dict(KeyMode=2)),
    ("放量和同時段比", dict(VolMode=1, VolLen=14, VolMult=1.5)),
    ("放量 10 天 × 1.25 倍", dict(VolLen=20, VolMult=1.5)),
    ("跌幅 0.3%", dict(FadeDropPct=0.37632523647990723)),
    ("下引線 ≥ 實體 1 倍", dict(WickMult=2.0)),
    ("趨勢 40 根、和 7 根前比", dict(TrendLen=20, TrendShift=5)),
    ("槌子最小尺寸 0.3%", dict(MinWickPct=0.0)),
    ("拿掉移動停損", dict(MoveBar=2)),
]
VERS = [
    ("v0.0.3", "hammer_v003/default", False), ("v0.0.4", "hammer_v004/default", False),
    ("v0.0.5", "hammer_v005/mc_export", False), ("v0.0.6", "hammer_v006/hold60", False),
    ("v0.0.7", "hammer_v007/default", False), ("v0.0.8", "hammer_v008/default", False),
    ("v0.0.9 支撐開", "hammer_v009/mc_default", False), ("v0.0.9 支撐關（今早）", "hammer_v009/mc_key0", False),
    ("v0.0.10 候選", "hammer_v010/optcheck/candidate", True), ("v0.0.11", "hammer_v011/fix/final", True),
]


def run(job):
    tag, par = job
    args = [f"{k}={v}" for k, v in par.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=days/{tag}"],
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode


def load(path, drop_warm):
    t = pd.read_csv(DOC / path / "trades.csv", parse_dates=["entry_time"])
    if drop_warm:
        t = t[t.entry_time != WARM]
    return t.sort_values("entry_time").reset_index(drop=True)


def stat(t, start):
    s = t[t.entry_time >= start].net_pts.reset_index(drop=True)
    eq = s.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    years = (END - start).days / 365.25
    return dict(n=len(s), win=round(100 * (s > 0).mean(), 1), tot=round(s.sum(), 0),
                ann=round(100 * s.sum() * PT / CAP / years, 2), mdd=round(dd, 0),
                mddp=round(100 * dd * PT / CAP, 2), pf=round(s[s > 0].sum() / -s[s < 0].sum(), 2),
                ex=round(s.sum() - s.max(), 0))


def pct(o, n):
    """變化率＝(新 − 舊) ÷ |舊| × 100，只寫百分比（Willy 12/3：不要中文字）；舊值 0 時寫 —。"""
    if o == 0:
        return "—"
    return f"{100 * (n - o) / abs(o):+.1f}%".replace("-", "−")


def fmt(v):
    if float(v).is_integer():
        return f"{int(v):,}".replace("-", "−")
    return f"{v:,.2f}".rstrip("0").rstrip(".").replace("-", "−")


# ---------- 跑 ----------
jobs, acc = [], {}
for no, _, _, p in STEPS:
    acc = {**acc, **p}
    jobs.append((f"step{no}", dict(acc)))
jobs += [(f"loo{i}", {**FINAL, **p}) for i, (_, p) in enumerate(LOO)]
with ThreadPoolExecutor(max_workers=4) as ex:
    rcs = list(ex.map(run, jobs))
assert all(rc == 0 for rc in rcs), f"有 {sum(rc != 0 for rc in rcs)} 組執行失敗"

acc, step_t = {}, {}
for no, *_, p in STEPS:
    acc = {**acc, **p}
    step_t[no] = load(f"hammer_v011/days/step{no}", acc.get("VolMode", 1) == 3)

lines = ["# Hammer_Long｜12/3 一整天的優化：每一步讓年化、MDD、勝率變多少（2026-12-03）", "",
         "口徑：2 口（點數是 2 口加總）、扣滑價每口每邊 5 點。**正式口徑大台 2 口／本金 200 萬**。",
         "年化報酬率（單利，和 MC 報表同算法）＝期間淨利 ÷ 200 萬 ÷ 年數（2025–2026 是 1.92 年、2020–2026 是 6.92 年）。",
         "MDD＝平倉後最大回撤；MC 盤中最大回撤（含持倉浮動損益）v0.0.11 是 2,322 點，見 `HAMMER_V011_MC_REPORT_TABLES_20261203.md`。",
         "每一步都在前一步上累加，順序和今天實際做的順序相同；第 0、1、7 步和 MC 報表逐筆相同，其餘是 Python（推論）。", ""]
csv = []
for pname, start in PERIODS:
    lines += [f"## 逐步（{pname}）", "",
              "| 步 | 做了什麼 | 改了哪個參數 | 組數 | 勝率 % | 勝率變化 | 合計點數 | 合計變化率 | 年化 % | 年化變化 | MDD 點 | MDD 佔 200 萬 % | MDD 變化率 | 獲利因子 | 扣最大一筆 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    prev = None
    for no, title, what, _ in STEPS:
        r = stat(step_t[no], start)
        if prev is None:
            cw = ct = ca = cm = "—"
        else:
            cw = pct(prev["win"], r["win"])
            ct = pct(prev["tot"], r["tot"])
            ca = pct(prev["ann"], r["ann"])
            cm = pct(prev["mdd"], r["mdd"])
        lines.append(f"| {no} | {title} | {what} | {r['n']} | {r['win']} | {cw} | {fmt(r['tot'])} | {ct} | {r['ann']} | {ca} | "
                     f"{fmt(r['mdd'])} | {r['mddp']} | {cm} | {r['pf']} | {fmt(r['ex'])} |")
        csv.append({"表": "逐步", "期間": pname, "步": no, "項目": title, **r})
        prev = r
    a, z = stat(step_t["1"], start), stat(step_t["7"], start)
    lines += ["", f"今早基準（第 1 步）→ v0.0.11（第 7 步）：年化 {a['ann']}% → {z['ann']}%（{pct(a['ann'], z['ann'])}）；"
              f"MDD {fmt(a['mdd'])} → {fmt(z['mdd'])} 點（{pct(a['mdd'], z['mdd'])}）；勝率 {a['win']}% → {z['win']}%（{pct(a['win'], z['win'])}）。", ""]

# 拿掉一項
fin = {p: stat(step_t["7"], s) for p, s in PERIODS}
lines += ["## 拿掉其中一項（其他維持 v0.0.11），年化少多少", "",
          "順序會影響逐步表的歸功；這張表不受順序影響：每一項單獨拿掉，看 v0.0.11 會掉多少。", "",
          "| 拿掉的項目 | 25–26 年化 % | 對 v0.0.11 | 25–26 MDD | 25–26 勝率 % | 20–26 年化 % | 對 v0.0.11 | 20–26 MDD |",
          "|---|---|---|---|---|---|---|---|"]
lines.append(f"| （不拿，v0.0.11） | {fin['2025–2026']['ann']} | — | {fmt(fin['2025–2026']['mdd'])} | {fin['2025–2026']['win']} | "
             f"{fin['2020–2026']['ann']} | — | {fmt(fin['2020–2026']['mdd'])} |")
for i, (name, p) in enumerate(LOO):
    t = load(f"hammer_v011/days/loo{i}", {**FINAL, **p}.get("VolMode") == 3)
    a, b = stat(t, PERIODS[0][1]), stat(t, PERIODS[1][1])
    lines.append(f"| {name} | {a['ann']} | {pct(fin['2025–2026']['ann'], a['ann'])} | {fmt(a['mdd'])} | {a['win']} | "
                 f"{b['ann']} | {pct(fin['2020–2026']['ann'], b['ann'])} | {fmt(b['mdd'])} |")
    csv.append({"表": "拿掉一項", "期間": "2025–2026", "項目": name, **a})
    csv.append({"表": "拿掉一項", "期間": "2020–2026", "項目": name, **b})

# 版本 × MDD、年化、勝率變化率
for pname, start in PERIODS:
    rs = [(v, stat(load(p, w), start)) for v, p, w in VERS]
    v11 = rs[-1][1]
    lines += ["", f"## 各版本 MDD、年化、勝率與變化率（{pname}）", "",
              "| 版本 | 年化 % | 年化對上一版 | v0.0.11 年化對這一版 | MDD 點 | MDD 對上一版 | v0.0.11 MDD 對這一版 | 勝率 % | 勝率對上一版 | v0.0.11 勝率對這一版 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for i, (v, r) in enumerate(rs):
        if i == 0:
            a1 = m1 = w1 = "—"
        else:
            o = rs[i - 1][1]
            a1 = pct(o["ann"], r["ann"])
            m1 = pct(o["mdd"], r["mdd"])
            w1 = pct(o["win"], r["win"])
        last = i == len(rs) - 1
        a2 = "—" if last else pct(r["ann"], v11["ann"])
        m2 = "—" if last else pct(r["mdd"], v11["mdd"])
        w2 = "—" if last else pct(r["win"], v11["win"])
        lines.append(f"| {v} | {r['ann']} | {a1} | {a2} | {fmt(r['mdd'])} | {m1} | {m2} | {r['win']} | {w1} | {w2} |")
        csv.append({"表": "版本", "期間": pname, "項目": v, **r})

(DOC / "HAMMER_V011_DAYSTEPS_20261203.md").write_text("\n".join(lines), encoding="utf-8")
pd.DataFrame(csv).to_csv(DOC / "HAMMER_V011_DAYSTEPS_20261203.csv", index=False, encoding="utf-8-sig")
print("\n".join(lines))


# ---------- 自我檢查：逐步的起點與終點要和已對 MC 的逐筆完全相同 ----------
def same(a, b):
    cols = ["entry_time", "net_pts"]
    return a[cols].reset_index(drop=True).equals(b[cols].reset_index(drop=True))


s0 = step_t["0"][step_t["0"].entry_time >= "2020-01-01"]
s1 = step_t["1"][step_t["1"].entry_time >= "2020-01-01"]
checks = {
    "第 0 步＝v0.0.9 支撐開 MC 逐筆（2020 起）": same(s0, load("hammer_v009/mc_default", False).pipe(lambda t: t[t.entry_time >= "2020-01-01"])),
    "第 1 步＝v0.0.9 支撐關 MC 逐筆（2020 起）": same(s1, load("hammer_v009/mc_key0", False).pipe(lambda t: t[t.entry_time >= "2020-01-01"])),
    "第 2 步＝v0.0.10 最佳化起點（2025–26 20 組、3,387）": (stat(step_t["2"], PERIODS[0][1])["n"], stat(step_t["2"], PERIODS[0][1])["tot"]) == (20, 3387),
    "第 5 步＝v0.0.10 候選逐筆": same(step_t["5"], load("hammer_v010/optcheck/candidate", True)),
    "第 7 步＝v0.0.11 逐筆": same(step_t["7"], load("hammer_v011/fix/final", True)),
    "v0.0.11 2020 起 72 組 9,850、年化 14.23": (fin["2020–2026"]["n"], fin["2020–2026"]["tot"], fin["2020–2026"]["ann"]) == (72, 9850, 14.23),
    "v0.0.11 2025–26 年化 49.98、MDD 1,092": (fin["2025–2026"]["ann"], fin["2025–2026"]["mdd"]) == (49.98, 1092),
}
for k, v in checks.items():
    print(f"{'通過' if v else '失敗'}｜{k}")
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks.values()), "自我檢查失敗"
print(f"DAYSTEPS 完成：逐步 {len(STEPS)} 步、拿掉一項 {len(LOO)} 組、版本 {len(VERS)} 個；自我檢查全部通過")
