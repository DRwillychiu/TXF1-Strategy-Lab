"""L7_ReboundLong｜門檻 ATR 化盲測：跑引擎、回歸檢查、判定、寫結果檔（Willy 12/4：「那就做實際測試看看」）。
判定標準：docs/research/rebound_20261127/L7_ATR_BLIND_CRITERIA_20261204.md（雜湊存在 l7_atr_blind/LOCK.json，開跑前寫死）
實作口徑：docs/research/rebound_20261127/l7_atr_blind/IMPL_NOTES_20261204.md（開跑前寫，雜湊寫死在本程式）
步驟：
  1. 檢查凍結檔、判定標準、實作口徑的雜湊。
  2. 同時跑兩次 l7_atr_blind_ref.py：凍結參數（新輸入關閉＝回歸）、ATR 版（MinWickPct=0、FadeDropPct=0、WickATR=k、DropATR=k）。
  3. 回歸：逐筆要和 hammer_v011/fix/final 完全相同；引擎 ATR 要和 12/4 問答相同；k 要能重算。任何一項不符就停，不判定。
  4. 判定 C1–C4（只看 2018-01-01～2025-12-31 進場），寫結果檔；跑完再查一次凍結檔雜湊。
執行（在專案根目錄，約 1–2 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_atr_blind_run.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：L7_ATR_BLIND 完成：判定＝通過｜不通過｜灰色；自我檢查 N 項全部通過
輸出：docs/research/rebound_20261127/L7_ATR_BLIND_RESULT_20261204.md；l7_atr_blind/ 底下 regress/、atr_k037/、result_*.csv、result.json
口徑：大台 2 口、1 點 200 元、本金 200 萬；滑價每口每邊 5 點（限價單不扣）。Python＝推論，MC 報表才是實證。
"""
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

T0 = time.time()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "l7_atr_blind"
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
LOCK = json.loads((OUT / "LOCK.json").read_text(encoding="utf-8"))
CRIT = DOC / LOCK["criteria_file"]
IMPL = OUT / "IMPL_NOTES_20261204.md"
IMPL_SHA = "541705b763bf131b858ff72a1fcadbdb6cdf0071e4492b57f32c4dbd5f757cae"
ENGINE = HERE / "l7_atr_blind_ref.py"
FIN = DOC / "hammer_v011/fix/final"
QA = DOC / "inst_review/L7_QA_trades.csv"
RES = DOC / "L7_ATR_BLIND_RESULT_20261204.md"
K = float(LOCK["k"])
SLIP, QTY, PT, CAP = 5.0, 2, 200, 2_000_000
J0, J1 = pd.Timestamp("2018-01-01"), pd.Timestamp("2026-01-01")
NDRAW, SEED = int(LOCK["placebo_draws"]), int(LOCK["seed"])
FROZEN = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999)
ATRV = dict(FROZEN, MinWickPct=0.0, FadeDropPct=0.0, WickATR=K, DropATR=K)
TAG_REG, TAG_ATR = "regress", "atr_k" + f"{K:.2f}".replace(".", "")
CHECKS = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(name, ok, detail=""):
    ok = bool(ok)
    CHECKS.append(dict(檢查=name, 結果="通過" if ok else "不符", 說明=str(detail)))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if str(detail) != "" else ""), flush=True)
    assert ok, f"自我檢查不符，停止（不判定）：{name} {detail}"


def frozen_ok(stage):
    for f, h in LOCK["frozen_hashes"].items():
        check(f"{stage}：凍結檔 {f} 雜湊不變", sha(HERE / f) == h, h[:8])


def num(x, d=2, sign=False):
    if x is None or (isinstance(x, (float, np.floating)) and not np.isfinite(x)):
        return "—"
    s = f"{x:+,.{d}f}" if sign else f"{x:,.{d}f}"
    return s.replace("-", "−")


def rate(a, b):
    """b 相對 a 的變化率；a ≤ 0 不算。"""
    return f"（{num(100 * (b - a) / a, 1, True)}%）" if a is not None and a > 0 else ""


def pf(s):
    s = np.asarray(s, float)
    gl = -s[s < 0].sum()
    return float(s[s > 0].sum() / gl) if gl > 0 else np.inf


def mdd_closed(s):
    eq = np.cumsum(np.asarray(s, float))
    return float((np.maximum.accumulate(np.maximum(eq, 0)) - eq).max()) if len(eq) else 0.0


def tstat(r):
    r = np.asarray(r, float)
    if len(r) < 2:
        return np.nan
    sd = r.std(ddof=1)
    return float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else np.nan


def band_name(b):
    return "1 萬以下" if b == 0 else f"{b}–{b + 1} 萬"


# ======================================================================
# 1. 雜湊
# ======================================================================
frozen_ok("開跑前")
check("判定標準雜湊＝LOCK.json", sha(CRIT) == LOCK["criteria_sha256"], LOCK["criteria_sha256"][:8])
check("實作口徑雜湊＝開跑前記錄", sha(IMPL) == IMPL_SHA, IMPL_SHA[:8])
RAW_SHA = sha(RAW)


# ======================================================================
# 2. 兩次引擎同時跑
# ======================================================================
def cmd(d, tag):
    return [sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW), *[f"{k}={v}" for k, v in d.items()], f"tag={tag}"]


procs = {tag: subprocess.Popen(cmd(d, tag), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                               errors="replace") for tag, d in ((TAG_REG, FROZEN), (TAG_ATR, ATRV))}
for tag, p in procs.items():
    so, se = p.communicate()
    last = (so.strip().splitlines() or ["（沒有輸出）"])[-1]
    check(f"引擎 {tag} 正常結束", p.returncode == 0, last if p.returncode == 0 else se[-1500:])
T_ENGINE = time.time() - T0
print(f"兩次引擎（同時跑）{T_ENGINE:.0f} 秒", flush=True)


def load(d):
    t = pd.read_csv(d / "trades.csv", parse_dates=["entry_time", "exit_time"])
    lg = pd.read_csv(d / "exit_legs.csv", parse_dates=["entry_time", "time"])
    return t, lg


F, FL = load(FIN)
RG, RGL = load(OUT / TAG_REG)
A, AL = load(OUT / TAG_ATR)

# ======================================================================
# 3. 回歸
# ======================================================================
cols = list(F.columns)
same = len(RG) == len(F) and RG[cols].equals(F)
if same:
    detail = f"{len(RG)} 組逐筆相同（{len(cols)} 欄）"
else:
    n_ = min(len(RG), len(F))
    bad = [i for i in range(n_) if not RG[cols].iloc[i].equals(F.iloc[i])]
    detail = f"Python {len(RG)} 組、凍結 {len(F)} 組；不同的列：{bad[:5]}"
check("回歸：新輸入關閉時，逐筆＝v0.0.11（hammer_v011/fix/final）", same, detail)
check("回歸：出場腿＝v0.0.11", len(RGL) == len(FL) and RGL.equals(FL), f"{len(RGL)} 腿")
Q = pd.read_csv(QA, parse_dates=["entry_time"])
mq = RG.merge(Q[["entry_time", "ATR", "R"]], on="entry_time", how="outer", indicator=True)
d_atr = float(np.abs(mq.atr - mq.ATR).max())
check("引擎 ATR＝12/4 問答的 ATR", bool((mq._merge == "both").all()) and d_atr < 1e-6, f"{len(mq)} 組，最大差 {d_atr:.1e}")
k_raw = float((0.003 * RG.sig_close / RG.atr)[RG.entry_time.dt.year == 2026].median())
check("k 可重算（2026 年 28 組：0.3% × 訊號 K 收盤 ÷ ATR 的中位數）",
      abs(k_raw - LOCK["k_raw"]) < 1e-9 and round(k_raw, 2) == K, f"{k_raw:.6f} → {round(k_raw, 2)}")
check("ATR 版：每組下引線 ≥ k×ATR、跌幅 > k×ATR", len(A) > 0 and bool(((A.lw_pts >= K * A.atr) & (A.drop_pts > K * A.atr)).all()),
      f"{len(A)} 組")

# ======================================================================
# 原始 1 分 K（隨機進場用；讀法同機構審查）
# ======================================================================
df = pd.read_csv(RAW, skipinitialspace=True, usecols=range(9))
df.columns = [c.strip("<> ") for c in df.columns]
ud = pd.Index(df.Date.unique())
dmap = pd.Series(pd.to_datetime(ud, format="%Y/%m/%d"), index=ud)
MOD = (df.Time.str.slice(0, 2).astype(np.int64) * 60 + df.Time.str.slice(3, 5).astype(np.int64)).to_numpy()
TS = (df.Date.map(dmap) + pd.to_timedelta(MOD, unit="m")).to_numpy()
O, H, L, C = (df[c].to_numpy(float) for c in ("Open", "High", "Low", "Close"))
N = len(O)
TSI = TS.astype("datetime64[m]").astype(np.int64)
SESS = np.cumsum(np.diff(TSI, prepend=TSI[0]) > 60)
YEAR = pd.DatetimeIndex(TS).year.to_numpy()
DATA_END = str(pd.Timestamp(TS[-1]))
del df


def tidx(s):
    v = pd.to_datetime(pd.Series(s)).to_numpy().astype("datetime64[m]").astype(np.int64)
    i = np.searchsorted(TSI, v)
    assert (i < N).all() and (TSI[np.minimum(i, N - 1)] == v).all(), "時間對不到 1 分 K"
    return i


def enrich(T, LG, label):
    T = T.copy().reset_index(drop=True)
    T["年"] = T.entry_time.dt.year
    T["位階"] = (T.entry // 10000).astype(int)
    T["停損距離"] = T.entry - T.stop
    check(f"{label}：停損距離全部 > 0", bool((T.停損距離 > 0).all()), f"最小 {T.停損距離.min():.0f} 點")
    T["R"] = T.net_pts / QTY / T.停損距離
    T["毛R"] = T.gross_pts / QTY / T.停損距離
    T["每口淨pct"] = 100 * T.net_pts / (QTY * T.entry)
    T["cost"] = T.gross_pts - T.net_pts
    ie = tidx(T.entry_time)
    check(f"{label}：進場價＝進場那分鐘開盤", np.array_equal(O[ie], T.entry.to_numpy(float)), f"{len(T)} 組")
    pos = pd.Index(T.entry_time).get_indexer(LG.entry_time)
    check(f"{label}：每一腿都對得到交易", bool((pos >= 0).all()), f"{len(LG)} 腿")
    il = tidx(LG.time)
    mk = (LG.name != "HM_Target").to_numpy()
    LG = LG.assign(pos=pos, il=il, off=il - ie[pos], mk=mk)
    check(f"{label}：市價出場＝下一分鐘開盤", np.array_equal(LG.price.to_numpy(float)[mk], O[il[mk]]), f"{int(mk.sum())} 腿")
    gross = (LG.qty * (LG.price - T.entry.to_numpy(float)[pos])).groupby(pos).sum().reindex(range(len(T)), fill_value=0)
    mqty = (LG.qty * LG.mk).groupby(pos).sum().reindex(range(len(T)), fill_value=0)
    net = gross - SLIP * QTY - SLIP * mqty
    check(f"{label}：損益重算＝引擎（毛點、淨點逐組）",
          np.allclose(gross, T.gross_pts, atol=1e-6) and np.allclose(net, T.net_pts, atol=1e-6), f"{len(T)} 組")
    check(f"{label}：每組出場口數合計＝{QTY}", bool((LG.groupby(pos).qty.sum().reindex(range(len(T))) == QTY).all()), "")
    legs = {i: list(zip(g.off.astype(int), g.qty.astype(int))) for i, g in LG.groupby("pos")}
    T["legs"] = [legs[i] for i in range(len(T))]
    T["hmax"] = [max(o for o, _ in legs[i]) for i in range(len(T))]
    check(f"{label}：實際持有都不跨盤", bool((SESS[ie] == SESS[ie + T.hmax.to_numpy()]).all()), "")
    T["ie"] = ie
    return T


F78 = enrich(RG, RGL, "v0.0.11")
AT = enrich(A, AL, "ATR 版")
mr = F78.merge(Q[["entry_time", "R"]], on="entry_time", suffixes=("", "_qa"))
check("R 算法＝12/4 問答", len(mr) == 78 and np.allclose(mr.R, mr.R_qa), f"{len(mr)} 組")

# 60 分 K（下跌波後隨機進場對照用；做法同機構審查）
in_day = (MOD > 525) & (MOD <= 825)
el = np.where(in_day, MOD - 525, np.where(MOD > 900, MOD - 900, MOD + 1440 - 900))
slot = (el - 1) // 60
key = SESS * 100 + slot
st_idx = np.flatnonzero(np.r_[True, np.diff(key) != 0])
en_idx = np.r_[st_idx[1:] - 1, N - 1]
bH, bL, bC = np.maximum.reduceat(H, st_idx), np.minimum.reduceat(L, st_idx), C[en_idx]
bDay, bSlot = in_day[st_idx], slot[st_idx]
bLast = np.where(bDay, bSlot == 4, bSlot == 13)
NB = len(st_idx)
TR = np.r_[np.nan, np.maximum(bH[1:], bC[:-1]) - np.minimum(bL[1:], bC[:-1])]
ATRb = pd.Series(TR).rolling(14).mean().to_numpy()
ATRf = np.where(np.isfinite(ATRb), ATRb, np.inf)
sig_k = np.searchsorted(en_idx, F78.ie.to_numpy() - 1, side="right") - 1
check("60 分 K 重組：訊號 K 的 ATR＝引擎（78 組）", np.allclose(ATRb[sig_k], F78.atr, atol=1e-6), "")
late_k = np.where(bDay, bSlot >= 3, bSlot >= 12)


def cond_entries(down_k):
    ce = en_idx[down_k & ~late_k & ~bLast] + 1
    ce = ce[ce < N]
    return ce[SESS[ce] == SESS[ce - 1]]


dk_atr = np.zeros(NB, bool)
dk_atr[5:] = (bC[:-5] - bC[4:-1]) > K * ATRf[5:]
dk_pct = np.zeros(NB, bool)
dk_pct[5:] = (bC[4:-1] < bC[:-5]) & (100 * (bC[:-5] - bC[4:-1]) / bC[:-5] > 0.3)
COND = {"ATR 版": cond_entries(dk_atr), "v0.0.11": cond_entries(dk_pct)}


# ======================================================================
# 4. 判定
# ======================================================================
def placebo(T, label, pool, mode):
    """實作口徑第 1–5 條：每口淨利 % 合計和隨機進場比；每一種抽法各自用同一個種子重新開始。"""
    rng = np.random.default_rng(SEED)
    tot = np.zeros(NDRAW)
    in_pool = np.isin(YEAR, sorted(set(T.年)))
    ce_all = COND[label]
    pool_min = None
    for r in T.sort_values("entry_time").itertuples():
        hmax = int(r.hmax)
        ok_y = (YEAR == r.年) if mode == "逐組同年" else in_pool
        if pool == "任意分鐘":
            cand = np.flatnonzero(ok_y[:N - hmax] & (SESS[:N - hmax] == SESS[hmax:]))
        else:
            ce = ce_all[ce_all + hmax < N]
            cand = ce[ok_y[ce] & (SESS[ce] == SESS[ce + hmax])]
        pool_min = len(cand) if pool_min is None else min(pool_min, len(cand))
        e = rng.choice(cand, NDRAW)
        pnl = -r.cost + sum(q * (O[e + off] - O[e]) for off, q in r.legs)
        tot += 100 * pnl / (QTY * O[e])
    act = float(T.每口淨pct.sum())
    return dict(版本=label, 進場=pool, 抽法=mode, 組數=len(T), 實際合計pct=act, 隨機平均pct=float(tot.mean()),
                隨機P95pct=float(np.percentile(tot, 95)), p=float((1 + (tot >= act).sum()) / (1 + NDRAW)), 最少候選分鐘=pool_min)


def summ(T):
    n = len(T)
    if n == 0:
        return dict(組數=0, 平均R=np.nan, t=np.nan)
    r = T.R.to_numpy(float)
    return dict(組數=n, 勝率pct=100 * float((T.net_pts > 0).mean()), 平均R=float(r.mean()), t=tstat(r),
                中位數R=float(np.median(r)), 毛利平均R=float(T.毛R.mean()), 淨點合計=float(T.net_pts.sum()),
                每口淨pct合計=float(T.每口淨pct.sum()), PF=pf(T.net_pts),
                MDD本金pct=100 * mdd_closed(T.sort_values("entry_time").net_pts) * PT / CAP,
                最大單筆虧損本金pct=100 * min(float(T.net_pts.min()), 0.0) * PT / CAP)


def inJ(T):
    return T[(T.entry_time >= J0) & (T.entry_time < J1)].copy()


J, FJ = inJ(AT), inJ(F78)
check("對照組：v0.0.11 在 2018–2025 是 50 組", len(FJ) == 50, len(FJ))
OLD = set(F78.entry_time)
J["新交易"] = ~J.entry_time.isin(OLD)
SJ, SF = summ(J), summ(FJ)
NEW, COMMON = J[J.新交易], J[~J.新交易]
GONE = FJ[~FJ.entry_time.isin(set(J.entry_time))]


def bands_of(T):
    return pd.DataFrame([dict(位階=b, 組數=len(g), 平均R=float(g.R.mean()), t=tstat(g.R), 淨點合計=float(g.net_pts.sum()))
                         for b, g in T.groupby("位階")])


BJ, BF = bands_of(J), bands_of(FJ)
ELIG = BJ[BJ.組數 >= 10] if len(BJ) else BJ
PL = pd.DataFrame([placebo(T, lab, pool, mode) for lab, T in (("ATR 版", J), ("v0.0.11", FJ))
                   for pool in ("任意分鐘", "下跌波後") for mode in ("逐組同年", "全期混抽")])


def pget(lab, pool, mode):
    return float(PL[(PL.版本 == lab) & (PL.進場 == pool) & (PL.抽法 == mode)].p.iloc[0])


p_y, p_p = pget("ATR 版", "任意分鐘", "逐組同年"), pget("ATR 版", "任意分鐘", "全期混抽")
C1 = SJ["組數"] > 0 and SJ["平均R"] > 0 and SJ["t"] >= 2
C2 = len(NEW) > 0 and float(NEW.R.mean()) > 0
C3 = len(ELIG) > 0 and bool((ELIG.平均R > 0).all())
C4 = p_y < 0.05 and p_p < 0.05
if SJ["組數"] == 0 or not SJ["平均R"] > 0:
    V = "不通過"
elif C1 and C2 and C3 and C4:
    V = "通過"
else:
    V = "灰色"
FAILS = [c for c, ok in (("C1", C1), ("C2", C2), ("C3", C3), ("C4", C4)) if not ok]
if V == "通過":
    S1 = (f"ATR 版在 2018–2025 也有優勢：{SJ['組數']} 組平均 R {num(SJ['平均R'])}（t {num(SJ['t'])}），"
          "新交易和各萬點段都賺，也贏過隨機進場。")
elif V == "不通過":
    S1 = (f"ATR 版在 2018–2025 的 {SJ['組數']} 組平均 R {num(SJ['平均R'])}，不大於 0："
          "2026 年的優勢換成波動單位之後，在過去不存在。")
else:
    S1 = (f"方向對、證據不夠：ATR 版 2018–2025 共 {SJ['組數']} 組，平均 R {num(SJ['平均R'])}（t {num(SJ['t'])}），"
          f"{'、'.join(FAILS)} 不成立。")
NEXT = {"通過": "用 ATR 版的新交易做停損研究 → MC 核對 → 重訂前瞻（新版本要 Willy 裁決）。v0.0.11 照樣凍結、前瞻照跑。",
        "不通過": "L7 只留 v0.0.11 前瞻追蹤；不做停損研究、不進真錢。",
        "灰色": "等前瞻資料；v0.0.11 照樣凍結、前瞻照跑。"}[V]


def by_year(T):
    return T.groupby("年").agg(組數=("R", "size"), 平均R=("R", "mean"), 淨點=("net_pts", "sum"))


YR = by_year(F78).add_prefix("v0.0.11_").join(by_year(AT).add_prefix("ATR版_"), how="outer")
thr = AT.assign(門檻點_原版=0.003 * AT.sig_close, 門檻點_ATR版=K * AT.atr).groupby("年")[["門檻點_原版", "門檻點_ATR版"]].median()
YR = YR.join(thr, how="left")
A26, F26 = AT[AT.年 == 2026], F78[F78.年 == 2026]
S26A, S26F = summ(A26), summ(F26)
n26_common = len(set(A26.entry_time) & set(F26.entry_time))
TOPX = {lab: summ(T.sort_values("net_pts", ascending=False).iloc[5:]) for lab, T in (("ATR 版", J), ("v0.0.11", FJ))}


def gc(T):
    """附錄（看到結果後加的拆解，只列、不影響判定）：每組每口平均毛利、成本、淨利（% 名目）。"""
    if len(T) == 0:
        return dict(組數=0)
    return dict(組數=len(T), 毛利pct=float((100 * T.gross_pts / QTY / T.entry).mean()),
                成本pct=float((100 * T.cost / QTY / T.entry).mean()), 淨利pct=float(T.每口淨pct.mean()),
                停損距離中位數=float(T.停損距離.median()))


GCS = [dict(期間=per, 類別=cat, **gc(T[T.entry_time.isin(OLD) == (cat == "兩版共同")]))
       for per, T in (("2018–2025", J), ("2026", A26)) for cat in ("兩版共同", "ATR 版新增")]

frozen_ok("跑完後")

# ======================================================================
# 輸出
# ======================================================================
keep = [c for c in AT.columns if c not in ("legs", "ie")]
AT.assign(新交易=~AT.entry_time.isin(OLD))[keep + ["新交易"]].to_csv(OUT / "result_trades_atr.csv", index=False, encoding="utf-8-sig")
CMP = pd.DataFrame([dict(版本="v0.0.11", **SF), dict(版本="ATR 版", **SJ)])
CMP.to_csv(OUT / "result_compare_2018_2025.csv", index=False, encoding="utf-8-sig")
BJ.assign(版本="ATR 版").pipe(lambda d: pd.concat([d, BF.assign(版本="v0.0.11")])).to_csv(OUT / "result_band_2018_2025.csv",
                                                                                     index=False, encoding="utf-8-sig")
YR.to_csv(OUT / "result_year.csv", encoding="utf-8-sig")
PL.to_csv(OUT / "result_placebo.csv", index=False, encoding="utf-8-sig")
RT = time.time() - T0
summary = dict(verdict=V, sentence=S1, C1=C1, C2=C2, C3=C3, C4=C4, p_year=p_y, p_pool=p_p, k=K, k_raw_recomputed=k_raw,
               atr_2018_2025=SJ, v011_2018_2025=SF, new=summ(NEW), common=summ(COMMON), gone=summ(GONE),
               y2026_atr=S26A, y2026_v011=S26F, y2026_common=n26_common, excl_top5=TOPX, gross_cost_split=GCS,
               criteria_sha256=LOCK["criteria_sha256"], impl_sha256=IMPL_SHA, raw_sha256=RAW_SHA, data_end=DATA_END,
               trials_after=LOCK["trials_after"], draws=NDRAW, seed=SEED, runtime_sec=RT, engine_sec=T_ENGINE, checks=CHECKS)
(OUT / "result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1,
                                            default=lambda x: x.item() if hasattr(x, "item") else str(x)), encoding="utf-8")

yes = lambda b: "成立" if b else "不成立"  # noqa: E731
c3txt = "；".join(f"{band_name(int(r.位階))} {int(r.組數)} 組 R {num(r.平均R)}" for r in ELIG.itertuples()) or "沒有 ≥ 10 組的段"
L = [f"# L7_ReboundLong｜門檻 ATR 化盲測：結果（2026-12-04，程式產生）", "",
     f"**判定：{V}。{S1}**", "",
     f"- 判定標準：`L7_ATR_BLIND_CRITERIA_20261204.md`（SHA {LOCK['criteria_sha256'][:8]}，{LOCK['locked_at']} 鎖定）；"
     f"實作口徑：`l7_atr_blind/IMPL_NOTES_20261204.md`（SHA {IMPL_SHA[:8]}，開跑前寫）。",
     f"- 只改兩個門檻：下跌幅度、下引線都從 0.3% 換成 {K} × ATR14；其他規則照凍結的 v0.0.11。",
     f"- 資料：1 分 K 到 {DATA_END}（SHA {RAW_SHA[:8]}）。多重檢定試驗數 1,061 → {LOCK['trials_after']:,}。",
     "- Python＝推論；要 MC 報表核對才算實證。", "",
     "## 一、判定（2018-01-01～2025-12-31 進場的 ATR 版交易）", "",
     "| 條件 | 標準 | 結果 | 判定 |", "|---|---|---|---|",
     f"| C1 | 平均 R > 0 且 t ≥ 2 | {SJ['組數']} 組，平均 R {num(SJ['平均R'])}，t {num(SJ['t'])} | {yes(C1)} |",
     f"| C2 | 新交易平均 R > 0 | 新交易 {len(NEW)} 組，平均 R {num(float(NEW.R.mean()) if len(NEW) else np.nan)} | {yes(C2)} |",
     f"| C3 | 每個 ≥ 10 組的萬點段平均 R > 0 | {c3txt} | {yes(C3)} |",
     f"| C4 | 贏過隨機進場 p < 0.05（兩種抽法都要） | 逐組同年 p {p_y:.4f}；全期混抽 p {p_p:.4f} | {yes(C4)} |", "",
     "## 二、v0.0.11 對 ATR 版（2018–2025）", "",
     "| 指標 | v0.0.11 | ATR 版 | 差異 |", "|---|---|---|---|"]
for lab, key_, d in (("組數", "組數", 0), ("勝率 %", "勝率pct", 1), ("平均 R", "平均R", 2), ("t", "t", 2), ("中位數 R", "中位數R", 2),
                     ("毛利平均 R（不扣滑價）", "毛利平均R", 2), ("淨點合計（2 口）", "淨點合計", 0), ("每口淨利 % 合計", "每口淨pct合計", 2),
                     ("PF", "PF", 2), ("MDD（% 本金）", "MDD本金pct", 1), ("最大單筆虧損（% 本金）", "最大單筆虧損本金pct", 1)):
    a, b = SF.get(key_, np.nan), SJ.get(key_, np.nan)
    diff = num(b - a, d, True) if np.isfinite(a) and np.isfinite(b) else "—"
    extra = rate(a, b) if key_ in ("組數", "淨點合計") else ""
    L.append(f"| {lab} | {num(a, d)} | {num(b, d)} | {diff}{extra} |")
for pool in ("任意分鐘", "下跌波後"):
    for mode in ("逐組同年", "全期混抽"):
        tag_ = "隨機進場 p" if pool == "任意分鐘" else "下跌波後隨機進場 p（只列）"
        L.append(f"| {tag_}（{mode}） | {pget('v0.0.11', pool, mode):.4f} | {pget('ATR 版', pool, mode):.4f} | — |")
L += ["", "- 隨機進場：同持有根數、同口數、同成本、只做多、不跨盤，各抽 10,000 次；p＝隨機合計 ≥ 實際合計的比例。",
      "- 下跌波後：各版本用自己的下跌波定義（v0.0.11＝0.3%，ATR 版＝0.37 ATR），60 分 K 收盤後下一分鐘進場。", "",
      "## 三、逐萬點段（2018–2025）", "",
      "| 位階 | v0.0.11 組數 | v0.0.11 平均 R | ATR 版組數 | ATR 版平均 R | ATR 版 t | ATR 版淨點 |", "|---|---|---|---|---|---|---|"]
for b in sorted(set(BJ.位階 if len(BJ) else []) | set(BF.位階)):
    f_ = BF[BF.位階 == b]
    a_ = BJ[BJ.位階 == b] if len(BJ) else BJ
    L.append(f"| {band_name(int(b))} | {int(f_.組數.iloc[0]) if len(f_) else 0} | {num(f_.平均R.iloc[0]) if len(f_) else '—'} | "
             f"{int(a_.組數.iloc[0]) if len(a_) else 0} | {num(a_.平均R.iloc[0]) if len(a_) else '—'} | "
             f"{num(a_.t.iloc[0]) if len(a_) else '—'} | {num(a_.淨點合計.iloc[0], 0) if len(a_) else '—'} |")
L += ["", "## 四、逐年（含 2026，只列）", "",
      "| 年 | v0.0.11 組數 | v0.0.11 平均 R | v0.0.11 淨點 | ATR 版組數 | ATR 版平均 R | ATR 版淨點 | 門檻點數中位數（0.3% → 0.37 ATR） |",
      "|---|---|---|---|---|---|---|---|"]
for y, r in YR.iterrows():
    def g(c, d=2):
        v = r.get(c, np.nan)
        return num(v, d) if pd.notna(v) else "—"
    L.append(f"| {y} | {g('v0.0.11_組數', 0)} | {g('v0.0.11_平均R')} | {g('v0.0.11_淨點', 0)} | {g('ATR版_組數', 0)} | "
             f"{g('ATR版_平均R')} | {g('ATR版_淨點', 0)} | {g('門檻點_原版', 0)} → {g('門檻點_ATR版', 0)} |")
SN, SC, SG = summ(NEW), summ(COMMON), summ(GONE)
L += ["", "- 門檻點數：ATR 版那一年各組進場當下，原版 0.3% 換算的點數 → ATR 版 0.37 ATR 的點數（中位數）。", "",
      "## 五、新增、共同、消失的交易（2018–2025）", "",
      "| 類別 | 組數 | 平均 R | 淨點合計 |", "|---|---|---|---|",
      f"| ATR 版新增（v0.0.11 沒有） | {SN['組數']} | {num(SN['平均R'])} | {num(SN.get('淨點合計', np.nan), 0)} |",
      f"| 兩版共同 | {SC['組數']} | {num(SC['平均R'])} | {num(SC.get('淨點合計', np.nan), 0)} |",
      f"| 消失（v0.0.11 有、ATR 版沒有） | {SG['組數']} | {num(SG['平均R'])} | {num(SG.get('淨點合計', np.nan), 0)} |", "",
      "## 六、2026 年（k 的來源，只當健全性檢查）", "",
      "| 版本 | 組數 | 平均 R | 淨點合計 |", "|---|---|---|---|",
      f"| v0.0.11 | {S26F['組數']} | {num(S26F['平均R'])} | {num(S26F.get('淨點合計', np.nan), 0)} |",
      f"| ATR 版 | {S26A['組數']} | {num(S26A['平均R'])} | {num(S26A.get('淨點合計', np.nan), 0)} |",
      f"| 兩版共同 | {n26_common} | — | — |", "",
      "## 七、去掉最賺 5 組（2018–2025，只列）", "",
      "| 版本 | 組數 | 平均 R | 淨點合計 |", "|---|---|---|---|"]
for lab in ("v0.0.11", "ATR 版"):
    s = TOPX[lab]
    L.append(f"| {lab} | {s['組數']} | {num(s['平均R'])} | {num(s.get('淨點合計', np.nan), 0)} |")
L += ["", "## 附錄：毛利和成本拆開看（看到結果後加的；只列，不影響判定）", "",
      "| 期間 | 類別 | 組數 | 每口毛利 % | 每口成本 % | 每口淨利 % | 停損距離中位數（點） |", "|---|---|---|---|---|---|---|"]
for d in GCS:
    L.append(f"| {d['期間']} | {d['類別']} | {d['組數']} | {num(d.get('毛利pct', np.nan), 3)} | {num(d.get('成本pct', np.nan), 3)} | "
             f"{num(d.get('淨利pct', np.nan), 3)} | {num(d.get('停損距離中位數', np.nan), 0)} |")
L += ["", "## 八、下一步（照判定標準第三節）", "", f"- {NEXT}", "",
      "## 九、紀律", "",
      "- 看到結果後不改標準、不改 k、不再試別的 k。",
      f"- 多重檢定試驗數 1,061 → {LOCK['trials_after']:,}。v0.0.11 照樣凍結、前瞻照跑。", "",
      f"## 十、自我檢查（{len(CHECKS)} 項全部通過；任何一項不符程式會停、不判定）", ""]
L += [f"- {c['檢查']}" + (f"：{c['說明']}" if c["說明"] else "") for c in CHECKS]
L += ["", f"- 執行時間 {RT:.0f} 秒（兩次引擎同時跑 {T_ENGINE:.0f} 秒）。",
      "- 逐筆：`l7_atr_blind/result_trades_atr.csv`；其他表：`l7_atr_blind/result_*.csv`、`result.json`。"]
RES.write_bytes(("\n".join(L) + "\n").encode("utf-8"))
shutil.copyfile(__file__, str(__file__) + ".txt")
print("\n".join(L))
print(f"L7_ATR_BLIND 完成：判定＝{V}；自我檢查 {len(CHECKS)} 項全部通過")
