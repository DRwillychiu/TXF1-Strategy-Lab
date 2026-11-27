"""兩個帳戶的合併回撤，兩種算法（Willy 11/22「兩種算法都要有」）。推論；單支數字對 MC 報表「最大策略虧損」核對。

口徑：微台、每支 2 口（＝ MC 大台 2 口 ÷20，含 MC 滑價每口每邊 1,000 → 微台 50；不扣期交稅、手續費）。
帳戶資金 150,000，上限 20% ＝ 30,000。

算法 A：從最高點算（含持倉）
  - 每根 1 分 K：持倉用最不利價格（多單用低點、空單用高點）算未實現，扣進場滑價；
    最高點用最有利價格（多單高點、空單低點）。同一帳戶的策略方向相同，所以同一根 K 的最不利價格一致。
  - 已實現用 MC 報表每筆獲利 ÷20。
  - 另列「只算平倉」對照。
算法 B：從起始資金算（含持倉）
  - 每個交易日開盤當作一次「開戶」，起點權益用前一根收盤盯市；
    之後 N 個交易日內，權益最低點比起點少多少。N ＝ 30、60。
  - 交易日：夜盤 15:00 起算下一個交易日。
  - 另列「從共同期間第一天開戶，一路到最後」的最低點。

Usage:
  python -I -X utf8 scripts/research/account_dd_20261122/account_dd.py <TXF1 1 分 K.txt> <out.md>
"""
import bisect
import datetime as dt
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/research/s16_v1260_port"))
from extract_mc_trades import load, fix, trades  # noqa: E402

OPS = ROOT / "docs/ops"
REPORTS = {  # 單支 MC 報表（Willy 11/21–11/22 匯出）
    "L1": OPS / "L1_mc_check_20261122/MC_L1_v1.1.0_report_20261122.xls",
    "L3": OPS / "L3_v110_check_20261122/MC_L3_v110_20261122.xls",
    "L5": OPS / "L5_v110_mc_20261122/MC_L5_v110_20261122.xlsx",
    "L2": OPS / "L2_v512_mccheck_20261122/MC_L2_TrendShort_v1.1.0_20261122.xlsx",
    "L4": OPS / "L4_v110_mc_check_20261122/MC_L4_v1.1.0_20261122.xls",
    "L6": OPS / "account_dd_20261122/MC_L6_v1.0.0_20261122.xls",
    "S3_S": OPS / "S3S_rerun_20261120/MC_S3S_scan1_55_20261121.xls",
}
PORTFOLIO = OPS / "portfolio_20261120/MC_portfolio_report_20261120.xls"
BAR_MIN = {"L1": 45, "L3": 15, "L5": 15, "L2": 60, "L4": 15, "L6": 5, "S3_S": 1}  # Data1 週期（docs/LIVE_VERSIONS.md）
PF_SIG = {"L1": "TL_", "L5": "BL_"}  # 單支報表期間太短，全歷史用投組報表補（IOG 關的行為，推論）
SCALE = 20
SLIP = 50  # 微台每口每邊
OOS = dt.datetime(2026, 10, 5, 8, 0)  # Willy 11/22：「樣本外採用10/5/26開始」
CAP = 150_000
LIMIT = 0.20


def parse_dt(s):
    return dt.datetime.strptime(s, "%Y-%m-%d %H:%M")


def single(name):
    wb = load(str(REPORTS[name]))
    out = []
    for t in trades(wb):
        side = 1 if "Long" in str(t.get("entry_label", "")) or name in ("L1", "L3", "L5") else -1
        out.append(dict(e=parse_dt(t["entry_dt"]), x=parse_dt(t["exit_dt"]), ep=float(t["entry_px"]),
                        xp=float(t["exit_px"]), q=float(t["qty"]), sign=side, net=float(t["net_ntd"]) / SCALE,
                        D=BAR_MIN[name]))
    mc = None
    for r in wb.worksheets[0].iter_rows(values_only=True):
        if r and fix(r[0]) == "最大策略虧損":
            mc = float(r[1]) / SCALE
            break
    return out, mc


def portfolio(prefix, sign):
    wb = load(str(PORTFOLIO))
    out, cur = [], None
    for r in list(wb["交易明細"].iter_rows(values_only=True))[3:]:
        r = [fix(v) for v in r]
        if r[1] == "TXF1":
            cur = None
            if r[4] and str(r[4]).startswith(prefix) and "進入" in str(r[3]):
                cur = dict(e=dt.datetime.combine(r[5].date(), r[6]), ep=float(r[7]), q=float(r[8]))
        elif cur is not None and r[3] and "離開" in str(r[3]):
            x = dt.datetime.combine(r[5].date(), r[6])
            xp = float(r[7])
            net = ((xp - cur["ep"]) * sign * 10 - 2 * SLIP) * cur["q"]
            out.append(dict(e=cur["e"], x=x, ep=cur["ep"], xp=xp, q=cur["q"], sign=sign, net=net,
                            D=BAR_MIN["L1" if prefix == "TL_" else "L5"]))
            cur = None
    return out


def load_1m(path, t0):
    ts, H, L, C = [], [], [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        next(f)
        for ln in f:
            p = ln.split(",")
            y, m, d = map(int, p[0].split("/"))
            if y < t0.year:
                continue
            ts.append(dt.datetime(y, m, d, int(p[1][:2]), int(p[1][3:5])))
            H.append(float(p[3])); L.append(float(p[4])); C.append(float(p[5]))
    return ts, np.array(H), np.array(L), np.array(C)


class Bars:
    def __init__(self, path, t0):
        self.ts, self.H, self.L, self.C = load_1m(path, t0)
        self.n = len(self.ts)
        day = [(t + dt.timedelta(hours=9)).date() for t in self.ts]
        self.day_start = [0] + [i for i in range(1, self.n) if day[i] != day[i - 1]]

    def fill_idx(self, stamp, px, bar_min, lo_i=0):
        """MC 時間戳是該根 K 棒的結束時間。在 (stamp − bar_min, stamp] 內找第一根價格碰到成交價的 1 分 K。"""
        a = max(bisect.bisect_right(self.ts, stamp - dt.timedelta(minutes=bar_min)), lo_i)
        b = bisect.bisect_right(self.ts, stamp)
        for i in range(a, b):
            if self.L[i] <= px <= self.H[i]:
                return i
        return max(b - 1, a)

    def curves(self, tr, q_mult=1.0):
        """回傳 (最不利, 最有利, 收盤) 三條含持倉權益，與平倉權益。"""
        n = self.n
        rel = np.zeros(n)
        lo = np.zeros(n); hi = np.zeros(n); cl = np.zeros(n)
        for t in tr:
            a = self.fill_idx(t["e"], t["ep"], t["D"])
            z = self.fill_idx(t["x"], t["xp"], t["D"], a)
            q = t["q"] * q_mult
            if z < n:
                rel[z] += t["net"] * q_mult
            if a < z:
                adv = self.L[a:z] if t["sign"] > 0 else self.H[a:z]
                fav = self.H[a:z] if t["sign"] > 0 else self.L[a:z]
                lo[a:z] += (adv - t["ep"]) * t["sign"] * 10 * q - SLIP * q
                hi[a:z] += (fav - t["ep"]) * t["sign"] * 10 * q - SLIP * q
                cl[a:z] += (self.C[a:z] - t["ep"]) * t["sign"] * 10 * q - SLIP * q
        r = np.cumsum(rel)
        return r + lo, r + hi, r + cl, r


def mdd_peak(lo, hi, i0=0, i1=None):
    lo = lo[i0:i1]; hi = hi[i0:i1]
    pk = np.maximum.accumulate(np.maximum(hi, 0.0))
    dd = lo - pk
    j = int(np.argmin(dd))
    return float(dd[j]), i0 + j


def mdd_closed(r, i0=0, i1=None):
    r = r[i0:i1]
    pk = np.maximum.accumulate(np.maximum(r, 0.0))
    return float(np.min(r - pk))


def from_start(bars, lo, cl, i0, i1, ndays):
    starts = [s for s in bars.day_start if i0 <= s < i1]
    sd = np.array(starts)
    worst, at = 0.0, None
    vals = []
    # 用每段 N 個交易日的區間最小值
    for k, s in enumerate(starts):
        e = starts[k + ndays] if k + ndays < len(starts) else i1  # 最後不足 N 日的起點也算（到資料結束）
        base = cl[s - 1] if s > 0 else 0.0
        m = float(lo[s:e].min()) - base
        vals.append(m)
        if m < worst:
            worst, at = m, s
    vals = np.array(vals)
    return worst, at, vals


def fmt(v):
    return f"{v:,.0f}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    min_path, out_md = sys.argv[1], sys.argv[2]
    S, MC = {}, {}
    for k in REPORTS:
        S[k], MC[k] = single(k)
    P = {k: portfolio(PF_SIG[k], 1) for k in PF_SIG}
    bars = Bars(min_path, dt.datetime(2017, 1, 1))
    ts = bars.ts
    end_i = bars.n
    L = []
    L.append("# 兩個帳戶的合併回撤（兩種算法，2026-11-22）")
    L.append("")
    L.append("> Willy 11/22：「兩種算法都要有」。推論（Python 用 MC 逐筆＋1 分 K 盯市）；單支數字先對 MC 報表核對。")
    L.append("> 口徑：微台、每支 2 口（MC 大台 2 口 ÷20，含 MC 滑價，不扣期交稅、手續費）。帳戶 150,000，上限 20% ＝ 30,000。")
    L.append(f"> 指令：`python -I -X utf8 scripts/research/account_dd_20261122/account_dd.py \"<TXF1 1 分鐘.txt>\" {out_md}`")
    L.append(f"> 1 分 K：{ts[0]:%Y-%m-%d} ～ {ts[-1]:%Y-%m-%d %H:%M}")
    L.append("")

    # ---- 核對：單支 vs MC
    L.append("## 一、核對：單支含持倉最大虧損 vs MC 報表")
    L.append("")
    L.append("| 策略 | 報表期間 | 筆數 | Python 算 | MC 報表 ÷20 | 差 |")
    L.append("|---|---|---|---|---|---|")
    check = {}
    for k in REPORTS:
        lo, hi, cl, r = bars.curves(S[k])
        i0 = bisect.bisect_left(ts, min(t["e"] for t in S[k]))
        m, j = mdd_peak(lo, hi, i0)
        check[k] = (m, MC[k])
        L.append(f"| {k} | {S[k][0]['e']:%Y-%m-%d} ～ {S[k][-1]['x']:%Y-%m-%d} | {len(S[k])} | {fmt(m)}（{ts[j]:%Y-%m-%d}） | {fmt(MC[k])} | {(m / MC[k] - 1) * 100:+.1f}% |")
    L.append("")
    # 投組補的 L1／L5 對單支重疊期
    L.append("- 投組報表補的 L1、L5（全歷史用）：和單支報表重疊期間的淨利比對")
    for k in PF_SIG:
        s0 = S[k][0]["e"]; s1 = S[k][-1]["x"]
        pn = sum(t["net"] for t in P[k] if s0 <= t["e"] and t["x"] <= s1)
        sn = sum(t["net"] for t in S[k])
        qs = sorted(set(t["q"] for t in P[k]))
        L.append(f"  - {k}：投組 {len(P[k])} 筆（{P[k][0]['e']:%Y-%m-%d} 起，口數 {qs}），重疊期淨利 投組 {fmt(pn)}／單支 {fmt(sn)}")
    L.append("")

    def block(title, members, t_start):
        i0 = bisect.bisect_left(ts, t_start)
        icut = bisect.bisect_left(ts, OOS)
        rows, split = [], []
        for label, parts in members:
            lo = np.zeros(bars.n); hi = np.zeros(bars.n); cl = np.zeros(bars.n); r = np.zeros(bars.n)
            for src, k, mult in parts:
                tr = [t for t in src[k] if t["e"] >= t_start]
                a, b, c, d = bars.curves(tr, mult)
                lo += a; hi += b; cl += c; r += d
            mA, jA = mdd_peak(lo, hi, i0)
            mC = mdd_closed(r, i0)
            w30, a30, v30 = from_start(bars, lo, cl, i0, end_i, 30)
            w60, a60, v60 = from_start(bars, lo, cl, i0, end_i, 60)
            full = float(lo[i0:].min())
            rows.append((label, mA, jA, mC, w30, a30, v30, w60, a60, v60, full))
            # 調參期 vs 樣本外（Willy 11/22：樣本外 2026-10-05 起）
            ntr = sum(1 for src, k, mult in parts for t in src[k] if t["e"] >= OOS)
            sp = []
            for s0, s1 in ((i0, icut), (icut, end_i)):
                base = cl[s0 - 1] if s0 > i0 else 0.0
                a_, j_ = mdd_peak(lo - base, hi - base, s0, s1)
                c_ = mdd_closed(r - (r[s0 - 1] if s0 > i0 else 0.0), s0, s1)
                b30, _, _ = from_start(bars, lo, cl, s0, s1, 30)
                net = cl[s1 - 1] - base
                days = sum(1 for d in bars.day_start if s0 <= d < s1)
                sp.append((a_, j_, c_, b30, net, days))
            split.append((label, sp, ntr))
        L.append(f"## {title}")
        L.append("")
        L.append(f"共同期間：{ts[i0]:%Y-%m-%d} ～ {ts[-1]:%Y-%m-%d}")
        L.append("")
        L.append("| 組合 | A 從最高點（含持倉） | 占 15 萬 | A 只算平倉 | B 30 交易日最差 | B 60 交易日最差 | B 從期初一路 | 20% 需要的資金（A） |")
        L.append("|---|---|---|---|---|---|---|---|")
        for label, mA, jA, mC, w30, a30, v30, w60, a60, v60, full in rows:
            L.append(f"| {label} | {fmt(mA)}（{ts[jA]:%Y-%m-%d}） | {-mA / CAP * 100:.1f}% | {fmt(mC)} | {fmt(w30)}（起 {ts[a30]:%Y-%m-%d}）{-w30 / CAP * 100:.1f}% | {fmt(w60)}（起 {ts[a60]:%Y-%m-%d}）{-w60 / CAP * 100:.1f}% | {fmt(min(full, 0))} | {fmt(-mA / LIMIT)} |")
        L.append("")
        L.append("B 的分布（每個交易日開戶一次）：")
        L.append("")
        L.append("| 組合 | 30 日內虧損 >15%（22,500）的起點比例 | 30 日內 >20%（30,000） | 60 日內 >15% | 60 日內 >20% |")
        L.append("|---|---|---|---|---|")
        for label, mA, jA, mC, w30, a30, v30, w60, a60, v60, full in rows:
            f = lambda v, x: f"{(v < -x).mean() * 100:.1f}%"
            L.append(f"| {label} | {f(v30, 22500)} | {f(v30, 30000)} | {f(v60, 22500)} | {f(v60, 30000)} |")
        L.append("")
        L.append(f"調參期 vs 樣本外（{OOS:%Y-%m-%d} 起；B 只用該段內開戶、算到該段結束）：")
        L.append("")
        L.append("| 組合 | 段 | 交易日 | 淨利 | A 從最高點（含持倉） | A 只算平倉 | B 30 日最差 |")
        L.append("|---|---|---|---|---|---|---|")
        for label, sp, ntr in split:
            for name, (a_, j_, c_, b30, net, days) in zip(("調參期", f"樣本外（{ntr} 筆）"), sp):
                L.append(f"| {label} | {name} | {days} | {fmt(net)} | {fmt(a_)}（{ts[j_]:%Y-%m-%d}）{-a_ / CAP * 100:.1f}% | {fmt(c_)} | {fmt(b30)}（{-b30 / CAP * 100:.1f}%） |")
        L.append("")
        return rows

    # 多方帳戶
    block("二、多方帳戶（L1＋L3＋L5）：只用單支報表（2025-08-18 起，15 個月）", [
        ("L1", [(S, "L1", 1)]), ("L3", [(S, "L3", 1)]), ("L5", [(S, "L5", 1)]),
        ("L1＋L3＋L5", [(S, "L1", 1), (S, "L3", 1), (S, "L5", 1)]),
    ], dt.datetime(2025, 8, 18))
    block("三、多方帳戶（L1＋L3＋L5）：全歷史（L1、L5 用 11/20 投組報表，2020-12-21 起）", [
        ("L1（投組）", [(P, "L1", 1)]), ("L3", [(S, "L3", 1)]), ("L5（投組）", [(P, "L5", 1)]),
        ("L1＋L3", [(P, "L1", 1), (S, "L3", 1)]),
        ("L1＋L3＋L5", [(P, "L1", 1), (S, "L3", 1), (P, "L5", 1)]),
    ], dt.datetime(2020, 12, 21))
    # 空方帳戶
    block("四、空方帳戶（L2＋L4＋L6，加或不加 S3_S）：2020-02-26 起（L6 第一筆）", [
        ("L2", [(S, "L2", 1)]), ("L4", [(S, "L4", 1)]), ("L6", [(S, "L6", 1)]), ("S3_S", [(S, "S3_S", 1)]),
        ("L2＋L4＋L6（現在）", [(S, "L2", 1), (S, "L4", 1), (S, "L6", 1)]),
        ("＋S3_S 1 口", [(S, "L2", 1), (S, "L4", 1), (S, "L6", 1), (S, "S3_S", 0.5)]),
        ("＋S3_S 2 口", [(S, "L2", 1), (S, "L4", 1), (S, "L6", 1), (S, "S3_S", 1)]),
    ], dt.datetime(2020, 2, 26))

    Path(out_md).parent.mkdir(parents=True, exist_ok=True)
    Path(out_md).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
