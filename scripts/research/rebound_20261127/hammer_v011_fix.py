"""Hammer_Long v0.0.11：照 HAMMER_V011_CRITERIA_20261203.md 的定義與通過標準，逐項測試 v0.0.10 候選的缺點解法。
標準在這支程式第一次執行前寫死；每一步由程式自己判定採用或不採用，前一步採用的設定是下一步的基準。
執行（在專案根目錄，約 1 分半）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_fix.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：FIX 完成：7 步，跑 16 組，0 組失敗；回歸檢查通過
輸出：docs/research/rebound_20261127/HAMMER_V011_FIX_TABLES_20261203.md、HAMMER_V011_FIX_20261203.csv
     docs/research/rebound_20261127/hammer_v011/fix/<設定>/trades.csv
口徑：2 口、扣滑價每口每邊 5 點（限價單不扣）、單位點。
"""
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
REF = Path(__file__).resolve().parent / "hammer_v011_ref.py"
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]
CAND = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0, WaveLen=5,
            TrendLen=40, TrendShift=7, TrendMode=4)
VOLA_CUT = 1.36      # 拆解時寫死的切點（52 筆的中位數）
n_runs, n_fail = 0, 0


def run(job):
    name, par = job
    args = [f"{k}={v}" for k, v in {**CAND, **par}.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=fix/{name}"],
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode


def run_all(jobs):
    global n_runs, n_fail
    with ThreadPoolExecutor(max_workers=4) as ex:
        rcs = list(ex.map(run, jobs))
    n_runs += len(jobs)
    n_fail += sum(rc != 0 for rc in rcs)
    assert n_fail == 0, f"有 {n_fail} 組執行失敗，停止（避免讀到舊檔）"


def load(name):
    f = DOC / f"hammer_v011/fix/{name}/trades.csv"
    t = pd.read_csv(f, parse_dates=["entry_time", "exit_time"])
    return t


def st(t, a, b):
    t = t[(t.entry_time.dt.year >= a) & (t.entry_time.dt.year <= b)]
    s = t.net_pts.reset_index(drop=True)
    n = len(s)
    if n == 0:
        return dict(n=0, win=0.0, tot=0.0, avg=0.0, pf=0.0, ex=0.0, dd=0.0, worst=0.0)
    gp, gl = s[s > 0].sum(), -s[s < 0].sum()
    eq = s.cumsum()
    return dict(n=n, win=round(100 * (s > 0).mean(), 1), tot=round(s.sum(), 0), avg=round(s.mean(), 1),
                pf=round(gp / gl, 2) if gl > 0 else 99.0, ex=round(s.sum() - s.max(), 0),
                dd=round(float((eq.cummax().clip(lower=0) - eq).max()), 0), worst=round(s.min(), 0))


def both(name):
    t = load(name)
    return st(t, 2025, 2026), st(t, 2020, 2024)


def ok_basic(r):
    return r["n"] >= 10 and r["win"] >= 50 and r["pf"] >= 1.5


rows, verdicts = [], []


def add_row(step, label, name, r, o, note=""):
    rows.append({"步": step, "設定": label, "tag": name, "組數": r["n"], "勝率%": r["win"], "合計": r["tot"],
                 "每組平均": r["avg"], "獲利因子": r["pf"], "扣最大一筆": r["ex"], "最大回撤": r["dd"],
                 "最大一筆虧損": r["worst"], "2020-24組數": o["n"], "2020-24合計": o["tot"], "備註": note})


# ---------- 基準＋回歸檢查 ----------
run_all([("base", {})])
old = pd.read_csv(DOC / "hammer_v010/optcheck/candidate/trades.csv")
new = pd.read_csv(DOC / "hammer_v011/fix/base/trades.csv")
REG_OK = old.equals(new[list(old.columns)])
adopted = {}            # 已採用的新設定
base_name = "base"
B, BO = both(base_name)
add_row(0, "基準：v0.0.10 候選", base_name, B, BO)


def step(no, title, variants, judge, pick):
    """variants: list of (label, tagname, params)。judge(results)->(bool, 原因)。pick: 採用時用哪個 tag。"""
    global adopted, base_name, B, BO
    jobs = [(tag, {**adopted, **par}) for _, tag, par in variants]
    run_all(jobs)
    res = {}
    for label, tag, par in variants:
        r, o = both(tag)
        res[tag] = (r, o, par)
        add_row(no, label, tag, r, o)
    ok, why = judge(res)
    if ok:
        adopted = {**adopted, **res[pick][2]}
        base_name = pick
        B, BO = res[pick][0], res[pick][1]
    verdicts.append({"步": no, "項目": title, "判定": "採用" if ok else "不採用", "原因": why,
                     "採用後設定": ", ".join(f"{k}={v}" for k, v in adopted.items()) or "（無新增）"})
    print(f"[第 {no} 步] {title}：{'採用' if ok else '不採用'}｜{why}", flush=True)
    return ok


# ---------- 第 1 步：下引線最小尺寸 ----------
def j1(res):
    bad = [t for t, (r, o, _) in res.items() if not (ok_basic(r) and r["ex"] >= B["ex"])]
    return (not bad, "三個值都及格且扣最大一筆 ≥ 基準" if not bad else f"沒過的：{'、'.join(bad)}")


step(1, "#1 下引線最小尺寸 MinWickPct", [(f"下引線 ≥ 收盤 {v}%", f"s1_wick{v}", dict(MinWickPct=v)) for v in (0.2, 0.3, 0.4)],
     j1, "s1_wick0.3")

# ---------- 第 2 步：低波動開關 ----------
tb = load(base_name)
tb = tb[tb.entry_time.dt.year >= 2025]
low = tb[tb.vola20 < VOLA_CUT]
high = tb[tb.vola20 >= VOLA_CUT]
pre = float(low.net_pts.sum()) < 0
pre_txt = (f"第 1 步之後，振幅低於 {VOLA_CUT}% 的單 {len(low)} 組、合計 {low.net_pts.sum():.0f} 點；"
           f"{VOLA_CUT}% 以上 {len(high)} 組、合計 {high.net_pts.sum():.0f} 點")
print("[第 2 步前提]", pre_txt, flush=True)
if pre:
    def j2(res):
        bad = [t for t, (r, o, _) in res.items() if not (ok_basic(r) and r["ex"] >= B["ex"] and o["tot"] >= BO["tot"])]
        return (not bad, pre_txt + "；三個值都及格、扣最大一筆 ≥ 基準、2020–2024 合計 ≥ 基準" if not bad
                else pre_txt + f"；沒過的：{'、'.join(bad)}")
    step(2, "#2、#11 低波動開關 VolaMinPct", [(f"前 20 個日盤平均振幅 ≥ {v}%", f"s2_vola{v}", dict(VolaMinPct=v))
                                        for v in (1.0, 1.2, 1.4)], j2, "s2_vola1.2")
else:
    verdicts.append({"步": 2, "項目": "#2、#11 低波動開關 VolaMinPct", "判定": "不需要", "原因": pre_txt + "；低波動那一半已經不是負的，不測",
                     "採用後設定": ", ".join(f"{k}={v}" for k, v in adopted.items()) or "（無新增）"})
    print("[第 2 步] 前提不成立，不測", flush=True)


# ---------- 第 3 步：同一波再進場 ----------
def j3(res):
    r, o, _ = res["s3_reentry1"]
    t = load("s3_reentry1")
    t = t[t.entry_time.dt.year >= 2025]
    b0 = load(base_name)
    b0 = b0[b0.entry_time.dt.year >= 2025]
    added = t[~t.entry_time.isin(set(b0.entry_time))]
    gone = b0[~b0.entry_time.isin(set(t.entry_time))]
    txt = (f"多出 {len(added)} 組、合計 {added.net_pts.sum():.0f} 點；少掉 {len(gone)} 組、合計 {gone.net_pts.sum():.0f} 點")
    conds = [len(added) >= 5, added.net_pts.sum() > 0, r["tot"] >= B["tot"], r["ex"] >= B["ex"], r["dd"] <= B["dd"] * 1.2,
             o["tot"] >= BO["tot"]]
    names = ["多出的單 ≥ 5 組", "多出的單合計為正", "合計 ≥ 基準", "扣最大一筆 ≥ 基準", "最大回撤 ≤ 基準×1.2", "2020–2024 合計 ≥ 基準"]
    bad = [n for n, c in zip(names, conds) if not c]
    return (not bad, txt + ("；全部符合" if not bad else "；沒過：" + "、".join(bad)))


step(3, "#6 停損後同一波再進一次 ReEntryMax", [("收盤跌破停損後可再進 1 次", "s3_reentry1", dict(ReEntryMax=1))], j3, "s3_reentry1")


# ---------- 第 4 步：單筆虧損上限 ----------
def j4(res):
    bad = []
    for t, (r, o, _) in res.items():
        if not (r["worst"] > B["worst"] and r["tot"] >= 0.97 * B["tot"] and r["ex"] >= 0.97 * B["ex"]
                and o["tot"] >= BO["tot"] - 200):
            bad.append(t)
    return (not bad, "三個值的最大一筆虧損都變小，合計與扣最大一筆 ≥ 基準 97%，2020–2024 少不超過 200 點" if not bad
            else f"沒過的：{'、'.join(bad)}")


step(4, "#4 單筆虧損上限 CapPts", [(f"進場價 − {v} 點掛停損", f"s4_cap{v}", dict(CapPts=float(v))) for v in (300, 400, 500)],
     j4, "s4_cap400")


# ---------- 第 5 步：第二口保本 ----------
def j5(res):
    r, o, _ = res["s5_be2"]
    conds = [r["tot"] >= B["tot"], r["ex"] >= B["ex"], o["tot"] >= BO["tot"]]
    names = ["合計 ≥ 基準", "扣最大一筆 ≥ 基準", "2020–2024 合計 ≥ 基準"]
    bad = [n for n, c in zip(names, conds) if not c]
    return (not bad, "全部符合" if not bad else "沒過：" + "、".join(bad))


step(5, "#9 第二口保本 BE2", [("第一口出場後第二口停損移到進場價", "s5_be2", dict(BE2=1))], j5, "s5_be2")


# ---------- 第 6 步：拿掉第 2 根移動停損 ----------
def j6(res):
    r, o, _ = res["s6_nomove"]
    conds = [r["tot"] >= B["tot"], o["tot"] >= BO["tot"]]
    names = ["2025–2026 合計 ≥ 基準", "2020–2024 合計 ≥ 基準"]
    bad = [n for n, c in zip(names, conds) if not c]
    return (not bad, "全部符合" if not bad else "沒過：" + "、".join(bad))


step(6, "#8 拿掉第 2 根移動停損 MoveBar=9999", [("拿掉第 2 根移動停損", "s6_nomove", dict(MoveBar=9999))], j6, "s6_nomove")


# ---------- 第 7 步：太晚進場 ----------
def j7(res):
    bad = [t for t, (r, o, _) in res.items() if not (ok_basic(r) and r["ex"] >= B["ex"] and o["tot"] >= BO["tot"])]
    return (not bad, "兩個值都及格、扣最大一筆 ≥ 基準、2020–2024 合計 ≥ 基準" if not bad else f"沒過的：{'、'.join(bad)}")


step(7, "#7 太晚不進場 MinHoldToFlat", [(f"離清倉不足 {v} 分不進場", f"s7_hold{v}", dict(MinHoldToFlat=v)) for v in (120, 180)],
     j7, "s7_hold120")

# ---------- 定案設定：重跑一次存成 final，並做診斷 ----------
run_all([("final", dict(adopted))])
FIN = load("final")
same_final = FIN.equals(load(base_name))
f25 = FIN[FIN.entry_time.dt.year >= 2025].reset_index(drop=True)
c25 = load("base")
c25 = c25[c25.entry_time.dt.year >= 2025].reset_index(drop=True)


def diag(t):
    s = t.net_pts
    top5 = s.sort_values(ascending=False).head(5).sum()
    rng = np.random.default_rng(20261203)
    arr = s.to_numpy()
    tot = rng.choice(arr, size=(10000, len(arr)), replace=True).sum(axis=1)
    mon = t.groupby(t.entry_time.dt.strftime("%Y-%m")).net_pts.sum().to_numpy()
    totm = rng.choice(mon, size=(10000, len(mon)), replace=True).sum(axis=1)
    lo, hi = t[t.vola20 < VOLA_CUT], t[t.vola20 >= VOLA_CUT]
    sm, bg = t[t.wick_pct < 0.3], t[t.wick_pct >= 0.3]
    eq = s.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    big = pd.read_csv(DOC / "HAMMER_V009_MISSED_20261203.csv", parse_dates=["買進時間"])
    y = t.groupby(t.entry_time.dt.year).net_pts.agg(["count", "sum"])
    return {
        "交易組數": len(s), "勝率 %": round(100 * (s > 0).mean(), 1), "合計點數": round(s.sum(), 0),
        "每組平均點數": round(s.mean(), 1),
        "獲利因子": round(s[s > 0].sum() / -s[s < 0].sum(), 2), "扣掉最大一筆後點數": round(s.sum() - s.max(), 0),
        "扣掉最大 5 筆後點數": round(s.sum() - top5, 0), "最大 5 筆佔合計 %": round(100 * top5 / s.sum(), 1),
        "最大一筆虧損點數": round(s.min(), 0), "最大回撤點數": round(dd, 0), "合計 ÷ 最大回撤": round(s.sum() / dd, 2),
        "有交易的月份數": len(mon), "賺錢月份數": int((mon > 0).sum()),
        "逐筆重抽 合計≤0 機率 %": round(100 * float((tot <= 0).mean()), 1),
        "按月重抽 合計≤0 機率 %": round(100 * float((totm <= 0).mean()), 1),
        "按月重抽 5% 位置": round(float(np.percentile(totm, 5)), 0),
        f"振幅低於 {VOLA_CUT}% 組數": len(lo), f"振幅低於 {VOLA_CUT}% 合計": round(lo.net_pts.sum(), 0),
        f"振幅 {VOLA_CUT}% 以上 組數": len(hi), f"振幅 {VOLA_CUT}% 以上 合計": round(hi.net_pts.sum(), 0),
        "下引線小於 0.3% 組數": len(sm), "下引線小於 0.3% 合計": round(sm.net_pts.sum(), 0),
        "整筆收盤停損組數": int((t.exits == "HM_CloseStopx2").sum()),
        "抓到大反彈根數（清單 40 根）": int(t.entry_time.isin(set(big["買進時間"])).sum()),
        "2025 年合計": round(float(y["sum"].get(2025, 0)), 0), "2026 年合計": round(float(y["sum"].get(2026, 0)), 0),
        "最大一筆虧損 微台 2 口（元）": round(-s.min() * 10, 0), "最大一筆虧損 佔 15 萬 %": round(-s.min() * 10 / 150000 * 100, 1),
        "最大回撤 微台 2 口（元）": round(dd * 10, 0), "最大回撤 佔 15 萬 %": round(dd * 10 / 150000 * 100, 1),
    }


d_old, d_new = diag(c25), diag(f25)
LOWER = {"最大回撤點數", "最大 5 筆佔合計 %", "逐筆重抽 合計≤0 機率 %", "按月重抽 合計≤0 機率 %", "整筆收盤停損組數",
         "最大一筆虧損 微台 2 口（元）", "最大一筆虧損 佔 15 萬 %", "最大回撤 微台 2 口（元）", "最大回撤 佔 15 萬 %"}
NEUTRAL = {"交易組數", "有交易的月份數", f"振幅低於 {VOLA_CUT}% 組數", f"振幅 {VOLA_CUT}% 以上 組數", "下引線小於 0.3% 組數"}
cmp_rows = []
for k in d_old:
    o, n_ = d_old[k], d_new[k]
    diff = round(n_ - o, 2)
    if k.endswith("%"):
        chg = f"{diff:+.1f} 個百分點"
    elif o < 0 < n_:
        chg = "由負轉正"
    elif o > 0:
        chg = f"{100 * (n_ - o) / abs(o):+.1f}%"
    elif o < 0:
        chg = f"{100 * (abs(n_) - abs(o)) / abs(o):+.1f}%（負值的幅度）"
    else:
        chg = "基準為 0，不算百分比"
    if k in NEUTRAL or n_ == o:
        d = "—" if k in NEUTRAL else "持平"
    else:
        d = "變好" if ((n_ < o) if k in LOWER else (n_ > o)) else "變差"
    cmp_rows.append({"指標": k, "v0.0.10 候選": o, "v0.0.11 定案": n_, "差值": diff,
                     "變化率": chg.replace("-", "−"), "方向": d})
cmp = pd.DataFrame(cmp_rows)

yr = []
for y in range(2020, 2027):
    a, b = load("base"), FIN
    sa, sb = a.net_pts[a.entry_time.dt.year == y], b.net_pts[b.entry_time.dt.year == y]
    yr.append({"年度": str(y), "v0.0.10 組數": len(sa), "v0.0.10 合計": round(sa.sum(), 0), "v0.0.11 組數": len(sb), "v0.0.11 合計": round(sb.sum(), 0)})
yr = pd.DataFrame(yr)
o_old, o_new = st(load("base"), 2020, 2024), st(FIN, 2020, 2024)

worst = f25.sort_values("net_pts").head(5)[["entry_time", "exits", "net_pts", "wick_pct", "vola20"]]
best = f25.sort_values("net_pts", ascending=False).head(5)[["entry_time", "exits", "net_pts", "wick_pct", "vola20"]]
exits = f25.exits.str.replace(r"x\d", "", regex=True).value_counts()
ex_tab = pd.DataFrame({"出場方式": exits.index, "組數": exits.values,
                       "合計": [round(f25.net_pts[f25.exits.str.replace(r"x\d", "", regex=True) == e].sum(), 0) for e in exits.index]})


def md(df):
    def f(v):
        if isinstance(v, (int, np.integer)):
            return f"{v:,}"
        if isinstance(v, (float, np.floating)):
            return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip(".")
        return str(v)
    out = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(f(v).replace("-", "−") if not isinstance(v, str) else v for v in r) + " |")
    return "\n".join(out)


R = pd.DataFrame(rows)
R.to_csv(DOC / "HAMMER_V011_FIX_20261203.csv", index=False, encoding="utf-8-sig")
V = pd.DataFrame(verdicts)
final_txt = ", ".join(f"{k}={v}" for k, v in adopted.items()) or "（沒有任何一項通過，維持 v0.0.10 候選）"
text = ["# Hammer_Long v0.0.11｜逐項解決缺點：程式產生的表（2026-12-03）", "",
        "口徑：2 口、扣滑價每口每邊 5 點、單位點；Python 數字。標準見 HAMMER_V011_CRITERIA_20261203.md。", "",
        f"回歸檢查（新輸入全關＝v0.0.10 候選逐筆相同）：{'通過' if REG_OK else '不通過'}", "",
        "## F1 每一步的判定", "", md(V), "",
        f"定案新增設定：{final_txt}", "",
        "## F2 每一組設定的數字（2025–2026；右邊兩欄是 2020–2024）", "", md(R.drop(columns=["tag"])), "",
        "## F3 v0.0.10 候選 對 v0.0.11 定案（2025–2026）", "", md(cmp), "",
        f"2020–2024（第 1 步沒用它選；第 2–7 步用它當通過標準之一，第 6 步採用後不算獨立樣本）：v0.0.10 候選 {o_old['n']} 組、合計 {o_old['tot']:.0f}、最大回撤 {o_old['dd']:.0f}；"
        f"v0.0.11 定案 {o_new['n']} 組、合計 {o_new['tot']:.0f}、最大回撤 {o_new['dd']:.0f}", "",
        "## F4 逐年", "", md(yr), "",
        "## F5 v0.0.11 定案的出場方式（2025–2026）", "", md(ex_tab), "",
        "## F6 v0.0.11 定案最大 5 筆與最慘 5 筆（2025–2026）", "", md(best.astype({"entry_time": str})), "", md(worst.astype({"entry_time": str})), ""]
(DOC / "HAMMER_V011_FIX_TABLES_20261203.md").write_text("\n".join(text), encoding="utf-8")
print("\n".join(text))
shutil.copyfile(__file__, str(__file__) + ".txt")
assert REG_OK, "回歸檢查不通過"
assert same_final, "定案重跑和採用的那一組不相同"
print(f"FIX 完成：7 步，跑 {n_runs} 組，{n_fail} 組失敗；回歸檢查通過")
