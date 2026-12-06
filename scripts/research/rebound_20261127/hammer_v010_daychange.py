"""Hammer_Long 2026-12-03 當日變化表：今早的 v0.0.9 現行參數 對 今天最佳化後的 v0.0.10 候選參數。
只讀既有的逐筆檔重算，不重跑回測。
執行（在專案根目錄，約 2 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v010_daychange.py
預期最後一行：DAYCHANGE 完成：4 個版本 × 2 個期間；自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V010_DAYCHANGE_20261203.md、.csv
口徑：2 口、扣滑價每口每邊 5 點、單位點；Python 數字（候選參數 MC 尚未跑）。
變化率＝(候選 − 今早) ÷ |今早| × 100；今早是負數或 0 時不算百分比，只寫差值。勝率寫百分點差。
"""
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
# 今早有兩份 v0.0.9（都已和 Willy 的 MC 報表逐筆對上）：預設（支撐開）與支撐關。
# 今天的最佳化從「支撐關」出發，所以變化率的基準＝v0.0.9 支撐關；預設那份列在最左邊對照。
VERS = [("v0.0.9 預設（支撐開）", "hammer_v009/mc_default"),
        ("今早基準 v0.0.9 支撐關", "hammer_v009/mc_key0"),
        ("中途 v0.0.10 起點", "hammer_v010/opt/_start"),
        ("收工 v0.0.10 候選", "hammer_v010/optcheck/candidate")]
BASE_I = 1
PERIODS = [("2025–2026", 2025, 2026), ("2020–2024（只參考）", 2020, 2024)]
big = pd.read_csv(DOC / "HAMMER_V009_MISSED_20261203.csv", parse_dates=["買進時間"])
BIG = set(big["買進時間"])


def stat(t):
    s = t.net_pts.reset_index(drop=True)
    n = len(s)
    win, loss = s[s > 0], s[s <= 0]
    gp, gl = win.sum(), -s[s < 0].sum()
    eq = s.cumsum()
    run = mx = 0
    for v in (s <= 0):
        run = run + 1 if v else 0
        mx = max(mx, run)
    m = t.groupby(t.entry_time.dt.strftime("%Y-%m")).net_pts.sum()
    return {
        "交易組數": n,
        "勝率 %": round(100 * len(win) / n, 1),
        "合計點數": round(s.sum(), 0),
        "每組平均點數": round(s.mean(), 1),
        "獲利因子": round(gp / gl, 2),
        "扣掉最大一筆後點數": round(s.sum() - s.max(), 0),
        "賺錢組平均點數": round(win.mean(), 1),
        "賠錢組平均點數": round(loss.mean(), 1),
        "賺賠比": round(win.mean() / -loss.mean(), 2),
        "最大一筆獲利點數": round(s.max(), 0),
        "最大一筆虧損點數": round(s.min(), 0),
        "最大回撤點數": round(float((eq.cummax().clip(lower=0) - eq).max()), 0),
        "合計 ÷ 最大回撤": round(s.sum() / float((eq.cummax().clip(lower=0) - eq).max()), 2),
        "最長連續虧損組數": mx,
        "有交易的月份數": len(m),
        "賺錢月份數": int((m > 0).sum()),
        "抓到大反彈根數（清單 40 根）": int(t.entry_time.isin(BIG).sum()),
        "合計金額 大台 2 口（元）": round(s.sum() * 200, 0),
        "合計金額 微台 2 口（元）": round(s.sum() * 10, 0),
    }


LOWER_BETTER = {"最大回撤點數", "最長連續虧損組數"}
rows, res = [], {}
for pname, a, b in PERIODS:
    for vname, path in VERS:
        t = pd.read_csv(DOC / path / "trades.csv", parse_dates=["entry_time"])
        t = t[(t.entry_time.dt.year >= a) & (t.entry_time.dt.year <= b)].reset_index(drop=True)
        res[(pname, vname)] = stat(t)
    dflt, old, mid, new = (res[(pname, v)] for v, _ in VERS)
    for k in old:
        o, n_ = old[k], new[k]
        diff = round(n_ - o, 2)
        if k == "勝率 %":
            chg = f"{diff:+.1f} 個百分點"
        elif k == "抓到大反彈根數（清單 40 根）" and pname != "2025–2026":
            continue
        elif o > 0:
            chg = f"{100 * (n_ - o) / abs(o):+.1f}%"
        elif k == "賠錢組平均點數" or k == "最大一筆虧損點數":
            chg = f"{100 * (abs(n_) - abs(o)) / abs(o):+.1f}%（虧損幅度）"
        else:
            chg = "今早為負，不算百分比"
        good = (n_ > o) if k not in LOWER_BETTER else (n_ < o)
        if k in ("賠錢組平均點數", "最大一筆虧損點數"):
            good = n_ > o
        if k == "有交易的月份數" or (k == "交易組數" and pname != "2025–2026"):  # 參考期間交易變多不算好壞
            verdict = "—"
        else:
            verdict = "持平" if n_ == o else ("變好" if good else "變差")
        rows.append({"期間": pname, "指標": k, VERS[0][0]: dflt[k], VERS[1][0]: o, VERS[2][0]: mid[k], VERS[3][0]: n_,
                     "差值（候選−今早基準）": diff, "變化率": chg, "方向": verdict})

df = pd.DataFrame(rows)
df.to_csv(DOC / "HAMMER_V010_DAYCHANGE_20261203.csv", index=False, encoding="utf-8-sig")


def fmt(v):
    if isinstance(v, str):
        return v
    if float(v).is_integer():
        return f"{int(v):,}".replace("-", "−")
    return f"{v:,.2f}".rstrip("0").rstrip(".").replace("-", "−")


lines = ["# Hammer_Long｜2026-12-03 當日變化表（今早 v0.0.9 → 收工 v0.0.10 候選）", "",
         "口徑：2 口、扣滑價每口每邊 5 點、單位點。Python 數字；v0.0.9 兩份已和 MC 逐筆對上，v0.0.10 起點與候選 MC 尚未跑。",
         "差值與變化率＝收工候選 對 今早基準（v0.0.9 支撐關）；變化率＝差值 ÷ |今早基準| × 100，今早基準是負數時不算百分比。", ""]
for pname, _, _ in PERIODS:
    d = df[df["期間"] == pname]
    lines += [f"## {pname}", "", "| 指標 | " + " | ".join(v for v, _ in VERS) + " | 差值 | 變化率 | 方向 |",
              "|---|---|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        lines.append(f"| {r['指標']} | {fmt(r[VERS[0][0]])} | {fmt(r[VERS[1][0]])} | {fmt(r[VERS[2][0]])} | "
                     f"{fmt(r[VERS[3][0]])} | {fmt(r['差值（候選−今早基準）'])} | {r['變化率'].replace('-', '−')} | {r['方向']} |")
    lines.append("")
(DOC / "HAMMER_V010_DAYCHANGE_20261203.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))

# ---------- 自我檢查：和今天已交付文件的數字一致 ----------
c = res[("2025–2026", VERS[3][0])]
o = res[("2025–2026", VERS[1][0])]
m_ = res[("2025–2026", VERS[2][0])]
d0 = res[("2025–2026", VERS[0][0])]
checks = [o["交易組數"] == 12, o["合計點數"] == 1422, o["扣掉最大一筆後點數"] == -1764, o["最大回撤點數"] == 1386,
          m_["交易組數"] == 20, m_["合計點數"] == 3387, m_["扣掉最大一筆後點數"] == 201,
          c["交易組數"] == 52, c["合計點數"] == 8697, c["扣掉最大一筆後點數"] == 5511, c["最大回撤點數"] == 1473,
          c["獲利因子"] == 2.36, c["抓到大反彈根數（清單 40 根）"] == 8, o["抓到大反彈根數（清單 40 根）"] == 3,
          res[("2020–2024（只參考）", VERS[3][0])]["合計點數"] == -571, d0["交易組數"] == 5, d0["合計點數"] == 2262]
shutil.copyfile(__file__, str(__file__) + ".txt")
assert all(checks), f"自我檢查失敗：{checks}"
print(f"DAYCHANGE 完成：{len(VERS)} 個版本 × {len(PERIODS)} 個期間；自我檢查全部通過")
