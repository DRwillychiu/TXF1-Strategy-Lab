"""Hammer_Long v0.0.9 反向檢討：2025–2026 哪些大反彈沒有進場、被哪個條件擋掉；把條件放寬後整體（含賠錢的）會怎樣。
先跑：hammer_v009_baraudit.py ... KeyMode=0 tag=baraudit_key0（產生 bars.csv）
執行（在專案根目錄，約 1 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v009_missed.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：MISSED 完成：大反彈 40 根（N 段），現行進場 3 根；放寬測試 M 組，0 組失敗
輸出：docs/research/rebound_20261127/HAMMER_V009_MISSED_20261203.csv（大反彈清單＋被擋原因）
     docs/research/rebound_20261127/HAMMER_V009_RELAX_20261203.csv（放寬測試）

定義（跑之前寫死，2026-12-03）：
  大反彈＝2025–2026 的 60 分 K，同時符合
    1. 在下跌波裡（前 1 根收盤 < 前 5 根收盤）
    2. 下引線 >= 上引線，而且下引線 >= 收盤價的 0.3%
    3. 這根收盤後下一分鐘買進，到當盤清倉前最高漲幅 >= 1.5%
    4. 漲到最高點之前沒有跌破這根 K 的最低點
  第 3、4 條是事後才知道的結果：這份清單只能用來查「漏了什麼」，不能直接當進場條件。
  所以每一個放寬都要回到全部訊號（含賠錢的）重跑，看 2025–2026 組數、獲利因子、扣掉最大一筆。
口徑：2 口、扣滑價每口每邊 5 點、點數（1 點 200 元）；支撐關（KeyMode 0，MC 已逐筆核對的那一版）。
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v009_ref.py"
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]
D0 = 0.37632523647990723

b = pd.read_csv(DOC / "hammer_v009/baraudit_key0/bars.csv", parse_dates=["bar_end", "entry_time", "peak_time"],
                low_memory=False)
x = b[(b.bar_end.dt.year >= 2025) & b.mfe_pct.notna()].copy()
x["lw_raw"] = 100 * x.lower / x.c
x["lw_pct"] = x.lw_raw.round(2)
x["color"] = np.where(x.c > x.o, "紅", np.where(x.c < x.o, "黑", "平"))
x["night"] = ~((x.bar_end.dt.hour * 60 + x.bar_end.dt.minute).between(9 * 60 + 45, 13 * 60 + 45))


def why(r):
    w = []
    if not r.down:
        w.append("非下跌波")
    elif not r.drop_pct > D0:
        w.append("跌幅不足")
    if not r.body_ok:
        w.append("實體不足")
    if not r.wick_ok:
        w.append("下引線不到實體2倍")
    if not r.upper_ok:
        w.append("上引線大於實體")
    if not r.vol_ratio >= 1.5:
        w.append("量不足")
    if not r.trend_ok:
        w.append("趨勢")
    if r.sig:
        if r.in_pos:
            w.append("已持倉")
        if r.used:
            w.append("同一波已進過")
        if r.last_bar:
            w.append("當盤最後一根")
        if r.too_late or r.no_entry:
            w.append("離清倉不足60分")
    return "進場" if r.entered else "＋".join(w)


x["why"] = x.apply(why, axis=1)
big = x[(x.mfe_pct >= 1.5) & (~x.low_broken.astype(bool)) & x.down & (x.lower >= x.upper) & (x.lw_raw >= 0.3)].copy()
big = big.sort_values("mfe_pct", ascending=False)
big["段"] = big.groupby("peak_time").ngroup()
cols = {"bar_end": "K棒收盤", "color": "顏色", "night": "夜盤", "body": "實體", "lower": "下引線", "upper": "上引線",
        "lw_pct": "下引線占價%", "drop_pct": "跌幅%", "vol_ratio": "量比", "entry_time": "買進時間", "entry_px": "買進價", "mfe_pts": "最多漲點",
        "mfe_pct": "最多漲%", "mae_pts": "先倒退點", "peak_time": "最高點時間", "why": "結果或被擋原因"}
big[list(cols)].rename(columns=cols).to_csv(DOC / "HAMMER_V009_MISSED_20261203.csv", index=False, encoding="utf-8-sig")
n_big, n_seg, n_in = len(big), big["段"].nunique(), int(big.entered.sum())
print(f"大反彈 {n_big} 根（{n_seg} 段），現行進場 {n_in} 根")
miss = big[~big.entered]
tally = pd.Series([w for s in miss.why for w in s.split("＋")]).value_counts()
print("沒進場的原因（一根可能不只一個）：", tally.to_dict())
print("只差一個條件的：", miss[~miss.why.str.contains("＋")].why.value_counts().to_dict())
print("夜盤比例：大反彈", round(100 * big.night.mean(), 1), "%；量比>=1.5 的比例 日盤",
      round(100 * (x[~x.night].vol_ratio >= 1.5).mean(), 1), "% 夜盤", round(100 * (x[x.night].vol_ratio >= 1.5).mean(), 1), "%")

BIG_ENTRY = set(big.entry_time)
SEG = dict(zip(big.entry_time, big["段"]))

TESTS = [
    ("現行（MC 已核對）", {}),
    ("量 1.0 倍", dict(VolMult=1.0)),
    ("不看量", dict(VolMult=0.0)),
    ("上引線放寬到實體 2 倍", dict(UpperMaxRatio=2.0)),
    ("不看上引線", dict(UpperMaxRatio=999.0)),
    ("下引線放寬到實體 1 倍", dict(WickMult=1.0)),
    ("量 1.0＋上引線 2 倍", dict(VolMult=1.0, UpperMaxRatio=2.0)),
    ("量 1.0＋不看上引線", dict(VolMult=1.0, UpperMaxRatio=999.0)),
    ("不看量＋上引線 2 倍", dict(VolMult=0.0, UpperMaxRatio=2.0)),
    ("不看量＋不看上引線", dict(VolMult=0.0, UpperMaxRatio=999.0)),
    ("量 1.0＋下引線 1 倍", dict(VolMult=1.0, WickMult=1.0)),
    ("量 1.0＋上引線 2 倍＋不看趨勢", dict(VolMult=1.0, UpperMaxRatio=2.0, TrendMode=2)),
    ("量 1.0＋上引線 2 倍＋跌幅 0.2%", dict(VolMult=1.0, UpperMaxRatio=2.0, FadeDropPct=0.2)),
    ("全部放寬（量、上引線不看，下引線 1 倍）", dict(VolMult=0.0, UpperMaxRatio=999.0, WickMult=1.0)),
]


def run(job):
    n, (name, par) = job
    args = ["KeyMode=0"] + [f"{k}={v}" for k, v in par.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=relax/{n:02d}"],
                       capture_output=True, text=True, encoding="utf-8")
    return n, name, r.returncode


with ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(run, enumerate(TESTS)))

rows, fails = [], 0
for n, name, rc in res:
    f = DOC / f"hammer_v009/relax/{n:02d}/trades.csv"
    if rc != 0 or not f.exists():
        fails += 1
        continue
    tr = pd.read_csv(f, parse_dates=["entry_time"])
    row = {"設定": name}
    for label, a, bb in (("2025-2026", 2025, 2026), ("2020-2024", 2020, 2024)):
        s = tr.net_pts[(tr.entry_time.dt.year >= a) & (tr.entry_time.dt.year <= bb)].reset_index(drop=True)
        gp, gl = s[s > 0].sum(), -s[s < 0].sum()
        eq = s.cumsum()
        row.update({f"{label}_組數": len(s), f"{label}_勝率%": round(100 * (s > 0).mean(), 1) if len(s) else None,
                    f"{label}_點數": round(s.sum(), 0), f"{label}_每組平均": round(s.mean(), 1) if len(s) else None,
                    f"{label}_PF": round(gp / gl, 2) if gl > 0 else None,
                    f"{label}_扣最大一筆點數": round(s.sum() - s.max(), 0) if len(s) else 0,
                    f"{label}_最大回撤點數": round(float((eq.cummax().clip(lower=0) - eq).max()), 0) if len(s) else 0})
    hit = tr[tr.entry_time.isin(BIG_ENTRY)]
    row["抓到大反彈_根"] = len(hit)
    row["抓到大反彈_段"] = len({SEG[t] for t in hit.entry_time})
    row["抓到的大反彈_實際賺點數"] = round(hit.net_pts.sum(), 0)
    rows.append(row)
pd.DataFrame(rows).to_csv(DOC / "HAMMER_V009_RELAX_20261203.csv", index=False, encoding="utf-8-sig")
print(f"MISSED 完成：大反彈 {n_big} 根（{n_seg} 段），現行進場 {n_in} 根；放寬測試 {len(rows)} 組，{fails} 組失敗")
