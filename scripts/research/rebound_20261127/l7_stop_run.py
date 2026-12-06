"""L7_ReboundLong｜停損研究：跑引擎、回歸、機制自檢、壓力測試、照標準判定、寫結果檔。
Willy 12/4 原話：「停損研究照跑」「改成砍半 17%」。
判定標準：docs/research/rebound_20261127/L7_STOP_CRITERIA_20261204.md（雜湊在 l7_stop/LOCK.json；12/4 13:08 開跑前寫死）
步驟：
  1. 檢查凍結檔、判定標準、引擎雜湊。
  2. 同時跑 10 次引擎：原版（新輸入全關）、① k＝1.5／2／2.5 × 安全網滑價 5／20、③ 15／30 分、④ 1 小時。
  3. 回歸：原版逐筆＝hammer_v011/fix/final；原版收盤停損超跌＝2,291 點（12/4 停損量化）。
  4. 機制自檢：每一腿成交價、觸發條件、持倉中沒有漏掉的觸發、損益重算、不跨盤。
  5. 壓力測試（①）。
  6. 照標準判定；2 層以上通過才跑組合（1–2 次），再判定一次。
  7. 寫結果檔；跑完再查一次凍結檔、標準、引擎雜湊。
執行（在專案根目錄，約 1–2 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_stop_run.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：L7_STOP 完成：採用＝…；自我檢查 N 項全部通過
輸出：docs/research/rebound_20261127/L7_STOP_RESULT_20261204.md；l7_stop/ 底下各組資料夾、result_*.csv、result.json
口徑：大台 2 口、1 點 200 元、本金 200 萬；滑價每口每邊 5 點（限價單不扣；安全網照該組設定）。Python＝推論，MC 報表才是實證。
"""
import hashlib
import json
import re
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
OUT = DOC / "l7_stop"
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
LOCK = json.loads((OUT / "LOCK.json").read_text(encoding="utf-8"))
CRIT = DOC / LOCK["criteria_file"]
ENGINE = HERE / "l7_stop_ref.py"
FIN = DOC / "hammer_v011/fix/final"
RES = DOC / "L7_STOP_RESULT_20261204.md"
SLIP, QTY, PT, CAP = 5.0, 2, 200, 2_000_000
CAPP, KEEPC, KEEPO, KEEPT, SSLIP = (float(LOCK[k]) for k in ("stress_cap_pct", "cost_keep", "overshoot_keep", "top5_keep", "stress_slip"))
KS = [float(k) for k in LOCK["ks"]]
KMAIN = 2.0
TFM, TFC, TB = int(LOCK["tf_main"]), int(LOCK["tf_contrast"]), int(LOCK["time_bars"])
ORIG_OVER = 2291.0          # 12/4 停損量化（HAMMER_V011_STOP_SIZING_20261204.md 第二節）
FROZEN = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0,
              WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MinWickPct=0.3, MoveBar=9999)
CHECKS = []
assert KMAIN in KS and TB == 1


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
    check(f"{stage}：判定標準雜湊＝LOCK.json", sha(CRIT) == LOCK["criteria_sha256"], LOCK["criteria_sha256"][:8])
    check(f"{stage}：引擎雜湊＝LOCK.json", sha(ENGINE) == LOCK["engine_sha256"], LOCK["engine_sha256"][:8])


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


def kt(k):
    return f"{k:.1f}".replace(".", "")


# ======================================================================
# 1. 雜湊
# ======================================================================
frozen_ok("開跑前")
RAW_SHA = sha(RAW)

# ======================================================================
# 2. 引擎（同時跑）
# ======================================================================
RUNS = {"regress": {}}
for k in KS:
    RUNS[f"net{kt(k)}_s5"] = dict(CapATR=k)
for k in KS:
    RUNS[f"net{kt(k)}_s20"] = dict(CapATR=k, CapSlip=SSLIP)
RUNS[f"tf{TFM}"] = dict(StopTF=TFM)
RUNS[f"tf{TFC}"] = dict(StopTF=TFC)
RUNS[f"time{TB}"] = dict(TimeStopBars=TB)
LABEL = {"regress": "原版（v0.0.11）", f"tf{TFM}": f"③ {TFM} 分（主）", f"tf{TFC}": f"③ {TFC} 分（對照）", f"time{TB}": "④ 1 小時"}
for k in KS:
    LABEL[f"net{kt(k)}_s5"] = f"① k＝{k:g}" + ("（主）" if k == KMAIN else "")
    LABEL[f"net{kt(k)}_s20"] = f"① k＝{k:g}｜滑價 20"
T_ENG = []


MAXP = 4      # 一次最多同時跑 4 個引擎（12/4 第一次同時跑 10 個，記憶體不足中斷）


def run_batch(runs):
    t = time.time()
    items = list(runs.items())
    for s0 in range(0, len(items), MAXP):
        procs = {tag: subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(ENGINE), str(RAW),
                                        *[f"{a}={b}" for a, b in dict(FROZEN, **prm).items()], f"tag={tag}"],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
                 for tag, prm in items[s0:s0 + MAXP]}
        for tag, p in procs.items():
            so, se = p.communicate()
            last = (so.strip().splitlines() or ["（沒有輸出）"])[-1]
            check(f"引擎 {tag} 正常結束", p.returncode == 0, last if p.returncode == 0 else se[-1500:])
            zero = [int(x) for x in re.findall(r"持倉不為零：(\d+) 次", so)]
            check(f"引擎 {tag}：清倉、結算日、市價全出後下一分鐘都空手", len(zero) == 3 and sum(zero) == 0, zero)
            check(f"引擎 {tag}：停損出場都出清", "全部停損出場都出清：通過" in so, "")
    T_ENG.append(time.time() - t)
    print(f"{len(runs)} 次引擎（每批最多 {MAXP} 個同時跑）{T_ENG[-1]:.0f} 秒", flush=True)


run_batch(RUNS)


def load(d):
    return (pd.read_csv(d / "trades.csv", parse_dates=["entry_time", "exit_time"]),
            pd.read_csv(d / "exit_legs.csv", parse_dates=["entry_time", "time"]))


# ======================================================================
# 3. 回歸
# ======================================================================
F, FL = load(FIN)
RG, RGL = load(OUT / "regress")
cols = list(F.columns)
check("回歸：新輸入全關時，逐筆＝v0.0.11（hammer_v011/fix/final）", len(RG) == len(F) and RG[cols].equals(F), f"{len(RG)} 組")
check("回歸：出場腿＝v0.0.11", len(RGL) == len(FL) and RGL.equals(FL), f"{len(RGL)} 腿")

# ======================================================================
# 原始 1 分 K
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
IN_DAY = (MOD > 525) & (MOD <= 825)
EL = np.where(IN_DAY, MOD - 525, np.where(MOD > 900, MOD - 900, MOD + 1440 - 900))
NOW_PX = float(C[-1])
DATA_START, DATA_END = str(pd.Timestamp(TS[0])), str(pd.Timestamp(TS[-1]))
del df

# 60 分 K（切法同引擎：盤別開盤起算）
SLOT = (EL - 1) // 60
KEY = SESS * 100 + SLOT
st_idx = np.flatnonzero(np.r_[True, np.diff(KEY) != 0])
en_idx = np.r_[st_idx[1:] - 1, N - 1]
bO, bH, bL, bC = O[st_idx], np.maximum.reduceat(H, st_idx), np.minimum.reduceat(L, st_idx), C[en_idx]
NB = len(st_idx)
slot_end = np.minimum((SLOT[st_idx] + 1) * 60, np.where(IN_DAY[st_idx], 300, 840))
on_time = EL[en_idx] >= slot_end
proc_min = np.where(on_time, en_idx, en_idx + 1)      # 引擎處理這根收盤的那一分鐘（最後一分鐘缺時晚一分鐘）
closed = np.ones(NB, bool)
closed[-1] = bool(on_time[-1])
TR = np.r_[np.nan, np.maximum(bH[1:], bC[:-1]) - np.minimum(bL[1:], bC[:-1])]
ATRb = pd.Series(TR).rolling(14).mean().to_numpy()   # 含該根


def tidx(s):
    v = pd.to_datetime(pd.Series(s)).to_numpy().astype("datetime64[m]").astype(np.int64)
    i = np.searchsorted(TSI, v)
    assert (i < N).all() and (TSI[np.minimum(i, N - 1)] == v).all(), "時間對不到 1 分 K"
    return i


BASE_NAMES = {"HM_Target", "HM_MAHalf", "HM_Flat", "HM_CloseStop", "HM_LowBreak", "HM_Invalid"}


def enrich(tag, prm):
    T, LG = load(OUT / tag)
    lab = LABEL[tag]
    k = float(prm.get("CapATR", 0.0))
    cs = float(prm.get("CapSlip", SLIP))
    tf = int(prm.get("StopTF", 0))
    tb = int(prm.get("TimeStopBars", 0))
    allowed = BASE_NAMES | ({"HM_Net"} if k > 0 else set()) | ({"HM_TFStop"} if tf > 0 else set()) | ({"HM_TimeStop"} if tb > 0 else set())
    check(f"{lab}：出場委託名稱都在預期內", set(LG.name) <= allowed, sorted(set(LG.name) - allowed))
    T = T.sort_values("entry_time").reset_index(drop=True)
    T["年"] = T.entry_time.dt.year
    check(f"{lab}：進場都在 2018–2026", bool(T.年.between(2018, 2026).all()), f"{len(T)} 組，{T.年.min()}–{T.年.max()}")
    T["每口淨pct"] = 100 * T.net_pts / (QTY * T.entry)
    ie = tidx(T.entry_time)
    check(f"{lab}：進場價＝進場那分鐘開盤", np.array_equal(O[ie], T.entry.to_numpy(float)), "")
    pos = pd.Index(T.entry_time).get_indexer(LG.entry_time)
    check(f"{lab}：每一腿都對得到交易", bool((pos >= 0).all()), f"{len(LG)} 腿")
    il = tidx(LG.time)
    nm, px, q = LG.name.to_numpy(), LG.price.to_numpy(float), LG.qty.to_numpy(float)
    ent = T.entry.to_numpy(float)[pos]
    lmt, net = nm == "HM_Target", nm == "HM_Net"
    mkt = ~lmt & ~net
    check(f"{lab}：市價出場＝下一分鐘開盤", np.array_equal(px[mkt], O[il[mkt]]), f"{int(mkt.sum())} 腿")
    tg = T.target.to_numpy(float)[pos] + 1
    check(f"{lab}：目標限價成交＝max(開盤, 目標＋1)，該分鐘最高 ≥ 目標＋1",
          np.array_equal(px[lmt], np.maximum(O[il], tg)[lmt]) and bool((H[il] >= tg)[lmt].all()), f"{int(lmt.sum())} 腿")
    if k > 0:
        npx = np.floor(ent - k * T.atr.to_numpy(float)[pos])
        check(f"{lab}：安全網成交＝min(開盤, 安全網)，該分鐘最低 ≤ 安全網",
              np.array_equal(px[net], np.minimum(O[il], npx)[net]) and bool((L[il] <= npx)[net].all()), f"{int(net.sum())} 腿")
    slip = np.where(lmt, 0.0, np.where(net, cs, SLIP))
    n = len(T)
    gross = pd.Series(q * (px - ent)).groupby(pos).sum().reindex(range(n), fill_value=0).to_numpy()
    cost = SLIP * QTY + pd.Series(slip * q).groupby(pos).sum().reindex(range(n), fill_value=0).to_numpy()
    check(f"{lab}：損益重算＝引擎（毛點、淨點逐組）", np.allclose(gross, T.gross_pts) and np.allclose(gross - cost, T.net_pts), "")
    qs = pd.Series(q).groupby(pos).sum().reindex(range(n), fill_value=0).to_numpy()
    check(f"{lab}：每組出場口數合計＝{QTY}", bool((qs == QTY).all()), "")
    last = pd.Series(il).groupby(pos).max().reindex(range(n)).to_numpy()
    check(f"{lab}：持有都不跨盤", bool((SESS[ie] == SESS[last]).all()), "")
    fl = LG.left.to_numpy() == 0
    check(f"{lab}：每組剛好一腿出清、在最後一分鐘", bool((np.bincount(pos[fl], minlength=n) == 1).all()) and bool((il[fl] == last[pos[fl]]).all()), "")
    fin = np.empty(n, object)
    fin[pos[fl]] = nm[fl]
    full = np.isin(nm, ["HM_Net", "HM_TFStop", "HM_TimeStop", "HM_CloseStop"])
    check(f"{lab}：停損類出場都出清", bool((LG.left.to_numpy()[full] == 0).all()), f"{int(full.sum())} 腿")
    stop = T.stop.to_numpy(float)
    entry = T.entry.to_numpy(float)
    if k > 0:                        # ① 從進場後下一分鐘起，到最後出場前一分鐘，最低價都沒碰到安全網
        nt = np.floor(entry - k * T.atr.to_numpy(float))
        miss = [str(T.entry_time[i]) for i in range(n) if (L[ie[i] + 1:last[i]] <= nt[i]).any()]
        check(f"{lab}：持倉中沒有漏掉的安全網觸發", not miss, miss[:3])
    if tf > 0:                       # ③ 觸發分鐘＝最後出場前一分鐘；更早的 TF 分 K 收盤都沒有 ≤ 停損線
        bkt = SESS * 100000 + (EL - 1) // tf
        endm = EL % tf == 0
        bad, nf = [], 0
        for i in range(n):
            m = np.arange(ie[i] + 1, last[i])
            if len(m) == 0:
                if fin[i] == "HM_TFStop":
                    bad.append(str(T.entry_time[i]))
                continue
            c_ = (endm[m] & (C[m] <= stop[i])) | ((bkt[m] != bkt[m - 1]) & ~endm[m - 1] & (C[m - 1] <= stop[i]))
            if c_[:-1].any() or (fin[i] == "HM_TFStop" and not c_[-1]):
                bad.append(str(T.entry_time[i]))
            nf += fin[i] == "HM_TFStop"
        check(f"{lab}：{tf} 分 K 收盤停損觸發時點正確、沒有漏掉", not bad, f"{nf} 組；不符 {bad[:3]}")
    if tb > 0:                       # ④ 進場後第 1 根 60 分 K 收盤 < 進場價 → 那一分鐘送出場
        bad, nf = [], 0
        for i in range(n):
            kb = np.searchsorted(st_idx, ie[i], side="right") - 1
            pm, under = proc_min[kb], C[en_idx[kb]] < entry[i]
            if fin[i] == "HM_TimeStop" and not (last[i] - 1 == pm and under):
                bad.append(str(T.entry_time[i]))
            if pm <= last[i] - 1 and under and last[i] - 1 != pm:
                bad.append(str(T.entry_time[i]))
            nf += fin[i] == "HM_TimeStop"
        check(f"{lab}：時間停損觸發時點正確、沒有漏掉", not bad, f"{nf} 組；不符 {bad[:3]}")
    T["ie"], T["il_last"], T["final"] = ie, last, fin
    LG = LG.assign(pos=pos, il=il, slip=slip, ent=ent)
    return T, LG


def intraday_mdd(T, LG):
    """盤中回撤（點，2 口）：持倉中每分鐘用 1 分 K 最低價標價找谷底、收盤價更新高點；已出場的腿用實際成交。"""
    peak = mdd = base = 0.0
    for i, t in enumerate(T.itertuples()):
        g = LG[LG.pos == i].sort_values("il")
        m = np.arange(int(t.ie), int(t.il_last))
        if len(m):
            gi = g.il.to_numpy()
            cq = np.r_[0.0, np.cumsum(g.qty.to_numpy(float))]
            cr = np.r_[0.0, np.cumsum(g.qty.to_numpy(float) * (g.price.to_numpy(float) - t.entry) - g.slip.to_numpy(float) * g.qty.to_numpy(float))]
            j = np.searchsorted(gi, m, side="right")
            b0 = base - SLIP * QTY + cr[j]
            qo = QTY - cq[j]
            lo, cl = b0 + qo * (L[m] - t.entry), b0 + qo * (C[m] - t.entry)
            pk = np.maximum.accumulate(np.r_[peak, cl])[:-1]
            mdd = max(mdd, float((pk - lo).max()))
            peak = max(peak, float(cl.max()))
        base += t.net_pts
        peak = max(peak, base)
        mdd = max(mdd, peak - base)
    return mdd


TOP5 = None


def metrics(T, LG):
    s = T.net_pts.to_numpy(float)
    pct = T.每口淨pct.to_numpy(float)
    yr = T.年.to_numpy()
    om = LG.name.isin(["HM_CloseStop", "HM_TFStop"]).to_numpy()
    over = float(((T.stop.to_numpy(float)[LG.pos.to_numpy()[om]] - LG.price.to_numpy(float)[om]) * LG.qty.to_numpy(float)[om]).sum())
    keep = {}
    for r in TOP5.itertuples():
        h = T.net_pts[T.entry_time == r.entry_time]
        keep[str(r.entry_time)] = float(h.iloc[0] / r.net_pts) if len(h) else 0.0
    return dict(組數=len(T), nA=int((yr <= 2025).sum()), nB=int((yr == 2026).sum()), 勝率=float(100 * (s > 0).mean()), PF=pf(s),
                淨點=float(s.sum()), A=float(pct[yr <= 2025].sum()), B=float(pct[yr == 2026].sum()), all=float(pct.sum()),
                最大單筆虧損=max(0.0, -float(pct.min())) / 100 * NOW_PX * QTY * PT / CAP * 100,
                平倉回撤=mdd_closed(s) * PT / CAP * 100, 盤中回撤=intraday_mdd(T, LG) * PT / CAP * 100,
                over=over, keep=keep, keep_min=min(keep.values()),
                exits={str(a): int(b) for a, b in LG.name.value_counts().items()},
                years={int(a): float(b) for a, b in T.groupby("年").每口淨pct.sum().items()})


TT, LL, M = {}, {}, {}
TT["regress"], LL["regress"] = enrich("regress", {})
TOP5 = TT["regress"].sort_values(["net_pts", "entry_time"], ascending=[False, True]).head(5)[["entry_time", "net_pts", "entry"]].reset_index(drop=True)
for tag, prm in RUNS.items():
    if tag != "regress":
        TT[tag], LL[tag] = enrich(tag, prm)
for tag in RUNS:
    M[tag] = metrics(TT[tag], LL[tag])
o = M["regress"]
check("原版收盤停損超跌＝2,291 點（12/4 停損量化）", o["over"] == ORIG_OVER, f"{o['over']:.0f}")
check("原版 78 組（2018–2025 50 組、2026 28 組）", (o["組數"], o["nA"], o["nB"]) == (78, 50, 28), f"{o['組數']}／{o['nA']}／{o['nB']}")
check("原版全期每口名目 % 合計 > 0（①的 (b) 才有意義）", o["all"] > 0, f"{o['all']:.4f}")
sig_k = np.searchsorted(en_idx, TT["regress"].ie.to_numpy() - 1, side="right") - 1
check("60 分 K 重組：訊號 K 的 ATR14＝引擎（78 組）", np.allclose(ATRb[sig_k], TT["regress"].atr, atol=1e-6), "")

# ======================================================================
# 4. 壓力測試（①）
# ======================================================================
kl = NB - 1 if closed[-1] else NB - 2
ATR_NOW, BC_NOW = float(ATRb[kl]), float(bC[kl])
ATR_NOW_PCT = ATR_NOW / BC_NOW
cand = np.flatnonzero(closed & (TS[st_idx] >= np.datetime64("2018-01-01")))
oc = 100 * (bO - bC) / bO
top = cand[np.argsort(-oc[cand], kind="stable")[:5]]


def capp(pts_per_lot_now):
    return 100 * pts_per_lot_now * QTY * PT / CAP


SROWS = []
for kk in top:
    a, b = st_idx[kk], en_idx[kk]
    e = O[a]
    r = {"60分K結束": str(pd.Timestamp(TS[b])), "開到收跌幅pct": float(oc[kk]),
         "無安全網": capp((e - bC[kk] + SLIP + SLIP) / e * NOW_PX)}
    for k in KS:
        netp = np.floor(e * (1 - k * ATR_NOW_PCT))
        hit = np.flatnonzero(L[a + 1:b + 1] <= netp)
        loss = (e - (min(O[a + 1 + hit[0]], netp) - SSLIP) + SLIP) if len(hit) else (e - bC[kk] + SLIP + SLIP)
        r[f"k{k:g}"] = capp(loss / e * NOW_PX)
        r[f"k{k:g}_碰到"] = bool(len(hit))
    SROWS.append(r)
S = pd.DataFrame(SROWS)
SMAX = {k: float(S[f"k{k:g}"].max()) for k in KS}
check("壓力測試：5 根 60 分 K 都是已收盤、2018 以後", len(top) == 5 and bool(closed[top].all()), list(S["60分K結束"]))
print(f"現在指數 {NOW_PX:,.0f}；最後一根已收盤 60 分 K（{pd.Timestamp(TS[en_idx[kl]])}）ATR14＝{ATR_NOW:.1f} 點（{100 * ATR_NOW_PCT:.3f}%）", flush=True)

# ======================================================================
# 5. 判定（照 L7_STOP_CRITERIA_20261204.md 第二節；看到結果後不改）
# ======================================================================
CR = []


def crit(layer, cand_, item, val, thr, ok, judged=True):
    CR.append(dict(防線=layer, 候選=cand_, 條件=item, 數值=val, 門檻=thr,
                   結果=("通過" if ok else "不通過") if judged else ("對照：" + ("符合" if ok else "不符合"))))
    return bool(ok)


PK = {}
for k in KS:
    c5, c20 = M[f"net{kt(k)}_s5"], M[f"net{kt(k)}_s20"]
    cd = f"k＝{k:g}"
    thr_b = KEEPC * o["all"]
    PK[k] = all([crit("①", cd, "(a) 壓力測試最大虧損（本金 %）", SMAX[k], f"≤ {CAPP:g}", SMAX[k] <= CAPP),
                 crit("①", cd, "(b) 全期每口名目 % 合計", c5["all"], f"≥ 原版 × {KEEPC:g}＝{thr_b:.3f}", c5["all"] >= thr_b),
                 crit("①", cd, "(c1) 最賺 5 組最少保留", c5["keep_min"], f"≥ {KEEPT:g}", c5["keep_min"] >= KEEPT),
                 crit("①", cd, "(c2) 滑價 20：全期每口名目 % 合計", c20["all"], f"≥ {thr_b:.3f}", c20["all"] >= thr_b),
                 crit("①", cd, "(c2) 滑價 20：最賺 5 組最少保留", c20["keep_min"], f"≥ {KEEPT:g}", c20["keep_min"] >= KEEPT)])
P1 = all(PK.values())                       # (c3) 三個 k 都要過


def eval3(tag, judged):
    c = M[tag]
    cd = f"{RUNS[tag]['StopTF']} 分"
    return all([crit("③", cd, "(a) 收盤停損超跌點數", c["over"], f"≤ 原版 × {KEEPO:g}＝{KEEPO * o['over']:.1f}", c["over"] <= KEEPO * o["over"], judged),
                crit("③", cd, "(b) 2018–2025 每口名目 % 合計", c["A"], f"≥ 原版 {o['A']:.3f}", c["A"] >= o["A"], judged),
                crit("③", cd, "(b) 2026 每口名目 % 合計", c["B"], f"≥ 原版 {o['B']:.3f}", c["B"] >= o["B"], judged),
                crit("③", cd, "(c1) 最賺 5 組最少保留", c["keep_min"], f"≥ {KEEPT:g}", c["keep_min"] >= KEEPT, judged)])


P3 = eval3(f"tf{TFM}", True)
P3C = eval3(f"tf{TFC}", False)
c4 = M[f"time{TB}"]
P4 = all([crit("④", "1 小時", "2018–2025 每口名目 % 合計", c4["A"], f"> 原版 {o['A']:.3f}", c4["A"] > o["A"]),
          crit("④", "1 小時", "2026 每口名目 % 合計", c4["B"], f"> 原版 {o['B']:.3f}", c4["B"] > o["B"]),
          crit("④", "1 小時", "(c1) 最賺 5 組最少保留", c4["keep_min"], f"≥ {KEEPT:g}", c4["keep_min"] >= KEEPT)])

PASSED = [x for x, p in (("①", P1), ("③", P3), ("④", P4)) if p]
COMBO = None
if len(PASSED) >= 2:
    prm = {}
    if "①" in PASSED:
        prm["CapATR"] = KMAIN
    if "③" in PASSED:
        prm["StopTF"] = TFM
    if "④" in PASSED:
        prm["TimeStopBars"] = TB
    R2 = {"combo_s5": prm}
    if "①" in PASSED:
        R2["combo_s20"] = dict(prm, CapSlip=SSLIP)
    LABEL["combo_s5"] = "組合（" + "＋".join(PASSED) + "）"
    LABEL["combo_s20"] = LABEL["combo_s5"] + "｜滑價 20"
    RUNS.update(R2)
    run_batch(R2)
    okc = []
    for tag in R2:
        TT[tag], LL[tag] = enrich(tag, RUNS[tag])
        M[tag] = metrics(TT[tag], LL[tag])
        c = M[tag]
        cd = LABEL[tag]
        okc += [crit("組合", cd, "2018–2025 每口名目 % 合計", c["A"], f"≥ 原版 {o['A']:.3f}", c["A"] >= o["A"]),
                crit("組合", cd, "2026 每口名目 % 合計", c["B"], f"≥ 原版 {o['B']:.3f}", c["B"] >= o["B"]),
                crit("組合", cd, "(c1) 最賺 5 組最少保留", c["keep_min"], f"≥ {KEEPT:g}", c["keep_min"] >= KEEPT)]
    COMBO = all(okc)
ALLV = {"①": M[f"net{kt(KMAIN)}_s5"]["all"], "③": M[f"tf{TFM}"]["all"], "④": M[f"time{TB}"]["all"]}
ORDER = ["①", "④", "③"]
if not PASSED:
    ADOPT = []
elif len(PASSED) == 1 or COMBO:
    ADOPT = list(PASSED)
else:
    ADOPT = [sorted(PASSED, key=lambda x: (-ALLV[x], ORDER.index(x)))[0]]
NAME = {"①": "防線①盤中安全網（k＝2）", "③": f"防線③ {TFM} 分 K 收盤停損", "④": "防線④ 1 小時時間停損"}
ADOPT_TXT = "無（v0.0.11 不動）" if not ADOPT else "＋".join(NAME[x] for x in ADOPT)

# ======================================================================
# 6. 寫檔
# ======================================================================
frozen_ok("跑完後")
CRD = pd.DataFrame(CR)
CRD.to_csv(OUT / "result_criteria.csv", index=False, encoding="utf-8-sig")
S.to_csv(OUT / "result_stress.csv", index=False, encoding="utf-8-sig")
SUM = pd.DataFrame([dict(組=LABEL[t], tag=t, **{a: b for a, b in M[t].items() if a not in ("keep", "exits", "years")}) for t in RUNS])
SUM.to_csv(OUT / "result_summary.csv", index=False, encoding="utf-8-sig")
K5 = pd.DataFrame({LABEL[t]: M[t]["keep"] for t in RUNS})
K5.index.name = "最賺5組進場"
K5.to_csv(OUT / "result_top5.csv", encoding="utf-8-sig")
YR = pd.DataFrame({LABEL[t]: M[t]["years"] for t in RUNS}).sort_index()
YR.index.name = "年"
YR.to_csv(OUT / "result_years.csv", encoding="utf-8-sig")
pd.DataFrame(CHECKS).to_csv(OUT / "result_checks.csv", index=False, encoding="utf-8-sig")


def p2(x):
    return num(x, 2, True) + "%"


def failed(layer):
    d = CRD[(CRD.防線 == layer) & (CRD.結果 == "不通過")]
    return "；".join(f"{r.候選} {r.條件} {num(r.數值, 3)}（門檻 {r.門檻}）" for r in d.itertuples()) or "—"


if not ADOPT:
    concl = "三道防線都沒過事先寫死的標準，v0.0.11 的停損不動、前瞻照跑。"
elif len(PASSED) >= 2 and not COMBO:
    concl = f"{'、'.join(PASSED)} 都通過，但組合確認沒過；照規則只採用{ADOPT_TXT}，下一步寫 MC 程式給你跑報表核對。"
elif len(ADOPT) == 1:
    concl = f"只有{ADOPT_TXT}通過，採用它；下一步寫 MC 程式給你跑報表核對。"
else:
    concl = f"採用組合：{ADOPT_TXT}；下一步寫 MC 程式給你跑報表核對。"

W = ["# L7_ReboundLong｜停損研究結果（2026-12-04）", "",
     f"**總結論：{concl}**", "",
     "- Willy 12/4 原話：「停損研究照跑」「改成砍半 17%」。",
     f"- 判定標準開跑前寫死：`L7_STOP_CRITERIA_20261204.md`（SHA {LOCK['criteria_sha256'][:8]}，{LOCK['locked_at'].replace('T', ' ')}）；引擎 `l7_stop_ref.py`（SHA {LOCK['engine_sha256'][:8]}）。",
     f"- 對象：凍結 v0.0.11 的 78 組；每組只加一道防線，其他規則一條不動。資料：1 分 K {DATA_START[:16]}～{DATA_END[:16]}（SHA {RAW_SHA[:8]}）。",
     "- 口徑：大台 2 口、本金 200 萬；每口名目 %＝淨點 ÷ 2 ÷ 進場價 × 100（合計＝每組相加）；滑價每口每邊 5 點（限價單不扣）。",
     "- Python＝推論；採用的版本要 MC 報表逐筆核對才算實證。", "",
     "## 一、判定", "",
     "| 防線 | 做法 | 結果 | 沒過的條件 |", "|---|---|---|---|",
     f"| ① 盤中安全網 | 進場就掛停損單在 進場價 − k × 訊號 ATR14 | {'通過' if P1 else '不通過'} | {failed('①')} |",
     f"| ③ 破線後主動防線 | 每根 {TFM} 分 K 收盤 ≤ 停損線就市價出 | {'通過' if P3 else '不通過'} | {failed('③')} |",
     f"| ④ 時間停損 | 進場後第 1 根 60 分 K 收盤 < 進場價就市價出 | {'通過' if P4 else '不通過'} | {failed('④')} |",
     f"| 組合確認 | 2 層以上通過才跑 | {'沒跑（通過的不到 2 層）' if COMBO is None else ('通過' if COMBO else '不通過')} | {failed('組合') if COMBO is not None else '—'} |", "",
     f"**採用：{ADOPT_TXT}**", "",
     "## 二、逐條數字", "", "| 防線 | 候選 | 條件 | 數值 | 門檻 | 結果 |", "|---|---|---|---|---|---|"]
W += [f"| {r.防線} | {r.候選} | {r.條件} | {num(r.數值, 3)} | {r.門檻} | {r.結果} |" for r in CRD.itertuples()]
W += ["", f"- ③ {TFC} 分只列對照、不單獨採用（標準第一節）。",
      "", "## 三、各組比較（只列，不影響判定）", "",
      "| 組 | 組數 | 2018–2025 | 2026 | 全期（對原版） | 淨點（2 口） | PF | 最大單筆虧損* | 平倉回撤 | 盤中回撤 | 收盤停損超跌 | 最賺 5 組最少保留 |",
      "|---|---|---|---|---|---|---|---|---|---|---|---|"]
for t in RUNS:
    c = M[t]
    W.append(f"| {LABEL[t]} | {c['組數']} | {p2(c['A'])} | {p2(c['B'])} | {p2(c['all'])}{'' if t == 'regress' else rate(o['all'], c['all'])} | "
             f"{num(c['淨點'], 0, True)} | {num(c['PF'], 2)} | {num(c['最大單筆虧損'], 1)}% | {num(c['平倉回撤'], 1)}% | {num(c['盤中回撤'], 1)}% | "
             f"{num(c['over'], 0)} | {num(100 * c['keep_min'], 0)}% |")
W += ["", "- 每口名目 % 合計＝每組淨利佔進場價的百分比相加（不受指數位階影響）。",
      "- *最大單筆虧損＝每口名目 % 最差那組，換算現在指數、大台 2 口佔本金 %。平倉回撤、盤中回撤＝當時點數佔本金 %；盤中回撤用 1 分 K 最低價標價。",
      "- 收盤停損超跌＝HM_CloseStop＋HM_TFStop 出場腿 Σ(停損線 − 成交價) × 口數（點）。", "",
      f"## 四、壓力測試（①；現在指數 {NOW_PX:,.0f}、最後一根已收盤 60 分 K {str(pd.Timestamp(TS[en_idx[kl]]))[:16]} 的 ATR14 {ATR_NOW:,.1f} 點＝{100 * ATR_NOW_PCT:.3f}%）", "",
      "| 60 分 K（結束時間） | 開到收跌幅 | 沒有安全網 | " + " | ".join(f"k＝{k:g}" for k in KS) + " |", "|---|---|---|" + "---|" * len(KS)]
for r in SROWS:
    W.append(f"| {r['60分K結束'][:16]} | {num(r['開到收跌幅pct'], 2)}% | {num(r['無安全網'], 1)}% | "
             + " | ".join(f"{num(r[f'k{k:g}'], 1)}%{'' if r[f'k{k:g}_碰到'] else '（沒碰到）'}" for k in KS) + " |")
W += [f"| **最大** | | {num(S['無安全網'].max(), 1)}% | " + " | ".join(f"**{num(SMAX[k], 1)}%**" for k in KS) + " |",
      "", f"- 門檻：單筆最大虧損 ≤ 本金 {CAPP:g}%（大台 2 口／200 萬）。安全網成交滑價 {SSLIP:g} 點、進場滑價 5 點；虧損換算到現在指數。", "",
      "## 五、原版最賺 5 組保留多少（新版本這組淨點 ÷ 原版這組淨點）", "",
      "| 進場 | 原版淨點 | " + " | ".join(LABEL[t] for t in RUNS if t != "regress") + " |", "|---|---|" + "---|" * (len(RUNS) - 1)]
for r in TOP5.itertuples():
    W.append(f"| {str(r.entry_time)[:16]} | {num(r.net_pts, 0, True)} | "
             + " | ".join(f"{num(100 * M[t]['keep'][str(r.entry_time)], 0)}%" for t in RUNS if t != "regress") + " |")
W += ["", "## 六、逐年每口名目 % 合計（只列）", "", "| 年 | " + " | ".join(LABEL[t] for t in RUNS) + " |", "|---|" + "---|" * len(RUNS)]
for y in YR.index:
    W.append(f"| {y} | " + " | ".join(p2(v) if pd.notna(v) else "—" for v in YR.loc[y]) + " |")
EXN = ["HM_Target", "HM_MAHalf", "HM_Flat", "HM_CloseStop", "HM_LowBreak", "HM_Invalid", "HM_Net", "HM_TFStop", "HM_TimeStop"]
W += ["", "## 七、出場方式（腿數）", "", "| 組 | " + " | ".join(EXN) + " |", "|---|" + "---|" * len(EXN)]
for t in RUNS:
    W.append(f"| {LABEL[t]} | " + " | ".join(str(M[t]["exits"].get(x, 0)) for x in EXN) + " |")
W += ["", f"## 八、自我檢查（{len(CHECKS)} 項全部通過）", "",
      "- 開跑前、跑完後：凍結檔、判定標準、引擎雜湊不變。",
      "- 回歸：新輸入全關時逐筆、出場腿＝v0.0.11；原版收盤停損超跌＝2,291 點（同 12/4 停損量化）；訊號 ATR14 重組＝引擎。",
      "- 每一組：出場委託名稱、進場價、市價／限價／安全網成交價、損益重算、口數、不跨盤、停損類出清；"
      "安全網與 15／30 分 K、時間停損都逐組確認觸發時點正確、持倉中沒有漏掉的觸發。",
      "- 明細：`l7_stop/result_checks.csv`。", "",
      "## 九、下一步", ""]
if ADOPT:
    W += [f"1. 寫 MC 程式（{ADOPT_TXT}），pl_lint、PLEditor 編譯成功才交付。",
          "2. Willy 跑 MC 報表，逐筆和 Python 核對。",
          "3. 核對通過後，凍結新版本要 Willy 裁決；凍結時重訂前瞻標準。v0.0.11 照樣凍結、前瞻照跑，當對照組。"]
else:
    W += ["- v0.0.11 不動、前瞻照跑；停損研究結案（標準不改、不再加候選）。"]
W += ["", "## 十、紀律", "",
      f"- 多重檢定試驗數 {LOCK['trials_before']:,} → {LOCK['trials_after']:,}（組合沒跑也照算）。",
      "- 看到結果後沒有改標準、沒有加候選。",
      "- 第一次執行（12/4）同時跑 10 個引擎，載入資料時記憶體不足中斷（停在引擎自檢，還沒算出任何結果）；改成每批最多 4 個重跑，其他不變。",
      f"- 執行：引擎 {len(T_ENG)} 批共 {sum(len(x) for x in [RUNS])} 次，{sum(T_ENG):.0f} 秒；全程 {time.time() - T0:.0f} 秒。"]
RES.write_bytes(("\n".join(W) + "\n").encode("utf-8"))
json.dump(dict(adopt=ADOPT, adopt_text=ADOPT_TXT, passed=PASSED, combo=COMBO, P1=P1, P1_by_k={f"{k:g}": PK[k] for k in KS}, P3=P3,
               P3_contrast_30=P3C, P4=P4, stress_max={f"{k:g}": SMAX[k] for k in KS}, now_px=NOW_PX, atr_now=ATR_NOW,
               atr_now_pct=ATR_NOW_PCT, data_end=DATA_END, raw_sha256=RAW_SHA, criteria_sha256=LOCK["criteria_sha256"],
               engine_sha256=LOCK["engine_sha256"], checks=len(CHECKS), runs=list(RUNS),
               summary={t: {a: b for a, b in M[t].items()} for t in RUNS}),
          open(OUT / "result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
shutil.copyfile(__file__, str(__file__) + ".txt")
print(SUM[["組", "組數", "A", "B", "all", "淨點", "PF", "最大單筆虧損", "平倉回撤", "盤中回撤", "over", "keep_min"]].round(3).to_string(index=False))
print(S.round(2).to_string(index=False))
print(CRD.to_string(index=False))
print(f"結果檔：{RES}")
print(f"L7_STOP 完成：採用＝{ADOPT_TXT}；自我檢查 {len(CHECKS)} 項全部通過")
