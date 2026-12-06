"""Hammer_Long v0.0.11 機構級盡職審查｜試驗次數、Deflated Sharpe Ratio、參數高原、PBO／CSCV（獨立審查）。
只讀：MC 報表、既有掃描 CSV、hammer_v007–v011 底下各設定的逐筆檔 trades.csv。不執行任何既有腳本、不改任何既有檔案。
執行（在專案根目錄，約 30–90 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_inst_review_trials.py
預期最後一行：INST_TRIALS 完成：自我檢查通過，輸出 N 個檔案到 docs/research/rebound_20261127/inst_review
口徑：逐筆報酬用「每口佔進場名目 %」＝淨點 ÷（2 × 進場價）× 100，避免 2018 年 1 萬點和 2026 年 4 萬點的點數不可比；點數版並列。
DSR 公式：Bailey & López de Prado (2014)。SR 是「每筆」夏普（不年化），T＝筆數。
"""
import hashlib
import itertools
import json
import math
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
from statistics import NormalDist

T0 = time.time()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
MCX = DOC / "mc_reports/20261203_2153_v0.0.11_frozen_72trades.xls"
FIN = DOC / "hammer_v011/fix/final/trades.csv"
WARM = pd.Timestamp("2020-01-30 16:01")
ND = NormalDist()
EG = 0.5772156649
R, TABLES = {}, {}

# ---------------- 自我檢查：MC 72 組、9,850 點、1,970,000 元 ----------------
t = pd.read_excel(MCX, sheet_name="交易明細", header=None).iloc[3:]
rows = [(pd.Timestamp(str(r[4])[:10] + " " + str(r[5])[:5]), float(r[8])) for r in t.itertuples(index=False)
        if isinstance(r[2], str) and r[2].startswith("進入")]
g = pd.DataFrame(rows, columns=["entry_time", "money"]).groupby("entry_time").money.sum()
SELF = {"MC 72 組": len(g) == 72, "MC 9,850 點": abs(g.sum() / 200 - 9850) < 1e-9, "MC 1,970,000 元": abs(g.sum() - 1_970_000) < 1e-6}
fin = pd.read_csv(FIN, parse_dates=["entry_time"])
f_mc = fin[(fin.entry_time >= "2020-01-01") & (fin.entry_time != WARM)]
SELF["Python 逐筆（拿掉暖機）72 組、9,850 點"] = len(f_mc) == 72 and abs(f_mc.net_pts.sum() - 9850) < 1e-9
for k, v in SELF.items():
    print(("通過｜" if v else "不通過｜") + "自我檢查：" + k)
assert all(SELF.values()), "自我檢查失敗，不寫任何輸出檔"
OUT.mkdir(parents=True, exist_ok=True)

# ======================================================================
# B6. 試驗次數（下限）
# ======================================================================
scan = [
    ("HAMMER_V007_PARAM_SCAN_20261202.csv", "rows"), ("HAMMER_V008_NEW_PARAM_SCAN_20261203.csv", "rows"),
    ("HAMMER_V008_SECOND_LOT_20261203.csv", "rows"), ("HAMMER_V009X_SLOTVOL_20261203.csv", "rows"),
    ("HAMMER_V009_COMBO_20261203.csv", "rows"), ("HAMMER_V009_FUNNEL_20261203.csv", "rows"),
    ("HAMMER_V009_PLATEAU_20261203.csv", "rows"), ("HAMMER_V009_RELAX_20261203.csv", "rows"),
    ("HAMMER_V010_OPT_A_vol_drop_20261203.csv", "rows"), ("HAMMER_V010_OPT_B_hammer_shape_20261203.csv", "rows"),
    ("HAMMER_V010_OPT_C_trend_20261203.csv", "rows"), ("HAMMER_V010_OPT_D_stop_target_20261203.csv", "rows"),
    ("HAMMER_V010_OPT_E_second_lot_20261203.csv", "rows"), ("HAMMER_V010_OPT_CHECK_20261203.csv", "rows"),
    ("HAMMER_V011_FIX_20261203.csv", "rows"), ("HAMMER_V011_DAYSTEPS_20261203.csv", "unique"),
    ("HAMMER_V011_NEIGHBORS_20261203.csv", "rows"), ("HAMMER_V011_VERSIONS_20261203.csv", "versions"),
]
b6 = []
for f, how in scan:
    d = pd.read_csv(DOC / f)
    if how == "unique":
        n = d[["表", "步", "項目"]].drop_duplicates().shape[0]
    elif how == "versions":
        n = d.shape[1] - 2
    else:
        n = len(d)
    b6.append(dict(來源=f, 計法=how, 設定數=n))
excluded = ["HAMMER_V009_MISSED_20261203.csv（漏掉的 K 棒，不是設定）", "HAMMER_V011_MOVESTOP_20261203.csv（逐筆）",
            "HAMMER_V010_DAYCHANGE_20261203.csv（摘要）", "HAMMER_V010_OPT_SUMMARY_20261203.csv（階段摘要）",
            "HAMMER_V010_TEARDOWN_TRADES_20261203.csv（逐筆）"]
csv_sum = sum(x["設定數"] for x in b6)

# 各設定逐筆檔（v007–v011；排除 forward／review）
files = [p for d in ("hammer_v007", "hammer_v008", "hammer_v009", "hammer_v010", "hammer_v011")
         for p in (DOC / d).rglob("trades.csv") if "forward" not in p.parts and "review" not in p.parts]
lists, fp_of = {}, {}
for p in files:
    d = pd.read_csv(p, usecols=lambda c: c in ("entry_time", "entry", "net_pts"))
    if d.empty:
        fp = "EMPTY"
    else:
        fp = hashlib.md5((d.entry_time.astype(str) + "|" + d.net_pts.astype(str)).str.cat(sep=";").encode()).hexdigest()
    fp_of[p] = fp
    if fp not in lists and fp != "EMPTY":
        d["entry_time"] = pd.to_datetime(d.entry_time)
        lists[fp] = (p, d)
FINAL_FP = fp_of[DOC / "hammer_v011/fix/final/trades.csv"]
h60 = sum(len(pd.read_csv(p)) for p in DOC.glob("hammer60_*/training.csv"))
team = dict(V010_OPT=1096, V011_CRITERIA=1114, V011_main_line74=1128, V011_summary=1140)
B6s = dict(csv_rows=csv_sum, trade_files=len(files), unique_trade_lists=len(lists), empty_lists=sum(v == "EMPTY" for v in fp_of.values()),
           hammer60_training_rows=h60, team_counts=team, final_in_universe=FINAL_FP in lists)
b6.append(dict(來源="（合計）掃描 CSV 列數", 計法="sum", 設定數=csv_sum))
b6.append(dict(來源="（合計）hammer_v007–v011 trades.csv 檔數", 計法="files", 設定數=len(files)))
b6.append(dict(來源="（合計）逐筆結果互不相同的設定（下限）", 計法="unique md5(entry_time,net_pts)", 設定數=len(lists)))
b6.append(dict(來源="（另計，未含）HAMMER60_* training.csv 列數（訓練窗×設定，不全獨立）", 計法="rows", 設定數=h60))
TABLES["B6_trials"] = pd.DataFrame(b6)
R["B6"] = B6s
print(TABLES["B6_trials"].to_string(index=False))
print("B6：", B6s)

# ======================================================================
# 宇宙：每個互不相同的設定，各期間的點數、名目 %、每筆 SR
# ======================================================================
P20, P25, PEND = pd.Timestamp("2020-01-01"), pd.Timestamp("2025-01-01"), pd.Timestamp("2026-12-04")
uni = []
for fp, (p, d) in lists.items():
    d = d[d.entry_time >= P20]
    if "entry" in d:
        d = d.assign(r=100 * d.net_pts / (2 * d.entry))
    a, b = d[d.entry_time < P25], d[d.entry_time >= P25]
    sr25 = b.r.mean() / b.r.std(ddof=1) if len(b) >= 10 and b.r.std(ddof=1) > 0 else np.nan
    uni.append(dict(fp=fp, path=str(p.relative_to(DOC)), n2024=len(a), pts2024=a.net_pts.sum(), pct2024=a.r.sum(), n2526=len(b),
                    pts2526=b.net_pts.sum(), pct2526=b.r.sum(), sr2526=sr25, last=d.entry_time.max()))
U = pd.DataFrame(uni)
U["is_final"] = U.fp == FINAL_FP
sp_pts = U[["pts2526", "pts2024"]].corr(method="spearman").iloc[0, 1]
sp_pct = U[["pct2526", "pct2024"]].corr(method="spearman").iloc[0, 1]
rk = U.assign(r25=U.pts2526.rank(pct=True), r24=U.pts2024.rank(pct=True))
fin_row = rk[rk.is_final].iloc[0]
top = rk.sort_values("pts2526", ascending=False)
B7u = dict(n_settings=len(U), spearman_2526_vs_2024_pts=sp_pts, spearman_2526_vs_2024_pct=sp_pct,
           final_pct_rank_2526=fin_row.r25, final_pct_rank_2024=fin_row.r24, final_pts2024=fin_row.pts2024,
           top10_by_2526_median_rank_2024=float(top.head(10).r24.median()), top50_by_2526_median_rank_2024=float(top.head(50).r24.median()),
           share_settings_2024_positive=float((U.pts2024 > 0).mean()), share_top50_2024_positive=float((top.head(50).pts2024 > 0).mean()),
           last_trade_min=str(U["last"].min()), last_trade_p10=str(U["last"].quantile(0.1)))
R["B7_universe"] = B7u
TABLES["B7_universe"] = U
print("B7 宇宙：", B7u)

# ======================================================================
# B7. 參數高原：鄰居表＋各階段最佳化表，2025–26 和 2020–24 的一致性
# ======================================================================
nb = pd.read_csv(DOC / "HAMMER_V011_NEIGHBORS_20261203.csv")
b7 = [dict(表="HAMMER_V011_NEIGHBORS（10 個鄰居）", 設定數=len(nb) - 1,
           v2526_min=nb["25–26 合計"].iloc[1:].min(), v2526_max=nb["25–26 合計"].iloc[1:].max(), v2526_final=nb["25–26 合計"].iloc[0],
           v2024_min=(nb["20–26 合計"] - nb["25–26 合計"]).iloc[1:].min(), v2024_max=(nb["20–26 合計"] - nb["25–26 合計"]).iloc[1:].max(),
           v2024_final=(nb["20–26 合計"] - nb["25–26 合計"]).iloc[0], spearman=np.nan, 入選列2020_24百分位=np.nan)]
for f in ["HAMMER_V010_OPT_A_vol_drop_20261203.csv", "HAMMER_V010_OPT_B_hammer_shape_20261203.csv", "HAMMER_V010_OPT_C_trend_20261203.csv",
          "HAMMER_V010_OPT_D_stop_target_20261203.csv", "HAMMER_V010_OPT_E_second_lot_20261203.csv", "HAMMER_V009_COMBO_20261203.csv",
          "HAMMER_V009_PLATEAU_20261203.csv"]:
    d = pd.read_csv(DOC / f)
    a, b = "2025-2026_點數", "2020-2024_點數"
    sel = d["分數"].idxmax() if "分數" in d and d["分數"].notna().any() else d[a].idxmax()
    b7.append(dict(表=f, 設定數=len(d), v2526_min=d[a].min(), v2526_max=d[a].max(), v2526_final=d.loc[sel, a],
                   v2024_min=d[b].min(), v2024_max=d[b].max(), v2024_final=d.loc[sel, b],
                   spearman=d[[a, b]].corr(method="spearman").iloc[0, 1], 入選列2020_24百分位=float(d[b].rank(pct=True).loc[sel])))
B7 = pd.DataFrame(b7)
TABLES["B7_plateau"] = B7
print(B7.round(3).to_string(index=False))

# ======================================================================
# B6b. Deflated Sharpe Ratio
# ======================================================================
fin["r"] = 100 * fin.net_pts / (2 * fin.entry)
samples = {"2025–2026（選參數的期間，33 組）": fin[fin.entry_time >= P25], "2020–2026（MC 72 組）": f_mc.assign(r=100 * f_mc.net_pts / (2 * f_mc.entry)),
           "2018–2026（Python 78 組）": fin, "2018–2025（Python 50 組）": fin[fin.entry_time < "2026-01-01"]}
v_cross = float(U.sr2526.dropna().var(ddof=1))
n_counted = len(lists)
dsr_rows = []
for nm, s in samples.items():
    for col, unit in (("r", "名目 %"), ("net_pts", "點")):
        x = s[col].to_numpy(float)
        T = len(x)
        sr = x.mean() / x.std(ddof=1)
        g3 = float(pd.Series(x).skew())
        g4 = float(pd.Series(x).kurt()) + 3
        for vlab, V in (("試驗間 SR 變異（宇宙實測）", v_cross), ("虛無下 SR 估計變異 1/T", 1 / T)):
            for N in (n_counted, 1140, 10, 50, 200, 1000):
                sr0 = math.sqrt(V) * ((1 - EG) * ND.inv_cdf(1 - 1 / N) + EG * ND.inv_cdf(1 - 1 / (N * math.e)))
                den = 1 - g3 * sr + (g4 - 1) / 4 * sr * sr
                z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(den) if den > 0 else np.nan
                psr0 = ND.cdf(sr * math.sqrt(T - 1) / math.sqrt(den)) if den > 0 else np.nan
                dsr_rows.append(dict(樣本=nm, 單位=unit, T=T, SR每筆=sr, 偏態=g3, 峰態=g4, SR變異口徑=vlab, V=V, 試驗數N=N,
                                     SR0=sr0, DSR=ND.cdf(z) if z == z else np.nan, PSR_對0=psr0))
DSR = pd.DataFrame(dsr_rows)
TABLES["B6_dsr"] = DSR
print(DSR[DSR.單位 == "名目 %"].round(4).to_string(index=False))
R["B6_dsr_vcross"] = v_cross
R["B6_dsr_n_counted"] = n_counted

# ======================================================================
# B8. PBO／CSCV（Bailey, Borwein, López de Prado & Zhu）：月報酬矩陣，S＝16 段，C(16,8)＝12,870 種切法
# ======================================================================
W0, W1 = pd.Timestamp("2020-01-01"), pd.Timestamp("2026-10-31 23:59")
months = pd.period_range("2020-01", "2026-10", freq="M")
cols, mat_pct, mat_pts = [], [], []
for fp, (p, d) in lists.items():
    d = d[(d.entry_time >= W0) & (d.entry_time <= W1)]
    m = d.entry_time.dt.to_period("M")
    rr = (100 * d.net_pts / (2 * d.entry)).groupby(m).sum().reindex(months, fill_value=0.0)
    pp = d.net_pts.groupby(m).sum().reindex(months, fill_value=0.0)
    cols.append(fp)
    mat_pct.append(rr.to_numpy())
    mat_pts.append(pp.to_numpy())
M_pct, M_pts = np.array(mat_pct).T, np.array(mat_pts).T          # 月 × 設定
S = 16
blocks = np.array_split(np.arange(len(months)), S)


def cscv(M):
    Bk = np.array([M[b].sum(0) for b in blocks])                 # 段 × 設定
    tot = Bk.sum(0)
    lam, oos_sel, oos_med, best_is = [], [], [], []
    for comb in itertools.combinations(range(S), S // 2):
        isb = Bk[list(comb)].sum(0)
        oos = tot - isb
        n_star = int(np.argmax(isb))
        rank = (oos < oos[n_star]).sum() + 0.5 * ((oos == oos[n_star]).sum() - 1) + 1
        w = rank / (len(oos) + 1)
        lam.append(math.log(w / (1 - w)))
        oos_sel.append(oos[n_star])
        oos_med.append(np.median(oos))
        best_is.append(n_star)
    lam = np.array(lam)
    oos_sel = np.array(oos_sel)
    return dict(pbo=float((lam <= 0).mean()), n_combos=len(lam), lambda_median=float(np.median(lam)),
                p_oos_sel_negative=float((oos_sel < 0).mean()), oos_sel_median=float(np.median(oos_sel)),
                oos_all_median=float(np.median(oos_med)), distinct_is_winners=len(set(best_is)))


PBO = {"名目 %": cscv(M_pct), "點": cscv(M_pts)}
fin_col = cols.index(FINAL_FP)
R["B8_pbo"] = dict(PBO, n_settings=len(cols), months=len(months), S=S, final_total_pct=float(M_pct[:, fin_col].sum()),
                   final_rank_total_pct=float((M_pct.sum(0) < M_pct[:, fin_col].sum()).mean()))
TABLES["B8_pbo"] = pd.DataFrame([dict(單位=k, **v) for k, v in PBO.items()])
print(TABLES["B8_pbo"].round(4).to_string(index=False))

# 實際流程的單一切分：在 2025–2026 選最好的，看 2020–2024
split = []
for crit in ("pts2526", "pct2526"):
    best = U.sort_values(crit, ascending=False).head(1).iloc[0]
    split.append(dict(選法=f"{crit} 最高", 選中=best.path, 選中2020_24點=best.pts2024, 選中2020_24百分位=float((U.pts2024 < best.pts2024).mean()),
                      全體2020_24中位數點=float(U.pts2024.median())))
TABLES["B8_single_split"] = pd.DataFrame(split)
print(TABLES["B8_single_split"].to_string(index=False))

for nm, tb in TABLES.items():
    tb.to_csv(OUT / f"{nm}.csv", index=False, encoding="utf-8-sig")
R["runtime_sec"] = time.time() - T0
(OUT / "RESULTS_trials.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)), encoding="utf-8")
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"執行時間 {time.time() - T0:.1f} 秒")
print(f"INST_TRIALS 完成：自我檢查通過，輸出 {len(TABLES) + 1} 個檔案到 docs/research/rebound_20261127/inst_review")
