"""S3_S 逐筆細部拆解（用 TXF1 1 分 K 還原每筆交易的過程）。推論，非 MC 實證。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_deep_dive.py <TXF1 1 分鐘.txt> <S3_S MC 報表.xls> <六支投組報表.xls> <out.md>

做的事：
1. 從 1 分 K 組 60 分 K（日盤 08:45–13:45、夜盤 15:00–05:00，每 60 分一根），算 ATR14（簡單平均真實波幅，同 MC AvgTrueRange）。
   用停利筆核對：停利價 = 進場價 − 2×ATR → 反推 ATR，和自算的比。
2. 每筆：進場時 ATR、停損距離（3.25 ATR）與停利距離（2 ATR）換成點數與元（微台 2 口，每點 20 元）、
   持有中最大浮盈／浮虧、出場後 1 天與 3 天的走勢。
3. 大環境：日 K（日盤 13:45 收盤）15 日／40 日均線比；60 日漲跌；進場前 20 日漲跌與波動。
4. 和 L2、L4、L6 比：進場當下波動的位階、同一天其他空方是否也在場。
"""
import bisect
import collections
import datetime as dt
import shutil
import statistics as st
import sys
import tempfile
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402

PPT = 20  # 微台 2 口，每點 20 元


def load_1m(path, y0=2018):
    ts, H, Lw, C = [], [], [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        next(f)
        for ln in f:
            p = ln.split(",")
            y, m, d = map(int, p[0].split("/"))
            if y < y0:
                continue
            hh, mm = int(p[1][:2]), int(p[1][3:5])
            ts.append(dt.datetime(y, m, d, hh, mm)); H.append(float(p[3])); Lw.append(float(p[4])); C.append(float(p[5]))
    return ts, H, Lw, C


def bucket_end(t):
    """1 分 K（以收盤時間標記）所屬 60 分 K 的結束時間。"""
    m = t.hour * 60 + t.minute
    if 8 * 60 + 46 <= m <= 13 * 60 + 45:            # 日盤 08:46..13:45 → 09:45,10:45,...,13:45
        k = (m - (8 * 60 + 46)) // 60
        e = 8 * 60 + 45 + 60 * (k + 1)
        return dt.datetime(t.year, t.month, t.day, e // 60, e % 60)
    # 夜盤 15:01..05:00 → 16:00,...,05:00（跨日）
    base = dt.datetime(t.year, t.month, t.day, 15, 0)
    if m < 15 * 60:
        base -= dt.timedelta(days=1)
    k = int(((t - base).total_seconds() / 60 - 1) // 60)
    return base + dt.timedelta(minutes=60 * (k + 1))


def build_60m(ts, H, Lw, C):
    bars = collections.OrderedDict()
    for t, h, l, c in zip(ts, H, Lw, C):
        e = bucket_end(t)
        if e in bars:
            b = bars[e]; b[0] = max(b[0], h); b[1] = min(b[1], l); b[2] = c
        else:
            bars[e] = [h, l, c]
    ends = list(bars)
    atr, trs, prev = [], [], None
    for e in ends:
        h, l, c = bars[e]
        tr = h - l if prev is None else max(h, prev) - min(l, prev)
        trs.append(tr); prev = c
        atr.append(st.mean(trs[-14:]) if len(trs) >= 14 else None)
    return ends, atr


def daily_closes(ts, C):
    d = {}
    for t, c in zip(ts, C):
        if t.hour * 60 + t.minute <= 13 * 60 + 45 and t.hour >= 8:
            d[t.date()] = c
    days = sorted(d)
    return days, [d[x] for x in days]


def short_trades_from_portfolio(path):
    tmp = tempfile.mkdtemp()
    wb = openpyxl.load_workbook(shutil.copy(path, tmp + "/r.xlsx"), read_only=True, data_only=True)
    SIG = {"CR": "L2", "TS": "L2", "CS": "L4", "SE": "L6"}
    out, cur = [], None
    for r in list(wb["交易明細"].iter_rows(values_only=True))[3:]:
        if r[1] == "TXF1":
            k = SIG.get(r[4][:2])
            cur = (k, dt.datetime.combine(r[5].date(), r[6])) if k else None
        elif r[3] and "離開" in str(r[3]) and cur:
            out.append((cur[0], cur[1], dt.datetime.combine(r[5].date(), r[6]))); cur = None
    # 分批出場同一進場只算一次
    return sorted(set(out))


def pct_rank(hist, x):
    return sum(1 for v in hist if v < x) / len(hist) * 100 if hist else None


def main():
    f1, rep, pf, out = sys.argv[1:5]
    ts, H, Lw, C = load_1m(f1)
    ends, atr = build_60m(ts, H, Lw, C)
    days, dc = daily_closes(ts, C)
    T = trades(load(rep))
    others = short_trades_from_portfolio(pf)

    def atr_at(t):  # 最後一根「已收完」的 60 分 K 的 ATR
        i = bisect.bisect_right(ends, t) - 1
        while i >= 0 and atr[i] is None:
            i -= 1
        return atr[i] if i >= 0 else None

    def atr_pct_rank(t, look=250 * 19):  # 進場 ATR/價格 在過去約一年 60 分 K 裡的位階
        i = bisect.bisect_right(ends, t) - 1
        j = max(14, i - look)
        cur = atr[i] / C[bisect.bisect_right(ts, ends[i]) - 1]
        hist = [atr[k] / C[bisect.bisect_right(ts, ends[k]) - 1] for k in range(j, i, 7)]
        return pct_rank(hist, cur)

    def window(t0, t1):
        a, b = bisect.bisect_right(ts, t0), bisect.bisect_right(ts, t1)
        return a, b

    rows, chk = [], []
    for t in T:
        e = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M"); x = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M")
        ep, xp = t["entry_px"], t["exit_px"]
        a_e = atr_at(e)
        if t["exit_label"] == "SX_VS_TP":
            chk.append(((ep - xp) / 2, atr_at(x)))
        a, b = window(e, x)
        mfe = ep - min(Lw[a:b]) if b > a else 0.0
        mae = max(H[a:b]) - ep if b > a else 0.0
        a1, b1 = window(x, x + dt.timedelta(days=1)); a3, b3 = window(x, x + dt.timedelta(days=3))
        post1_low = min(Lw[a1:b1]) if b1 > a1 else xp; post1_high = max(H[a1:b1]) if b1 > a1 else xp
        post3_low = min(Lw[a3:b3]) if b3 > a3 else xp
        di = bisect.bisect_left(days, e.date() if e.hour >= 8 and e.hour * 60 + e.minute <= 13 * 60 + 45 else
                                (e.date() + dt.timedelta(days=1) if e.hour >= 15 else e.date()))
        prev = dc[:di]
        ratio = st.mean(prev[-15:]) / st.mean(prev[-40:]) if len(prev) >= 60 else None
        r60 = prev[-1] / prev[-61] - 1 if len(prev) >= 61 else None
        r20 = prev[-1] / prev[-21] - 1 if len(prev) >= 21 else None
        rows.append(dict(e=e, x=x, ep=ep, xp=xp, lab=t["exit_label"], net=t["net_ntd"] / 20, pts=ep - xp, atr=a_e,
                         sl=3.25 * a_e, tp=2 * a_e, mfe=mfe, mae=mae, left1=xp - post1_low, adv1=post1_high - xp,
                         left3=xp - post3_low, ratio=ratio, r60=r60, r20=r20, vrank=atr_pct_rank(e),
                         tp_after=(post1_low <= ep - 2 * a_e), sl_after=(post1_high >= ep + 3.25 * a_e)))

    L = ["# S3_S 逐筆細部拆解（1 分 K 還原，推論）", "",
         f"- 交易：{len(rows)} 筆（MC 現行版報表）；價格資料：TXF1 1 分 K；金額＝微台 2 口（每點 20 元）", ""]
    d = [abs(a - b) for a, b in chk if b]
    L += ["## 0. ATR 還原核對（停利筆：停利價 = 進場 − 2×ATR）",
          f"- {len(d)} 筆停利，反推 ATR 和自算 ATR 差距：中位 {st.median(d):.1f} 點、90% 在 {sorted(d)[int(len(d) * .9) - 1]:.1f} 點內"
          f"（ATR 中位 {st.median(r['atr'] for r in rows):.0f} 點）", ""]

    # 1. 停損停利距離
    L += ["## 1. 停損、停利距離隨波動放大（每筆進場時）", "| 年 | 筆數 | ATR 中位（點） | 停利距離 | 停損距離 | 停損換成元（微台 2 口） | 停損佔指數 |", "|---|---|---|---|---|---|---|"]
    for y in sorted({r["e"].year for r in rows}):
        g = [r for r in rows if r["e"].year == y]
        L.append(f"| {y} | {len(g)} | {st.median(r['atr'] for r in g):.0f} | {st.median(r['tp'] for r in g):.0f} 點 | {st.median(r['sl'] for r in g):.0f} 點 | "
                 f"{st.median(r['sl'] for r in g) * PPT:,.0f} 元（最大 {max(r['sl'] for r in g) * PPT:,.0f}） | {st.median(r['sl'] / r['ep'] for r in g) * 100:.2f}% |")

    # 2. 出場方式的事後檢查
    def blk(name, g):
        return (f"| {name} | {len(g)} | {st.mean(r['pts'] for r in g):.0f} | {st.mean(r['mfe'] for r in g):.0f} | {st.mean(r['mae'] for r in g):.0f} | "
                f"{st.median(r['left1'] for r in g):.0f} | {st.median(r['left3'] for r in g):.0f} |")
    tp = [r for r in rows if r["lab"] == "SX_VS_TP"]; m1 = [r for r in rows if r["lab"] == "SX_VS_1M_Exit"]
    L += ["", "## 2. 出場之後發生什麼（點，空單往下為正）",
          "| 出場方式 | 筆數 | 每筆實拿 | 持有中最大浮盈 | 持有中最大浮虧 | 出場後 1 天再往下（中位） | 出場後 3 天再往下（中位） |", "|---|---|---|---|---|---|---|",
          blk("停利（2 ATR）", tp), blk("1 分鐘警報", m1), blk("全部", rows)]
    big = [r for r in tp if r["left1"] >= r["tp"]]
    L += ["", f"- 停利後 1 天內又再跌超過 1 倍停利距離（等於少賺一倍以上）：{len(big)} / {len(tp)} 筆",
          f"- 停利筆若改抱到隔天最低點，平均多賺 {st.mean(r['left1'] for r in tp):.0f} 點（上限，不可能每次抓到最低）",
          f"- 1 分鐘警報出場後 1 天內：價格又跌到原停利價 {sum(r['tp_after'] for r in m1)} 筆（砍早了）；"
          f"漲到原停損價 {sum(r['sl_after'] for r in m1)} 筆（砍對了，否則虧更多）",
          f"- 1 分鐘警報出場平均虧 {-st.mean(r['pts'] for r in m1):.0f} 點；若都等到停損，平均要虧 {st.mean(r['sl'] for r in m1):.0f} 點"]
    # 3. 大環境
    def env(r):
        if r["ratio"] is None:
            return "資料不足"
        return "空頭（<0.98）" if r["ratio"] < 0.98 else ("強多頭（>1.05）" if r["ratio"] > 1.05 else "盤整／弱多（照規則不該進）")
    L += ["", "## 3. 進場時的大環境（日 K 15／40 日均線比，推論）", "| 大環境 | 筆數 | 淨利 | 勝率 | 每筆 |", "|---|---|---|---|---|"]
    for k in ("空頭（<0.98）", "強多頭（>1.05）", "盤整／弱多（照規則不該進）", "資料不足"):
        g = [r for r in rows if env(r) == k]
        if g:
            L.append(f"| {k} | {len(g)} | {sum(r['net'] for r in g):,.0f} | {sum(r['net'] > 0 for r in g) / len(g) * 100:.0f}% | {st.mean(r['net'] for r in g):,.0f} |")
    L += ["", "| 進場前 60 日漲跌 | 筆數 | 淨利 | 勝率 |", "|---|---|---|---|"]
    for lab, f in (("上漲超過 10%", lambda v: v > .10), ("上漲 0–10%", lambda v: 0 <= v <= .10), ("下跌 0–10%", lambda v: -.10 <= v < 0), ("下跌超過 10%", lambda v: v < -.10)):
        g = [r for r in rows if r["r60"] is not None and f(r["r60"])]
        if g:
            L.append(f"| {lab} | {len(g)} | {sum(r['net'] for r in g):,.0f} | {sum(r['net'] > 0 for r in g) / len(g) * 100:.0f}% |")
    # 4. 波動位階、緩跌 vs 急跌
    L += ["", "## 4. 進場當下的波動位階（60 分 ATR÷價格，在過去約一年裡排第幾%）", "| 波動位階 | 筆數 | 淨利 | 勝率 |", "|---|---|---|---|"]
    for lab, lo, hi in (("低（<33%）", 0, 33), ("中（33–67%）", 33, 67), ("高（>67%）", 67, 101)):
        g = [r for r in rows if r["vrank"] is not None and lo <= r["vrank"] < hi]
        if g:
            L.append(f"| {lab} | {len(g)} | {sum(r['net'] for r in g):,.0f} | {sum(r['net'] > 0 for r in g) / len(g) * 100:.0f}% |")
    win = [r for r in tp]
    hrs = [(r["x"] - r["e"]).total_seconds() / 3600 for r in win]
    L += ["", f"- 停利筆從進場到停利：中位 {st.median(hrs):.1f} 小時、平均跌 {st.mean(r['pts'] for r in win):.0f} 點 → 每小時約 {st.median([r['pts'] / max(h, 1 / 60) for r, h in zip(win, hrs)]):.0f} 點（急跌，不是緩跌）"]
    # 5. 和 L2/L4/L6 的關係
    ot = {}
    for k in ("L2", "L4", "L6"):
        ot[k] = [o for o in others if o[0] == k]
    def other_rank(k):
        v = [atr_pct_rank(o[1]) for o in ot[k] if o[1] > ends[300]]
        v = [x for x in v if x is not None]
        return st.median(v) if v else None
    L += ["", "## 5. 和 L2、L4、L6 的關係", "| 策略 | 進場時波動位階（中位） |", "|---|---|",
          f"| S3_S | {st.median(r['vrank'] for r in rows if r['vrank'] is not None):.0f}% |"]
    for k in ("L2", "L4", "L6"):
        L.append(f"| {k} | {other_rank(k):.0f}% |")
    same = 0
    alone_net = 0.0
    for r in rows:
        hit = any(o[1].date() == r["e"].date() or (o[1] <= r["e"] <= o[2]) for o in others)
        same += hit
        if not hit:
            alone_net += r["net"]
    L += ["", f"- S3_S 進場當天，L2／L4／L6 至少一支也進場或在場：{same} / {len(rows)} 筆；"
          f"其他三支都沒動的那 {len(rows) - same} 筆，淨利合計 {alone_net:,.0f}"]
    Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
    sys.stdout.buffer.write(("\n".join(L) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
