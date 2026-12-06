"""15 分 K 雜訊帶突破 第一輪（Willy 12/5「跑第一輪」）：E1 夜盤（主實驗）、E2 日盤（對照）。
設計與細節（跑之前寫好）：docs/research/rebound_20261127/L7_TF15_PROFIT_RESEARCH_20261205.md 第 7、11 節。
文獻預設、不調參數；2 口、每口每邊 5 點（另列 3 點）。描述表；判讀線見第 7 節。
執行（約 1–2 分鐘）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/n15_noise_round1.py"
預期最後一行：N15_ROUND1 完成：檢查 N 項全過
輸出：docs/research/rebound_20261127/l7_tf/n15_round1/（trades_E1.csv、trades_E2.csv、summary.csv）、L7_TF15_ROUND1_DATA_20261205.md
"""
import hashlib
import math
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
OUT = DOC / "l7_tf/n15_round1"
OUT.mkdir(parents=True, exist_ok=True)
RAW = Path("C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt")
SETTLE = DOC / "l7_tf/selfsim/reg60/settle_days.csv"
BASE_T = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
SHA = {RAW: "a98f8d440f4074ef27837464f080bcaceefba8207416a683ff459c6657bcd47a",
       SETTLE: "afdcb81f3c960c5b3687f169f32b67184468a52511889d73b512a656b3a30f98",
       BASE_T: "142621f9225c4542089e972af1a3befc0de53b8eb5471fadfb75339b05077c21"}
LOOK, QTY = 14, 2
TLEN = {"day": 300, "night": 840}
FLAT = {"day": 295, "night": 835, "settle": 245}        # 強制清倉成交那一分鐘（13:40、04:55、12:50）
LAST = {"day": 270, "night": 810, "settle": 225}        # 最後進場判斷（13:15、04:30、12:30）
CHK = {"day": 299, "night": 839, "settle": 255}         # 清倉檢查（13:44、04:59、13:00）
P25 = pd.Timestamp("2025-01-01")
CUT = pd.Timestamp("2026-06-30 23:59")
OK = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


def load(path):
    raw = pd.read_csv(path, skipinitialspace=True, usecols=[0, 1, 2, 3, 4, 5, 8])
    raw.columns = [c.strip("<>") for c in raw.columns]
    ts = pd.to_datetime(raw.Date + " " + raw.Time.str[:5], format="%Y/%m/%d %H:%M")
    mod = (ts.dt.hour * 60 + ts.dt.minute).to_numpy()
    isday = (mod > 525) & (mod <= 825)
    el = np.where(isday, mod - 525, (mod - 900) % 1440)
    sess = (ts.diff().dt.total_seconds().fillna(1e9) > 3600).cumsum().to_numpy() - 1
    D = dict(ts=ts.to_numpy(), O=raw.Open.to_numpy(float), H=raw.High.to_numpy(float), L=raw.Low.to_numpy(float),
             C=raw.Close.to_numpy(float), V=raw.TotalVolume.to_numpy(float), el=el, sess=sess, isday=isday)
    first = np.r_[0, np.flatnonzero(np.diff(sess)) + 1]
    last = np.r_[first[1:] - 1, len(sess) - 1]
    kind = np.where(isday[first], "day", "night")
    S = pd.DataFrame(dict(first=first, last=last, kind=kind, O=D["O"][first],
                          prevC=np.r_[np.nan, D["C"][last[:-1]]], date=pd.to_datetime(D["ts"][first]).date))
    # 每一盤內的 bar 都要和第一根同一種盤
    mixed = int(sum((isday[f:l + 1] != isday[f]).any() for f, l in zip(first, last)))
    return D, S, mixed


def sigma_tables(D, S):
    """σ[j, t-1]：第 j 個同種盤、開盤後第 t 分鐘；前 14 盤平均（不含自己）。"""
    SIG, JIDX = {}, np.full(len(S), -1)
    for k, T in TLEN.items():
        sids = np.flatnonzero(S.kind.to_numpy() == k)
        JIDX[sids] = np.arange(len(sids))
        M = np.full((len(sids), T), np.nan)
        for j, s in enumerate(sids):
            f, l = S["first"].iat[s], S["last"].iat[s]
            el = D["el"][f:l + 1]
            ok = (el >= 1) & (el <= T)
            M[j, el[ok] - 1] = np.abs(D["C"][f:l + 1][ok] / S.O.iat[s] - 1)
        M = pd.DataFrame(M).ffill(axis=1).fillna(0.0).to_numpy()
        cs = np.vstack([np.zeros((1, T)), np.cumsum(M, axis=0)])
        sig = np.full((len(sids), T), np.nan)
        sig[LOOK:] = (cs[LOOK:-1] - cs[:-1 - LOOK]) / LOOK
        SIG[k] = sig
    return SIG, JIDX


def run(D, S, settle):
    SIG, JIDX = sigma_tables(D, S)
    ts, O, H, L, C, V, EL, SESS = D["ts"], D["O"], D["H"], D["L"], D["C"], D["V"], D["el"], D["sess"]
    N = len(O)
    trades, flat_fail, chk_n, drop, safety = [], [], 0, 0, 0
    pos, pend, pinfo, cur = 0, None, None, None
    for i in range(N):
        s = SESS[i]
        if i == 0 or s != SESS[i - 1]:
            r = S.iloc[s]
            k = r.kind
            st = k == "day" and r.date in settle
            key = "settle" if st else k
            j = JIDX[s]
            tradable = j >= LOOK and not math.isnan(r.prevC)
            Os, pc, T = r.O, r.prevC, TLEN[k]
            fl, la, ck = FLAT[key], LAST[key], CHK[key]
            hiref, loref = max(Os, pc) if tradable else 0, min(Os, pc) if tradable else 0
            pv = vv = 0.0
            vw_cur = math.nan
            lastbar = S["last"].iat[s]
        # 1) 上一分鐘的單，這一分鐘開盤價成交
        if pend is not None:
            act, why = pend
            px = O[i]
            if act in ("exit", "flipL", "flipS") and pos != 0:
                cur.update(exit_time=ts[i], exit=px, reason=why)
                trades.append(cur)
                cur, pos = None, 0
            if act in ("buy", "flipL", "sell", "flipS"):
                pos = 1 if act in ("buy", "flipL") else -1
                cur = dict(kind=k, side="多" if pos == 1 else "空", entry_time=ts[i], entry=px, **pinfo)
            pend, pinfo = None, None
        # 2) VWAP（到這一分鐘為止）
        vw_prev = vw_cur
        typ = (H[i] + L[i] + C[i]) / 3
        pv += typ * V[i]
        vv += V[i]
        vw_cur = pv / vv if vv > 0 else typ
        el = EL[i]
        if tradable:
            if el == ck:
                chk_n += 1
                if pos != 0:
                    flat_fail.append(str(ts[i]))
            # 3) 強制清倉
            if pos != 0 and el >= fl - 1:
                pend = ("exit", "清倉")
            else:
                # 4) 15 分 K 收盤判斷（準時或晚一分鐘）
                on = el % 15 == 0
                late = (not on) and i > 0 and SESS[i - 1] == s and (EL[i - 1] - 1) // 15 != (el - 1) // 15 and EL[i - 1] % 15 != 0
                if on or late:
                    if on:
                        X, vw, tn, dts, dbar = C[i], vw_cur, el, ts[i], i
                    else:
                        X, vw, tn, dts, dbar = C[i - 1], vw_prev, 15 * ((EL[i - 1] - 1) // 15 + 1), ts[i - 1], i - 1
                    tn = min(tn, T)
                    sg = SIG[k][j, tn - 1]
                    ub, lb = hiref * (1 + sg), loref * (1 - sg)
                    allow = tn <= la
                    info = dict(dec_time=dts, dec_late=bool(late), dec_close=X, t_min=int(tn), sigma=sg, ub=ub, lb=lb, vwap=vw, sess=int(s))
                    if pos == 0:
                        if allow and X > ub:
                            pend, pinfo = ("buy", ""), info
                        elif allow and X < lb:
                            pend, pinfo = ("sell", ""), info
                    elif pos == 1 and X < max(ub, vw):
                        if allow and X < lb:
                            pend, pinfo = ("flipS", "翻倉"), info
                        else:
                            pend = ("exit", "停損")
                    elif pos == -1 and X > min(lb, vw):
                        if allow and X > ub:
                            pend, pinfo = ("flipL", "翻倉"), info
                        else:
                            pend = ("exit", "停損")
        # 5) 一盤的最後一根：不該還有單或持倉
        if i == lastbar:
            if pend is not None:
                drop += 1
                pend, pinfo = None, None
            if pos != 0:
                safety += 1
                cur.update(exit_time=ts[i], exit=C[i], reason="盤末強制")
                trades.append(cur)
                cur, pos = None, 0
    t = pd.DataFrame(trades)
    sgn = np.where(t.side == "多", 1, -1)
    t["gross_pts"] = sgn * (t.exit - t.entry) * QTY
    t["net_pts"] = t.gross_pts - QTY * 2 * 5.0
    t["net3_pts"] = t.gross_pts - QTY * 2 * 3.0
    t["entry_time"] = pd.to_datetime(t.entry_time)
    t["exit_time"] = pd.to_datetime(t.exit_time)
    t["dec_time"] = pd.to_datetime(t.dec_time)
    t["first_in_sess"] = ~t.sess.duplicated()
    return t, dict(flat_fail=flat_fail, chk_n=chk_n, drop=drop, safety=safety)


for p, h in SHA.items():
    check(f"開始：{p.name} 雜湊", sha(p) == h, h[:8])
settle = set(pd.to_datetime(pd.read_csv(SETTLE).settle_day).dt.date)
t0 = time.time()
D, S, mixed = load(RAW)
check("每一盤內的 1 分 K 都是同一種盤（日／夜）", mixed == 0, f"{len(S)} 盤（日 {int((S.kind == 'day').sum())}、夜 {int((S.kind == 'night').sum())}）")
TR, info = run(D, S, settle)
print(f"全期執行 {time.time() - t0:.0f} 秒；{len(TR)} 組")
check("清倉檢查時點（13:44、04:59、結算日 13:00）都沒有持倉", not info["flat_fail"], f"檢查 {info['chk_n']} 次，持倉 {len(info['flat_fail'])} 次")
check("沒有盤末強制出場、沒有掉單", info["safety"] == 0 and info["drop"] == 0, f"盤末強制 {info['safety']}、掉單 {info['drop']}")

# ---- 檢查：進出場價＝原始資料該分鐘開盤價；判斷在 15 分 K 收盤 ----
tsn = D["ts"]
ie = np.searchsorted(tsn, TR.entry_time.to_numpy())
ix = np.searchsorted(tsn, TR.exit_time.to_numpy())
check("每筆進場價、出場價＝原始資料那一分鐘的開盤價", bool((D["O"][ie] == TR.entry.to_numpy()).all() and (D["O"][ix] == TR.exit.to_numpy()).all()))
idc = np.searchsorted(tsn, TR.dec_time.to_numpy())
on = D["el"][idc] % 15 == 0
nxt_new_blk = (D["el"][idc + 1] - 1) // 15 != (D["el"][idc] - 1) // 15
check("每筆進場判斷都在 15 分 K 收盤（或那根沒收在整點、下一分鐘才判斷）", bool((on | (TR.dec_late.to_numpy() & nxt_new_blk)).all()),
      f"準時 {int(on.sum())}、晚一分鐘 {int((~on).sum())}")
check("每筆都是判斷後下一分鐘成交", bool((ie == idc + 1 + TR.dec_late.to_numpy().astype(int)).all()))

# ---- 檢查：上緣、下緣用逐盤迴圈獨立重算 ----
kinds = S.kind.to_numpy()
bad = 0
for r in TR.itertuples():
    prior = [x for x in range(r.sess - 1, -1, -1) if kinds[x] == r.kind][:LOOK]
    vals = []
    for x in prior:
        f, l = S["first"].iat[x], S["last"].iat[x]
        el = D["el"][f:l + 1]
        q = np.flatnonzero(el <= r.t_min)
        vals.append(abs(D["C"][f + q[-1]] / S.O.iat[x] - 1) if len(q) else 0.0)
    sg = sum(vals) / LOOK
    o, pc = S.O.iat[r.sess], S.prevC.iat[r.sess]
    if len(prior) != LOOK or abs(sg - r.sigma) > 1e-12 or abs(max(o, pc) * (1 + sg) - r.ub) > 1e-6 or abs(min(o, pc) * (1 - sg) - r.lb) > 1e-6:
        bad += 1
check("每筆的 σ、上緣、下緣用逐盤迴圈重算都相同", bad == 0, f"{len(TR)} 筆，不同 {bad}")
check("進場條件成立：多單收盤 > 上緣、空單收盤 < 下緣",
      bool(((TR.side == "多") & (TR.dec_close > TR.ub) | (TR.side == "空") & (TR.dec_close < TR.lb)).all()))

# ---- 檢查：截到 2026-06-30 重跑（防前視）----
tmp = Path(tempfile.mkdtemp(prefix="n15_"))
lastk = int(np.searchsorted(tsn, np.datetime64(CUT), side="right")) - 1
TRF = tmp / "TXF1_1min_to_20260630.txt"
TRF.write_bytes(b"".join(RAW.read_bytes().splitlines(keepends=True)[:lastk + 2]))
LAST_TR = pd.Timestamp(tsn[lastk])
check("截斷資料：只到 2026-06-30、和原始檔前段逐位元組相同", RAW.read_bytes().startswith(TRF.read_bytes()), str(LAST_TR))
D2, S2, _ = load(TRF)
TR2, _ = run(D2, S2, settle)
cols = ["kind", "side", "entry_time", "entry", "exit_time", "exit", "reason", "gross_pts", "net_pts"]
a = TR[TR.exit_time < LAST_TR][cols].reset_index(drop=True).astype(str)
b = TR2[TR2.exit_time < LAST_TR][cols].reset_index(drop=True).astype(str)
check("截到 2026-06-30 重跑，之前出場的交易逐筆相同", a.equals(b), f"{len(a)} 組")
shutil.rmtree(tmp)


# ---- 描述表 ----
def stats(t, col="net_pts"):
    s = t[col].astype(float)
    eq = np.concatenate([[0.0], s.cumsum().to_numpy()])
    n = len(t)
    return dict(n=n, win=100 * float((s > 0).mean()) if n else math.nan, net=float(s.sum()),
                pf=float(s[s > 0].sum() / -s[s < 0].sum()) if (s < 0).any() else (math.inf if n else math.nan),
                mdd=float((np.maximum.accumulate(eq) - eq).max()), worst=float(s.min()) if n else math.nan,
                g_per=float(t.gross_pts.mean()) if n else math.nan, c_per=float((t.gross_pts - s).mean()) if n else math.nan,
                net3=float(t.net3_pts.sum()) if "net3_pts" in t else math.nan)


def f0(x):
    return "—" if isinstance(x, float) and math.isnan(x) else f"{x:,.0f}".replace("-", "−")


def f1(x):
    return "—" if isinstance(x, float) and math.isnan(x) else f"{x:,.1f}".replace("-", "−")


def f2(x):
    return "—" if isinstance(x, float) and math.isnan(x) else ("∞" if math.isinf(x) else f"{x:.2f}")


def pct(new, old):
    return "—" if old == 0 else f"（{(new - old) / abs(old) * 100:+.1f}%）".replace("-", "−")


B = pd.read_csv(BASE_T, encoding="utf-8-sig", parse_dates=["entry_time"])
EXP = {"E1 夜盤（主實驗）": TR[TR.kind == "night"].reset_index(drop=True), "E2 日盤（對照）": TR[TR.kind == "day"].reset_index(drop=True)}
PER = {"2025–2026": lambda t: t[t.entry_time >= P25], "2018–2024（參考）": lambda t: t[t.entry_time < P25]}
yrs = {"2025–2026": (pd.Timestamp("2026-12-05 05:00") - P25).days / 365.25}
md = ["# 15 分 K 雜訊帶突破 第一輪｜描述表（程式產生，勿手改；2026-12-05）", "",
      "- 程式：`scripts/research/rebound_20261127/n15_noise_round1.py`。Python 推論，不是 MC 證據。",
      "- 設計：`L7_TF15_PROFIT_RESEARCH_20261205.md` 第 7、11 節（跑前寫死）；文獻預設、不調參數。",
      "- 口徑：2 口；淨點＝每口每邊 5 點；「3 點成本淨點」另列；點數。", ""]
rows = []
for pname, cut in PER.items():
    bb = stats(cut(B))
    md += [f"## {pname}", "",
           "| 實驗 | 方向 | 組數 | 勝率 | 淨點 | 和 v0.0.12 比 | 獲利因子 | 平倉 MDD | 最大單筆虧損 | 每組毛利 | 每組成本 | 3 點成本淨點 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|",
           f"| v0.0.12（60 分） | 多 | {bb['n']} | {f1(bb['win'])}% | {f0(bb['net'])} | — | {f2(bb['pf'])} | {f0(bb['mdd'])} | {f0(bb['worst'])} | {f1(bb['g_per'])} | {f1(bb['c_per'])} | — |"]
    for en, t in EXP.items():
        for side in ("全部", "多", "空"):
            u = cut(t) if side == "全部" else cut(t[t.side == side])
            sv = stats(u)
            rows.append(dict(period=pname, exp=en, side=side, **sv))
            md.append(f"| {en} | {side} | {sv['n']} | {f1(sv['win'])}% | {f0(sv['net'])} | {pct(sv['net'], bb['net'])} | {f2(sv['pf'])} | "
                      f"{f0(sv['mdd'])} | {f0(sv['worst'])} | {f1(sv['g_per'])} | {f1(sv['c_per'])} | {f0(sv['net3'])} |")
    md.append("")
SM = pd.DataFrame(rows)
e1 = SM[(SM.period == "2025–2026") & (SM.exp.str.startswith("E1")) & (SM.side == "全部")].iloc[0]
passed = e1.g_per >= 40 and e1.net > 0
md += [f"- 判讀線（第 7 節）：E1 2025–26 每組毛利 {f1(e1.g_per)} 點（要 ≥ 40）、淨點 {f0(e1.net)}（要 > 0）→ **{'過' if passed else '沒過'}**。",
       f"- E1 2025–26 每年約 {e1.n / yrs['2025–2026']:.0f} 組；其中一晚第一筆的組數 {int(PER['2025–2026'](EXP['E1 夜盤（主實驗）']).first_in_sess.sum())}。", ""]
md += ["## 逐年淨點（5 點成本）", "", "| 年 | v0.0.12 | E1 夜盤 | E1 多 | E1 空 | E2 日盤 |", "|---|---|---|---|---|---|"]
for y in range(2018, 2027):
    e1t, e2t = EXP["E1 夜盤（主實驗）"], EXP["E2 日盤（對照）"]
    cells = [B[B.entry_time.dt.year == y].net_pts.sum(), e1t[e1t.entry_time.dt.year == y].net_pts.sum(),
             e1t[(e1t.entry_time.dt.year == y) & (e1t.side == "多")].net_pts.sum(),
             e1t[(e1t.entry_time.dt.year == y) & (e1t.side == "空")].net_pts.sum(), e2t[e2t.entry_time.dt.year == y].net_pts.sum()]
    md.append(f"| {y} | " + " | ".join(f0(float(c)) for c in cells) + " |")
md += ["", "## 出場方式（全期筆數）", "", "| 實驗 | " + " | ".join(sorted(TR.reason.unique())) + " |", "|---|" + "---|" * TR.reason.nunique()]
for en, t in EXP.items():
    vc = t.reason.value_counts()
    md.append(f"| {en} | " + " | ".join(str(int(vc.get(x, 0))) for x in sorted(TR.reason.unique())) + " |")
# 月損益相關（2020–2026）
mi = pd.period_range("2020-01", "2026-12", freq="M")
mb = B.groupby(B.entry_time.dt.to_period("M")).net_pts.sum().reindex(mi, fill_value=0)
md += ["", "## 月損益和 v0.0.12 的相關（2020/1–2026/12，沒交易的月份算 0）", ""]
for en, t in EXP.items():
    mt = t.groupby(t.entry_time.dt.to_period("M")).net_pts.sum().reindex(mi, fill_value=0)
    md.append(f"- {en}：{np.corrcoef(mb, mt)[0, 1]:.2f}")
TR[TR.kind == "night"].to_csv(OUT / "trades_E1.csv", index=False, encoding="utf-8-sig")
TR[TR.kind == "day"].to_csv(OUT / "trades_E2.csv", index=False, encoding="utf-8-sig")
SM.to_csv(OUT / "summary.csv", index=False, encoding="utf-8-sig")
for p, h in SHA.items():
    check(f"結束：{p.name} 雜湊", sha(p) == h, h[:8])
md.insert(4, f"- 檢查 {len(OK)} 項全過（清倉、成交價、判斷時點、上下緣獨立重算、截斷重跑、雜湊）。試驗數 1,747 → 1,749。")
(DOC / "L7_TF15_ROUND1_DATA_20261205.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("\n".join(md))
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"N15_ROUND1 完成：檢查 {len(OK)} 項全過")
