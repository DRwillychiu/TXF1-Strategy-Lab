"""Hammer_Long v0.0.11 機構級盡職審查｜主程式（獨立審查，沒有參與原研究）。
範圍：A 重現與資料正確性（含獨立重算訊號、換月）、B4–B5 逐筆統計與集中度、C9–C10 隨機進場安慰劑與曝險、
      D11–D13 盤中風險／槓桿／成本、E14–E16 前瞻標準誤判率、F17 治理檔案核對。
只讀：MC 報表、hammer_v011/fix/final 逐筆、原始 1 分 K、凍結檔（只算雜湊）。不執行任何既有腳本、不改任何既有檔案。
執行（在專案根目錄，約 1–2 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_inst_review.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：INST_REVIEW 完成：自我檢查通過，輸出 N 個檔案到 docs/research/rebound_20261127/inst_review
口徑：大台 2 口、1 點 200 元、本金 200 萬；滑價每口每邊 5 點（限價單不扣）。MC 報表數字＝已驗證；Python 與本程式重算＝推論。
"""
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

T0 = time.time()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
MCX = DOC / "mc_reports/20261203_2153_v0.0.11_frozen_72trades.xls"
FIN = DOC / "hammer_v011/fix/final"
PT, CAP, PT_MICRO, CAP_MICRO = 200, 2_000_000, 10, 150_000
SLIP = 5.0
END = pd.Timestamp("2026-12-03")
WARM = pd.Timestamp("2020-01-30 16:01")
FWD_START, FWD_DEADLINE = pd.Timestamp("2026-12-04"), pd.Timestamp("2027-06-30")
NSIM = 20000
NPLACEBO = 5000
rng = np.random.default_rng(20261204)
R = {}
TABLES = {}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wilson(k, n, z=1.959964):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (100 * (c - h), 100 * (c + h))


def mdd_closed(s):
    eq = np.cumsum(np.asarray(s, float))
    return float((np.maximum.accumulate(np.maximum(eq, 0)) - eq).max()) if len(eq) else 0.0


def pf(s):
    s = np.asarray(s, float)
    gl = -s[s < 0].sum()
    return float(s[s > 0].sum() / gl) if gl > 0 else np.inf


# ======================================================================
# A1. MC 報表（已驗證）＋ Python 逐筆，先自我檢查
# ======================================================================
xl = {sh: pd.read_excel(MCX, sheet_name=sh, header=None) for sh in ["策略分析", "交易明細", "交易分析", "設定"]}


def mc_field(sheet, label, col=1):
    d = xl[sheet]
    hit = d[d[0].astype(str).str.strip() == label]
    return hit.iloc[0, col]


rows, ent = [], None
for r in xl["交易明細"].iloc[3:].itertuples(index=False):
    typ = r[2]
    if isinstance(typ, str) and typ.startswith("進入"):
        ent = dict(entry_time=pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5]), entry=float(r[6]), qty=int(r[7]),
                   money=float(r[8]), mfe_money=float(r[12]), mae_money=float(r[14]))
    elif isinstance(typ, str) and typ.startswith("離開") and ent is not None:
        ent.update(exit_name=str(r[3]), exit_time=pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5]), exit=float(r[6]))
        rows.append(ent)
        ent = None
mcl = pd.DataFrame(rows)
mcg = mcl.groupby("entry_time", as_index=False).agg(entry=("entry", "first"), qty=("qty", "sum"), money=("money", "sum"),
                                                     exit_time=("exit_time", "max"), mae_money=("mae_money", "min"))
mcg["net_pts"] = mcg.money / PT
mc_net = float(mc_field("策略分析", "淨利"))
SELF = {
    "MC 組數＝72": len(mcg) == 72,
    "MC 出場筆數＝114": len(mcl) == 114,
    "MC 逐組點數合計＝9,850": abs(mcg.net_pts.sum() - 9850) < 1e-9,
    "MC 逐組金額合計＝1,970,000 元＝報表淨利": abs(mcg.money.sum() - 1_970_000) < 1e-6 and abs(mc_net - 1_970_000) < 1e-6,
}
py = pd.read_csv(FIN / "trades.csv", parse_dates=["entry_time", "exit_time"])
lg = pd.read_csv(FIN / "exit_legs.csv", parse_dates=["entry_time", "time"])
py_mc = py[(py.entry_time >= "2020-01-01") & (py.entry_time != WARM)].reset_index(drop=True)
mm = mcg.merge(py_mc[["entry_time", "net_pts", "entry"]], on="entry_time", how="outer", indicator=True, suffixes=("_mc", "_py"))
both = mm[mm._merge == "both"]
SELF["Python（拿掉暖機單）與 MC 逐組 72 組、點數完全相同"] = (len(both) == 72 and (mm._merge != "both").sum() == 0
                                                 and float((both.net_pts_mc - both.net_pts_py).abs().max()) == 0.0
                                                 and float((both.entry_mc - both.entry_py).abs().max()) == 0.0)
for k, v in SELF.items():
    print(("通過｜" if v else "不通過｜") + "自我檢查：" + k)
assert all(SELF.values()), "自我檢查失敗，不寫任何輸出檔"
OUT.mkdir(parents=True, exist_ok=True)

# A1 主張重算
def block(t, start, end_day=END):
    s = t.net_pts[t.entry_time >= start].to_numpy(float)
    years = (end_day - start).days / 365.25
    eq = np.cumsum(s)
    return dict(n=len(s), win=100 * (s > 0).mean(), pts=s.sum(), money=s.sum() * PT, pf=pf(s), mdd=mdd_closed(s),
                ann=100 * s.sum() * PT / CAP / years, years=years, ex_max=s.sum() - s.max(), worst=s.min(), best=s.max())


b20, b25 = block(mcg, pd.Timestamp("2020-01-01")), block(mcg, pd.Timestamp("2025-01-01"))
mc_dd_money = float(mc_field("策略分析", "最大策略虧損"))
claims = [
    ("2020–2026 組數", 72, b20["n"]), ("2020–2026 出場筆數", 114, len(mcl)), ("2020–2026 淨利（元）", 1_970_000, b20["money"]),
    ("2020–2026 點數", 9850, b20["pts"]), ("2020–2026 年化 %（天數÷365.25，起 2020-01-01）", 14.23, round(b20["ann"], 2)),
    ("2020–2026 年化 %（MC 報表欄位）", 14.27, round(float(mc_field("策略分析", "年報酬率")), 2)),
    ("2020–2026 勝率 %（組）", 56.9, round(b20["win"], 1)), ("2020–2026 獲利因子（組）", 2.45, round(b20["pf"], 2)),
    ("2020–2026 獲利因子（MC 欄位，按出場筆）", None, round(float(mc_field("策略分析", "獲利因子")), 3)),
    ("2020–2026 勝率 %（MC 欄位，按出場筆）", None, round(float(mc_field("交易分析", "勝率")), 2)),
    ("2020–2026 平倉後 MDD 點", 1092, b20["mdd"]), ("2020–2026 扣掉最大一筆點數", 6664, b20["ex_max"]),
    ("2025–2026 組數", 33, b25["n"]), ("2025–2026 勝率 %", 63.6, round(b25["win"], 1)), ("2025–2026 點數", 9593, b25["pts"]),
    ("2025–2026 年化 %", 49.98, round(b25["ann"], 2)), ("2025–2026 獲利因子", 3.19, round(b25["pf"], 2)),
    ("2025–2026 平倉後 MDD 點", 1092, b25["mdd"]), ("2025–2026 扣掉最大一筆點數", 6407, b25["ex_max"]),
    ("MC 盤中最大策略虧損 點", 2322, -mc_dd_money / PT),
    ("MC 滑價支付（元）", None, float(mc_field("策略分析", "滑價支付"))), ("MC 佣金支付（元）", None, float(mc_field("策略分析", "佣金支付"))),
    ("MC 策略在市場的時間 %", None, float(mc_field("策略分析", "策略在市場的時間百分比"))),
    ("MC 回測基本假設（限價單）", None, str(mc_field("設定", "回測基本假設"))),
    ("MC 交易序列 Z 值", None, float(mc_field("交易分析", "Z值"))),
]
A1 = pd.DataFrame(claims, columns=["項目", "團隊主張", "本次重算或 MC 欄位"])


def same(a, b):
    if a is None or (isinstance(a, float) and a != a):
        return "（無主張，只列出）"
    try:
        return "相符" if abs(float(a) - float(b)) < 0.006 * max(1, abs(float(a))) else "不符"
    except (TypeError, ValueError):
        return "（文字）"


A1["核對"] = [same(a, b) for a, b in zip(A1["團隊主張"], A1["本次重算或 MC 欄位"])]
TABLES["A1_reproduce"] = A1
print(A1.to_string(index=False))
R["A1"] = dict(b20=b20, b25=b25, mc_dd_pts=-mc_dd_money / PT)

# ======================================================================
# 原始資料
# ======================================================================
df = pd.read_csv(RAW, skipinitialspace=True, usecols=range(9))
df.columns = [c.strip("<> ") for c in df.columns]
ud = pd.Index(df.Date.unique())
dmap = pd.Series(pd.to_datetime(ud, format="%Y/%m/%d"), index=ud)
MOD = (df.Time.str.slice(0, 2).astype(np.int64) * 60 + df.Time.str.slice(3, 5).astype(np.int64)).to_numpy()
TS = (df.Date.map(dmap) + pd.to_timedelta(MOD, unit="m")).to_numpy()
O, H, L, C, V = (df[c].to_numpy(float) for c in ("Open", "High", "Low", "Close", "TotalVolume"))
N = len(O)
TSI = TS.astype("datetime64[m]").astype(np.int64)
gap = np.diff(TSI, prepend=TSI[0])
SESS = np.cumsum(gap > 60)
NOW_PX = float(C[-1])
tod = pd.Series(MOD).value_counts()
dq = dict(
    rows=N, first=str(pd.Timestamp(TS[0])), last=str(pd.Timestamp(TS[-1])), last_close=NOW_PX, sha256=sha(RAW),
    monotonic=bool((np.diff(TSI) > 0).all()), dup=int((np.diff(TSI) == 0).sum()),
    ohlc_bad=int(((L > np.minimum(O, C)) | (H < np.maximum(O, C)) | (L > H) | (O <= 0)).sum()),
    bars_0845=int(tod.get(525, 0)), bars_0846=int(tod.get(526, 0)), bars_1345=int(tod.get(825, 0)), bars_1346=int(tod.get(826, 0)),
    bars_1500=int(tod.get(900, 0)), bars_1501=int(tod.get(901, 0)), bars_0500=int(tod.get(300, 0)), bars_0501=int(tod.get(301, 0)),
)
dq["time_is_bar_end"] = dq["bars_0845"] == 0 and dq["bars_1500"] == 0 and dq["bars_0846"] > 0 and dq["bars_1501"] > 0
R["data"] = dq
print("資料：", dq)

# 60 分 K（照時段範本：日盤 08:45 起、夜盤 15:00 起，每 60 分一根，時間＝結束時間）
in_day = (MOD > 525) & (MOD <= 825)
el = np.where(in_day, MOD - 525, np.where(MOD > 900, MOD - 900, MOD + 1440 - 900))
slot = (el - 1) // 60
key = SESS * 100 + slot
st_idx = np.flatnonzero(np.r_[True, np.diff(key) != 0])
en_idx = np.r_[st_idx[1:] - 1, N - 1]
bO, bH, bL = O[st_idx], np.maximum.reduceat(H, st_idx), np.minimum.reduceat(L, st_idx)
bC, bV = C[en_idx], np.add.reduceat(V, st_idx)
bDay, bSlot, bSess = in_day[st_idx], slot[st_idx], SESS[st_idx]
bLast = np.where(bDay, bSlot == 4, bSlot == 13)
bEndMod = MOD[en_idx]
NB = len(bO)
bTS = TS[en_idx]
print(f"60 分 K：{NB} 根；讀檔與組 K 共 {time.time() - T0:.1f} 秒")

# ======================================================================
# A2. 前視檢查：用原始 1 分 K 獨立重算每一組的訊號（只用訊號 K 收盤以前的資料）
# ======================================================================
ent_idx = np.searchsorted(TSI, py.entry_time.to_numpy().astype("datetime64[m]").astype(np.int64))
sid_code = np.where(bDay, 0, 100) + bSlot
audit = []
for i, r in py.iterrows():
    ie = ent_idx[i]
    k = int(np.searchsorted(en_idx, ie - 1, side="right") - 1)      # 最後一根「最後一分鐘 ≤ 進場前一分鐘」的 60 分 K
    o, h, l, c, v = bO[k], bH[k], bL[k], bC[k], bV[k]
    body, lw, uw = abs(c - o), min(o, c) - l, h - max(o, c)
    prev_same = np.flatnonzero(sid_code[:k] == sid_code[k])[-10:]
    med = float(np.median(bV[prev_same])) if len(prev_same) == 10 else 0.0
    vr = v / med if med > 0 else 0.0
    c1, c5 = bC[k - 1], bC[k - 5]
    drop = 100 * (c5 - c1) / c5
    t_now, t_old = bC[k - 40:k].sum(), bC[k - 47:k - 7].sum()
    ma5, ma10, ma20 = bC[k - 5:k].mean(), bC[k - 10:k].mean(), bC[k - 20:k].mean()
    stop = float(np.floor(min(o, c) - lw * 0.3333333))
    tgt = float(bH[k - 5:k].max())
    conds = dict(down=c1 < c5, drop=drop > 0.3, trend=(t_now <= t_old) and not (ma5 > ma10 > ma20),
                 body=body >= 1, wick=lw >= body, upper=uw <= body, minwick=lw * 100 >= 0.3 * c, vol=vr >= 1.25,
                 notlast=not bLast[k])
    audit.append(dict(entry_time=r.entry_time, signal_bar_end=pd.Timestamp(bTS[k]), last_minute_before_entry=pd.Timestamp(TS[ie - 1]),
                      signal_end_before_entry=bool(en_idx[k] < ie), entry_minute_gap=int(ie - en_idx[k]),
                      fill_is_open=bool(O[ie] == r.entry), stop_calc=stop, stop_trade=r.stop, target_calc=tgt, target_trade=r.target,
                      stop_ok=stop == r.stop, target_ok=tgt == r.target, volratio=round(vr, 3), drop_pct=round(drop, 3),
                      all_conditions=all(conds.values()), **{f"c_{a}": b for a, b in conds.items()}))
AUD = pd.DataFrame(audit)
TABLES["A2_signal_audit"] = AUD
A2 = dict(n=len(AUD), all_cond=int(AUD.all_conditions.sum()), stop_ok=int(AUD.stop_ok.sum()), target_ok=int(AUD.target_ok.sum()),
          fill_open=int(AUD.fill_is_open.sum()), before=int(AUD.signal_end_before_entry.sum()),
          gap1=int((AUD.entry_minute_gap == 1).sum()), gap_hist=AUD.entry_minute_gap.value_counts().to_dict(),
          entry_minutes=pd.Series([t.minute for t in py.entry_time]).value_counts().to_dict())
R["A2"] = A2
print("A2 前視：", A2)

# ======================================================================
# A3. 換月：結算日 13:30 → 15:01 的跳空 vs 平常 13:45 → 15:01；交易與訊號窗是否跨換月
# ======================================================================
settle = pd.to_datetime(pd.read_csv(FIN / "settle_days.csv").settle_day).dt.normalize()
day_dates = pd.to_datetime(TS).normalize()
rows_g = []
night_start = np.flatnonzero((MOD == 901) | ((MOD > 900) & (MOD <= 960) & (np.r_[True, np.diff(SESS) != 0])))
for j in night_start:
    if j == 0 or SESS[j] == SESS[j - 1]:
        continue
    p = j - 1
    d = day_dates[p]
    if day_dates[j] != d or not (MOD[p] > 525 and MOD[p] <= 825):
        continue
    rows_g.append(dict(day=d, last_day_bar=int(MOD[p]), gap=O[j] - C[p], gap_pct=100 * (O[j] - C[p]) / C[p], settle=d in set(settle)))
G = pd.DataFrame(rows_g)
gs, gn = G[G.settle], G[~G.settle]
roll_bound = [int(np.flatnonzero((day_dates == d) & (MOD > 900))[0]) for d in settle if ((day_dates == d) & (MOD > 900)).any()]
roll_bar = np.searchsorted(st_idx, roll_bound)                    # 換月後第一根 60 分 K 的編號
sig_k = np.searchsorted(en_idx, ent_idx - 1, side="right") - 1
since = np.array([k - roll_bar[roll_bar <= k].max() + 1 if (roll_bar <= k).any() else 10 ** 6 for k in sig_k])
cross_trade = int(sum(SESS[a] != SESS[np.searchsorted(TSI, pd.Timestamp(x).to_datetime64().astype("datetime64[m]").astype(np.int64))]
                      for a, x in zip(ent_idx, py.exit_time)))
A3 = dict(settle_days=len(settle), roll_n=len(gs), roll_gap_mean=gs.gap.mean(), roll_gap_median_abs=gs.gap.abs().median(),
          roll_gap_pct_median_abs=gs.gap_pct.abs().median(), normal_gap_median_abs=gn.gap.abs().median(),
          normal_gap_pct_median_abs=gn.gap_pct.abs().median(), roll_gap_2026_mean=gs[gs.day.dt.year == 2026].gap.mean(),
          normal_gap_2026_mean=gn[gn.day.dt.year == 2026].gap.mean(),
          trades_cross_session=cross_trade, sig_window5_spans_roll=int((since <= 5).sum()),
          sig_trend47_spans_roll=int((since <= 47).sum()), trades=len(py))
py["bars_since_roll"] = since
py["wave_window_spans_roll"] = since <= 5
py["trend_window_spans_roll"] = since <= 47
roll_gap_by_bar = dict(zip(roll_bar, gs.sort_values("day").gap.to_numpy())) if len(gs) == len(roll_bar) else {}
py["roll_gap_in_window"] = [roll_gap_by_bar.get(int(roll_bar[roll_bar <= k].max()), np.nan) if s <= 47 else np.nan for k, s in zip(sig_k, since)]
A3["trend_span_trades_pts"] = float(py.loc[py.trend_window_spans_roll, "net_pts"].sum())
A3["trend_span_trades_2026"] = int((py.trend_window_spans_roll & (py.entry_time.dt.year == 2026)).sum())
TABLES["A3_rollover_gaps"] = G
TABLES["A3_trend_window_roll_trades"] = py.loc[py.trend_window_spans_roll, ["entry_time", "net_pts", "bars_since_roll", "roll_gap_in_window"]]
R["A3"] = A3
print("A3 換月：", A3)
print(TABLES["A3_trend_window_roll_trades"].to_string())

# ======================================================================
# B4–B5. 逐筆統計（點數與佔名目 %）、集中度
# ======================================================================
py["ret_pct"] = 100 * py.net_pts / (2 * py.entry)            # 每口佔進場名目的 %
py["year"] = py.entry_time.dt.year
mcg["ret_pct"] = 100 * mcg.net_pts / (2 * mcg.entry)
SETS = {"2018–2025（Python，含暖機單）": py[py.year <= 2025], "2026（MC＝Python）": py[py.year == 2026],
        "2020–2026（MC 72 組）": mcg, "2018–2026（Python 78 組）": py}


def boot_ci(x, n=20000):
    x = np.asarray(x, float)
    mus = x[rng.integers(0, len(x), (n, len(x)))].mean(1)
    return np.percentile(mus, [2.5, 97.5])


b4 = []
for name, t in SETS.items():
    for col, unit in (("net_pts", "點（2 口）"), ("ret_pct", "% 名目（每口）")):
        x = t[col].to_numpy(float)
        lo, hi = boot_ci(x)
        k = int((x > 0).sum())
        wl, wh = wilson(k, len(x))
        b4.append(dict(期間=name, 單位=unit, 組數=len(x), 平均=x.mean(), 中位數=np.median(x), 標準差=x.std(ddof=1),
                       t值=x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), boot95下=lo, boot95上=hi, 勝率=100 * k / len(x),
                       Wilson95下=wl, Wilson95上=wh, 合計=x.sum(), 獲利因子=pf(x), 偏態=pd.Series(x).skew(), 峰態=pd.Series(x).kurt()))
B4 = pd.DataFrame(b4)
TABLES["B4_trade_stats"] = B4
print(B4.round(3).to_string(index=False))

yr = py.groupby("year").agg(組數=("net_pts", "size"), 點數=("net_pts", "sum"), 平均點數=("net_pts", "mean"),
                           勝率=("net_pts", lambda s: 100 * (s > 0).mean()), 名目報酬合計pct=("ret_pct", "sum"),
                           平均進場價=("entry", "mean")).reset_index()
TABLES["B5_yearly"] = yr
conc = []
for name, t in SETS.items():
    x = np.sort(t.net_pts.to_numpy(float))[::-1]
    xr = np.sort(t.ret_pct.to_numpy(float))[::-1]
    for kk in (0, 1, 3, 5):
        conc.append(dict(期間=name, 拿掉最好幾筆=kk, 剩餘點數=x[kk:].sum(), 剩餘比例pct=100 * x[kk:].sum() / x.sum() if x.sum() else np.nan,
                         剩餘名目報酬pct=xr[kk:].sum(), 剩餘平均點數=x[kk:].mean(), 剩餘t值=x[kk:].mean() / (x[kk:].std(ddof=1) / np.sqrt(len(x) - kk))))
B5 = pd.DataFrame(conc)
TABLES["B5_concentration"] = B5
print(yr.round(1).to_string(index=False))
print(B5.round(2).to_string(index=False))
mon = py[py.year == 2026].groupby(py.entry_time.dt.to_period("M")).net_pts.agg(["size", "sum"]).reset_index()
mon.columns = ["月份", "組數", "點數"]
TABLES["B5_monthly_2026"] = mon
top3m = mon.sort_values("點數", ascending=False).head(3)
print(mon.to_string(index=False))
R["B5_months"] = dict(top3=list(map(str, top3m["月份"])), top3_pts=float(top3m["點數"].sum()), share=float(top3m["點數"].sum() / mon["點數"].sum()),
                      months_with_trades=len(mon), months_negative=int((mon["點數"] < 0).sum()))
R["B5"] = dict(share_2026_of_2020_26=float(py[py.year == 2026].net_pts.sum() / mcg.net_pts.sum()),
               pts_2020_2025=float(mcg[mcg.entry_time.dt.year <= 2025].net_pts.sum()),
               top1_share=float(mcg.net_pts.max() / mcg.net_pts.sum()))

# ======================================================================
# 持有路徑（出場腿）
# ======================================================================
leg_rows = []
for i, r in py.iterrows():
    ie = ent_idx[i]
    L_ = lg[lg.entry_time == r.entry_time]
    for q in L_.itertuples():
        il = int(np.searchsorted(TSI, np.datetime64(q.time, "m").astype(np.int64)))
        leg_rows.append(dict(trade=i, name=q.name, il=il, off=il - ie, price=q.price, qty=q.qty,
                             slip=0.0 if q.name == "HM_Target" else SLIP, open_at=O[il], hi_at=H[il]))
LEG = pd.DataFrame(leg_rows)
py["cost"] = py.gross_pts - py.net_pts
py["ix_last"] = LEG.groupby("trade").il.max().reindex(py.index).to_numpy()
mk_leg = LEG[LEG.name != "HM_Target"]
A2["market_leg_fill_is_open"] = int((mk_leg.price == mk_leg.open_at).sum())
A2["market_legs"] = len(mk_leg)

# ======================================================================
# C9. 隨機進場安慰劑（向量化）：同期間、同筆數、同每口持有分鐘數、同成本、只做多
#     (a) 任何一分鐘進場；(b) 只在「60 分 K 收盤、前 1 根 < 前 5 根且跌幅 > 0.3%」後一分鐘進場（不看槌子與量）
# ======================================================================
down_k = np.zeros(NB, bool)
down_k[5:] = (bC[4:-1] < bC[:-5]) & (100 * (bC[:-5] - bC[4:-1]) / bC[:-5] > 0.3)
late_k = np.where(bDay, bSlot >= 3, bSlot >= 12)             # 13:45/12:45、05:00/04:00 收的那根不進場
cond_entry = en_idx[down_k & ~late_k & ~bLast] + 1
cond_entry = cond_entry[cond_entry < N]
cond_entry = cond_entry[SESS[cond_entry] == SESS[cond_entry - 1]]
YEAR = pd.DatetimeIndex(TS).year.to_numpy()


def placebo(sel, pool_kind):
    tr = py.loc[sel]
    years = sorted(set(tr.year))
    tot_pts = np.zeros(NPLACEBO)
    tot_pct = np.zeros(NPLACEBO)
    in_period = np.isin(YEAR, years)
    for i, r in tr.iterrows():
        legs = LEG[LEG.trade == i]
        hmax = int(legs.off.max())
        if pool_kind == "a":
            cand = np.flatnonzero(in_period[:N - hmax] & (SESS[:N - hmax] == SESS[hmax:]))
        else:
            ce = cond_entry[(cond_entry + hmax < N)]
            ce = ce[np.isin(YEAR[ce], years) & (SESS[ce] == SESS[ce + hmax])]
            cand = ce
        e = rng.choice(cand, NPLACEBO)
        pnl = np.zeros(NPLACEBO)
        for q in legs.itertuples():
            pnl += q.qty * (O[e + q.off] - O[e])
        pnl -= r.cost
        tot_pts += pnl
        tot_pct += 100 * pnl / (2 * O[e])
    act_pts, act_pct = tr.net_pts.sum(), tr.ret_pct.sum()
    z_pts = (act_pts - tot_pts.mean()) / tot_pts.std(ddof=1)
    z_pct = (act_pct - tot_pct.mean()) / tot_pct.std(ddof=1)
    nd = NormalDist()
    return dict(n=len(tr), actual_pts=act_pts, placebo_mean_pts=tot_pts.mean(), placebo_p95_pts=np.percentile(tot_pts, 95),
                p_pts=(1 + (tot_pts >= act_pts).sum()) / (1 + NPLACEBO), z_pts=z_pts, p_normal_pts=1 - nd.cdf(z_pts),
                actual_pct=act_pct, placebo_mean_pct=tot_pct.mean(),
                p_pct=(1 + (tot_pct >= act_pct).sum()) / (1 + NPLACEBO), z_pct=z_pct, p_normal_pct=1 - nd.cdf(z_pct), pool=len(cand))


c9 = []
for nm, sel in (("2018–2025", py.year <= 2025), ("2026", py.year == 2026), ("2020–2026（MC 72 組）", (py.entry_time >= "2020-01-01") & (py.entry_time != WARM))):
    for kind, lab in (("a", "任意分鐘進場"), ("b", "下跌波後的 60 分收盤（不看槌子與量）")):
        d = placebo(sel, kind)
        c9.append(dict(期間=nm, 對照組=lab, **d))
C9 = pd.DataFrame(c9)
TABLES["C9_placebo"] = C9
print(C9.round(4).to_string(index=False))

# ======================================================================
# C10. 同期台指期漲幅、在場時間、每單位曝險
# ======================================================================
c10 = []
for nm, y0, y1, sel in (("2018–2025", 2018, 2025, py.year <= 2025), ("2026", 2026, 2026, py.year == 2026),
                        ("2020–2026", 2020, 2026, (py.entry_time >= "2020-01-01") & (py.entry_time != WARM))):
    m_ = (YEAR >= y0) & (YEAR <= y1)
    ii = np.flatnonzero(m_)
    first, last = O[ii[0]], C[ii[-1]]
    tr = py.loc[sel]
    lot_min = sum(int((LEG[LEG.trade == i].off * LEG[LEG.trade == i].qty).sum()) for i in tr.index)
    pos_min = int((tr.ix_last - ent_idx[tr.index]).sum())
    drift_per_bar = (last - first) / len(ii)
    c10.append(dict(期間=nm, 台指期起=first, 台指期迄=last, 漲跌點=last - first, 漲跌pct=100 * (last / first - 1),
                    交易分鐘數=len(ii), 持倉分鐘數=pos_min, 在場比例pct=100 * pos_min / len(ii), 口分鐘=lot_min,
                    策略毛點=tr.gross_pts.sum(), 策略淨點=tr.net_pts.sum(), 同曝險的買進持有點=drift_per_bar * lot_min,
                    策略每口小時點=60 * tr.gross_pts.sum() / lot_min, 買進持有每口小時點=60 * drift_per_bar))
C10 = pd.DataFrame(c10)
TABLES["C10_exposure"] = C10
print(C10.round(3).to_string(index=False))
# 逐年波動（60 分 K 振幅 %）與逐年每口名目報酬：看優勢是否只在高波動年
bYear = pd.DatetimeIndex(bTS).year.to_numpy()
vol_y = pd.DataFrame(dict(year=bYear, rng=100 * (bH - bL) / bO)).groupby("year").rng.median().rename("60分K振幅中位數pct")
ret_y = py.groupby("year").ret_pct.agg(["size", "mean", "sum"]).rename(columns={"size": "組數", "mean": "每組平均名目pct", "sum": "名目合計pct"})
VY = pd.concat([vol_y, ret_y], axis=1).reset_index().rename(columns={"index": "year"})
TABLES["C10_vol_by_year"] = VY
print(VY.round(3).to_string(index=False))
R["C10_vol_corr"] = float(VY.dropna()[["60分K振幅中位數pct", "每組平均名目pct"]].corr(method="spearman").iloc[0, 1])

# ======================================================================
# D11. 盤中風險：MAE、逐分鐘權益（含持倉浮動）MDD、最大 60 分 K 跌幅
# ======================================================================
d11, eq_path = [], []
E0 = 0.0
mc_set = set(mcg.entry_time)
for i, r in py.iterrows():
    ie, ix = ent_idx[i], int(r.ix_last)
    legs = LEG[LEG.trade == i].sort_values("il")
    mins = np.arange(ie, ix)
    closed_q = np.zeros(len(mins))
    real = np.zeros(len(mins))
    for q in legs.itertuples():
        done = mins >= q.il
        closed_q += done * q.qty
        real += done * (q.qty * (q.price - r.entry) - q.slip * q.qty)
    open_q = 2 - closed_q
    mtm_low = real + open_q * (L[mins] - r.entry) - 2 * SLIP
    mtm_close = real + open_q * (C[mins] - r.entry) - 2 * SLIP
    mtm_high = real + open_q * (H[mins] - r.entry) - 2 * SLIP
    lot_mae = float(L[ie:ix].min() - r.entry) if ix > ie else 0.0
    lot_mfe = float(H[ie:ix].max() - r.entry) if ix > ie else 0.0
    d11.append(dict(entry_time=r.entry_time, entry=r.entry, stop=r.stop, stop_dist=r.entry - r.stop, net_pts=r.net_pts,
                    mae_lot=lot_mae, mfe_lot=lot_mfe, mae_pct=100 * lot_mae / r.entry, worst_mtm_2lots=float(mtm_low.min()) if len(mins) else 0.0,
                    mae_beyond_stop=-(lot_mae + (r.entry - r.stop)), in_mc=r.entry_time in mc_set,
                    hold_min=ix - ie, exits=r.exits))
    if r.entry_time in mc_set:
        eq_path.append(pd.DataFrame(dict(t=TS[mins], low=E0 + mtm_low, close=E0 + mtm_close, high=E0 + mtm_high)))
        E0 += r.net_pts
        eq_path.append(pd.DataFrame(dict(t=[TS[ix]], low=[E0], close=[E0], high=[E0])))
D11 = pd.DataFrame(d11)
EQ = pd.concat(eq_path, ignore_index=True)


def dd(peak_series, trough_series):
    pk = np.maximum.accumulate(np.maximum(peak_series, 0))
    v = pk - trough_series
    j = int(np.argmax(v))
    return float(v[j]), pd.Timestamp(EQ.t.iloc[j])


dd_cc, t_cc = dd(EQ.close.to_numpy(), EQ.close.to_numpy())
dd_hl, t_hl = dd(EQ.high.to_numpy(), EQ.low.to_numpy())
dd_cl, t_cl = dd(EQ.close.to_numpy(), EQ.low.to_numpy())
# 60 分 K 最大跌幅（2018 起）
prev_c = np.r_[np.nan, bC[:-1]]
same_s = np.r_[False, bSess[1:] == bSess[:-1]]
oc = 100 * (bO - bC) / bO
ol = 100 * (bO - bL) / bO
cl = np.where(same_s, 100 * (prev_c - bL) / prev_c, np.nan)
cc = np.where(same_s, 100 * (prev_c - bC) / prev_c, np.nan)
worst = {}
for nm, arr in (("開到收", oc), ("開到低", ol), ("前收到低（同盤）", cl), ("前收到收（同盤）", cc)):
    j = int(np.nanargmax(arr))
    pts_now = arr[j] / 100 * NOW_PX
    worst[nm] = dict(pct=float(arr[j]), when=str(pd.Timestamp(bTS[j])), pts_at_now=pts_now, money_2big=2 * pts_now * PT,
                     pct_of_cap=100 * 2 * pts_now * PT / CAP, p99_9=float(np.nanpercentile(arr, 99.9)))
D11s = dict(mc_intraday_dd=-mc_dd_money / PT, closed_mdd=b20["mdd"], my_dd_close_close=dd_cc, my_dd_close_close_at=str(t_cc),
            my_dd_high_low=dd_hl, my_dd_high_low_at=str(t_hl), my_dd_close_low=dd_cl, my_dd_close_low_at=str(t_cl),
            max_mae_lot=float(D11.mae_lot.min()), max_mae_when=str(D11.loc[D11.mae_lot.idxmin(), "entry_time"]),
            max_mae_pct=float(D11.mae_pct.min()), worst_mtm_2lots=float(D11.worst_mtm_2lots.min()),
            worst_mtm_when=str(D11.loc[D11.worst_mtm_2lots.idxmin(), "entry_time"]),
            mae_beyond_stop_n=int((D11.mae_beyond_stop > 0).sum()), mae_beyond_stop_max=float(D11.mae_beyond_stop.max()),
            stop_dist_median=float(D11.stop_dist.median()), stop_dist_2026_median=float(D11[D11.entry_time.dt.year == 2026].stop_dist.median()),
            stop_dist_max=float(D11.stop_dist.max()), worst_60m=worst)
TABLES["D11_mae"] = D11
R["D11"] = D11s
print("D11：", json.dumps(D11s, ensure_ascii=False, default=str, indent=1))

# ======================================================================
# D12. 名目槓桿
# ======================================================================
D12 = dict(price=NOW_PX, big_notional_2=2 * NOW_PX * PT, big_lev=2 * NOW_PX * PT / CAP, micro_notional_2=2 * NOW_PX * PT_MICRO,
           micro_lev=2 * NOW_PX * PT_MICRO / CAP_MICRO, mc_account_needed=float(mc_field("策略分析", "帳戶所需金額")))
R["D12"] = D12
print("D12：", D12)

# ======================================================================
# D13. 成本：進場那一分鐘的波動、手續費與期交稅、滑價加倍、限價「觸價即成交」
#   手續費與稅率口徑：STEP4_data_cost_20261127.md 第 3 節（大台每邊 32 元；期交稅每邊＝名目 × 0.002%，由表內 37,854 → 151.42 元反推）
# ======================================================================
COMM, TAX = 32.0, 0.00002
ent_rng = H[ent_idx] - L[ent_idx]
ent_gap = O[ent_idx] - C[ent_idx - 1]
any_46_01 = np.flatnonzero(((MOD % 60 == 46) & in_day) | ((MOD % 60 == 1) & ~in_day))
r26 = any_46_01[YEAR[any_46_01] == 2026]
sides = 4
fee_pts = (sides * COMM + sides * py.entry * PT * TAX) / PT       # 每組 2 口來回 4 個口邊（近似：出場價用進場價）
py["fee_pts"] = fee_pts
py["net_fee"] = py.net_pts - fee_pts
py["net_slip2"] = py.net_pts - py.cost
py["net_slip2_fee"] = py.net_slip2 - fee_pts
d13 = []
for nm, sel in (("2018–2025", py.year <= 2025), ("2026", py.year == 2026), ("2020–2026（MC 72 組）", (py.entry_time >= "2020-01-01") & (py.entry_time != WARM)),
                ("2025–2026", py.entry_time >= "2025-01-01")):
    t = py.loc[sel]
    years = (END - max(t.entry_time.min().normalize().replace(month=1, day=1), pd.Timestamp("2018-01-01"))).days / 365.25
    d13.append(dict(期間=nm, 組數=len(t), 原淨點=t.net_pts.sum(), 手續費稅點=t.fee_pts.sum(), 扣費後淨點=t.net_fee.sum(),
                    滑價加倍淨點=t.net_slip2.sum(), 滑價加倍且扣費淨點=t.net_slip2_fee.sum(),
                    扣費後變化pct=100 * (t.net_fee.sum() / t.net_pts.sum() - 1), 滑價加倍變化pct=100 * (t.net_slip2.sum() / t.net_pts.sum() - 1),
                    兩者變化pct=100 * (t.net_slip2_fee.sum() / t.net_pts.sum() - 1),
                    滑價加倍扣費PF=pf(t.net_slip2_fee), 滑價加倍扣費勝率=100 * (t.net_slip2_fee > 0).mean()))
D13 = pd.DataFrame(d13)
# 限價單：觸價（最高價＝限價）就算成交的筆數
tg = LEG[LEG.name == "HM_Target"].copy()
tg["limit"] = [py.loc[t, "target"] + 1 for t in tg.trade]
tg["touch_only"] = (tg.hi_at == tg.limit) & (tg.open_at < tg.limit)
tg["pts_leg"] = [q.price - py.loc[q.trade, "entry"] for q in tg.itertuples()]
D13s = dict(entry_range_median=float(np.median(ent_rng)), entry_range_2026_median=float(np.median(ent_rng[py.year == 2026])),
            entry_range_mean=float(ent_rng.mean()), entry_gap_abs_median=float(np.median(np.abs(ent_gap))),
            entry_gap_abs_2026_median=float(np.median(np.abs(ent_gap[py.year == 2026]))),
            all_4601_range_2026_median=float(np.median(H[r26] - L[r26])), all_4601_range_2026_p90=float(np.percentile(H[r26] - L[r26], 90)),
            fee_pts_per_trade_now=(sides * COMM + sides * NOW_PX * PT * TAX) / PT,
            target_legs=len(tg), target_touch_only=int(tg.touch_only.sum()), target_touch_only_pts=float(tg[tg.touch_only].pts_leg.sum()),
            target_legs_pts=float(tg.pts_leg.sum()))
TABLES["D13_costs"] = D13
TABLES["D13_target_fills"] = tg
R["D13"] = D13s
print(D13.round(2).to_string(index=False))
print("D13：", D13s)

# ======================================================================
# E14–E16. 前瞻標準（凍結）的誤判率與檢定力（bootstrap）
# ======================================================================
MAX_LOSS, MDD_PASS, MDD_STOP = -1092, 1638, 2322


def judge(sample_pts, n_tr, nsim=NSIM):
    x = sample_pts[rng.integers(0, len(sample_pts), (nsim, n_tr))]
    eq = np.cumsum(x, 1)
    pk = np.maximum.accumulate(np.maximum(eq, 0), 1)
    mdd = (pk - eq).max(1)
    tot = eq[:, -1]
    win = (x > 0).mean(1) * 100
    gp = np.where(x > 0, x, 0).sum(1)
    gl = -np.where(x < 0, x, 0).sum(1)
    pfv = np.where(gl > 0, gp / np.where(gl > 0, gl, 1), 99.0)
    stop = ((x < MAX_LOSS).any(1)) | (mdd > MDD_STOP)
    passed = (tot > 0) & (win >= 50) & (pfv >= 1.5) & (mdd <= MDD_PASS)
    return dict(p_pass=float((passed & ~stop).mean()), p_pass_ignoring_stop=float(passed.mean()), p_stop=float(stop.mean()),
                p_stop_single=float((x < MAX_LOSS).any(1).mean()), p_stop_mdd=float((mdd > MDD_STOP).mean()))


pre = py[py.year <= 2025]
y26 = py[py.year == 2026]
scal_pre = (pre.net_pts / pre.entry * NOW_PX).to_numpy()          # 換算到目前價位（41,596）的點數
scal_26 = (y26.net_pts / y26.entry * NOW_PX).to_numpy()
raw26 = y26.net_pts.to_numpy(float)
SC = {
    "無優勢 A：2018–2025 逐筆（換算到目前價位，原平均）": scal_pre,
    "無優勢 B：2018–2025 逐筆（換算到目前價位，平均移到 0）": scal_pre - scal_pre.mean(),
    "無優勢 C：2026 逐筆（原點數，平均移到 0）": raw26 - raw26.mean(),
    "無優勢 D：2026 逐筆（換算到目前價位，平均移到 0）": scal_26 - scal_26.mean(),
    "有優勢 E：2026 逐筆（原點數）": raw26,
    "有優勢 F：2026 逐筆（換算到目前價位）": scal_26,
    "有優勢 G：2020–2026 MC 72 組（換算到目前價位）": (mcg.net_pts / mcg.entry * NOW_PX).to_numpy(),
}
e14 = []
for nm, arr in SC.items():
    for n_tr in (10, 20):
        e14.append(dict(情境=nm, 組數=n_tr, 樣本平均=float(arr.mean()), **judge(arr, n_tr)))
E14 = pd.DataFrame(e14)
# E16：頻率與期限
yrs_all = (pd.Timestamp("2026-12-03") - pd.Timestamp("2018-01-02")).days / 365.25
yrs_26 = (pd.Timestamp("2026-12-03") - pd.Timestamp("2026-01-01")).days / 365.25
yrs_20 = (pd.Timestamp("2026-12-03") - pd.Timestamp("2020-01-01")).days / 365.25
rates = {"2018–2026（78 組）": 78 / yrs_all / 12, "2020–2026（MC 72 組）": 72 / yrs_20 / 12, "2026（28 組）": len(y26) / yrs_26 / 12}
months_to_deadline = (FWD_DEADLINE - FWD_START).days / 30.4375
e16 = []
for nm, lam in rates.items():
    mu = lam * months_to_deadline
    nd = rng.poisson(mu, NSIM)
    # 期限到時組數 < 20：用當時的組數判定；組數 0 視為不通過
    p_dead = {}
    for sc_nm, arr in (("無優勢 B", SC["無優勢 B：2018–2025 逐筆（換算到目前價位，平均移到 0）"]), ("有優勢 F", SC["有優勢 F：2026 逐筆（換算到目前價位）"])):
        ok = 0
        for n_tr, cnt in zip(*np.unique(np.minimum(nd, 20), return_counts=True)):
            if n_tr == 0:
                continue
            ok += cnt * judge(arr, int(n_tr), 4000)["p_pass"]
        p_dead[sc_nm] = ok / NSIM
    e16.append(dict(頻率口徑=nm, 每月組數=lam, 到10組月數=10 / lam, 到20組月數=20 / lam, 到期限月數=months_to_deadline,
                    期限前預期組數=mu, 期限前滿20組機率=float((nd >= 20).mean()), 期限判定通過率_無優勢B=p_dead["無優勢 B"],
                    期限判定通過率_有優勢F=p_dead["有優勢 F"]))
E16 = pd.DataFrame(e16)
TABLES["E14_forward_bootstrap"] = E14
TABLES["E16_forward_timing"] = E16
print(E14.round(4).to_string(index=False))
print(E16.round(3).to_string(index=False))

# ======================================================================
# F17. 治理：凍結雜湊、MC 與 Python 逐筆、事前標準、只增不改紀錄
# ======================================================================
FZ = (DOC / "HAMMER_V011_FREEZE_20261203.md").read_text(encoding="utf-8")
FW = (HERE / "hammer_v011_forward.py").read_text(encoding="utf-8")
frozen_txt = (HERE / "Hammer_Long_v0.0.11_frozen.txt").read_text(encoding="utf-8", errors="replace")
inp = re.search(r"Inputs:(.*?);", frozen_txt, re.S).group(1)
inp = re.sub(r"\{.*?\}", "", inp, flags=re.S)
names_vals = re.findall(r"(\w+)\(([^)]*)\)", inp)
mc_par = [p.strip() for p in str(mc_field("設定", "策略參數")).strip("() ").split(",")]


def numeq(a, b):
    try:
        return float(a) == float(b)
    except ValueError:
        return a.strip().lower() == b.strip().lower()


par_ok = len(names_vals) == len(mc_par) and all(numeq(v, p) for (_, v), p in zip(names_vals, mc_par))
hash_expect = {
    "scripts/research/rebound_20261127/Hammer_Long_v0.0.11_frozen.txt": "7352f15228c9e1a302f6a4d7e27bcfc6f0b4614aa3429c9dc91f6b40125d7d91",
    "scripts/research/rebound_20261127/hammer_v011_ref.py": "8a13da44c1924af19393dca3663e42f34fb053143b7756e774d909c954e1a15e",
    "scripts/research/rebound_20261127/Hammer_Long_v0.0.11.txt": "c4a2356c12be9b5d644bb868925a20fd238e8bd665c9887ab9e1aebc5fd90327",
    "docs/research/rebound_20261127/mc_reports/20261203_2153_v0.0.11_frozen_72trades.xls": "c659d0526cf6f9fb1ecc4f8e89d8cdd67a576836b20aaf17c8a73afd5cfc5e94",
}
f17 = []
for rel, h in hash_expect.items():
    got = sha(ROOT / rel)
    f17.append(dict(項目=f"雜湊 {Path(rel).name}", 預期=h[:16], 實際=got[:16], 結果="相符" if got == h else "不符"))
const = dict(MID_N=r"MID_N, FINAL_N, FINAL_DATE = 10, 20, pd.Timestamp\(\"2027-06-30\"\)", MAX=r"MAX_LOSS, MDD_PASS, MDD_STOP = -1092, 1638, 2322")
f17.append(dict(項目="前瞻程式常數＝凍結文件（10／20／2027-06-30）", 預期="一致", 實際=bool(re.search(const["MID_N"], FW)) and "前瞻滿 10 組" in FZ and "2027-06-30" in FZ,
                結果="相符" if re.search(const["MID_N"], FW) and "前瞻滿 10 組" in FZ else "不符"))
f17.append(dict(項目="前瞻程式常數＝凍結文件（−1,092／1,638／2,322）", 預期="一致", 實際=bool(re.search(const["MAX"], FW)) and "1,638" in FZ and "2,322" in FZ,
                結果="相符" if re.search(const["MAX"], FW) and "1,638" in FZ and "2,322" in FZ else "不符"))
f17.append(dict(項目="MC 報表參數字串＝凍結檔 Inputs 預設值（逐一）", 預期=f"{len(names_vals)} 個", 實際=f"{len(mc_par)} 個", 結果="相符" if par_ok else "不符"))
f17.append(dict(項目="MC 與 Python 逐組（72 組點數與進場價）", 預期="全同", 實際=f"{len(both)} 組相同", 結果="相符" if SELF["Python（拿掉暖機單）與 MC 逐組 72 組、點數完全相同"] else "不符"))
lat = pd.read_csv(DOC / "hammer_v011/forward/latest/trades.csv")
f17.append(dict(項目="前瞻最新一次重跑的逐筆＝凍結時逐筆", 預期="全同", 實際=f"{len(lat)} 列", 結果="相符" if lat.equals(pd.read_csv(FIN / "trades.csv")) else "不符"))
runs_p = DOC / "hammer_forward/FORWARD_RUNS.csv"
runs = pd.read_csv(runs_p) if runs_p.exists() else pd.DataFrame()
APPEND_PAT = 'runs.open("a"'
LEDGER_PAT = 'f.to_csv(OUTDIR / "FORWARD_LEDGER.csv"'
has_append = APPEND_PAT in FW
f17.append(dict(項目="FORWARD_RUNS.csv 存在、以附加模式寫（open 'a'）", 預期="是", 實際=f"{len(runs)} 列；附加模式={has_append}", 結果="相符" if runs_p.exists() and has_append else "不符"))
f17.append(dict(項目="FORWARD_LEDGER.csv／STATUS.md 每次整份重寫（不是只增不改）", 預期="—", 實際="to_csv／write_text 覆寫" if LEDGER_PAT in FW else "?", 結果="注意"))
f17.append(dict(項目="前瞻程式本身沒有被雜湊保護", 預期="—", 實際="HASHES 只含凍結 MC 檔與 ref" if "hammer_v011_forward.py" not in re.search(r"HASHES = \{(.*?)\}", FW, re.S).group(1) else "有", 結果="注意"))
F17 = pd.DataFrame(f17)
TABLES["F17_governance"] = F17
print(F17.to_string(index=False))

# ======================================================================
# 寫檔
# ======================================================================
for nm, t in TABLES.items():
    t.to_csv(OUT / f"{nm}.csv", index=False, encoding="utf-8-sig")
R.update(A2=A2, A3=A3, D13=D13s, runtime_sec=time.time() - T0, placebo_draws=NPLACEBO, nsim=NSIM, seed=20261204)
(OUT / "RESULTS_main.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"執行時間 {time.time() - T0:.1f} 秒")
print(f"INST_REVIEW 完成：自我檢查通過，輸出 {len(TABLES) + 1} 個檔案到 docs/research/rebound_20261127/inst_review")
