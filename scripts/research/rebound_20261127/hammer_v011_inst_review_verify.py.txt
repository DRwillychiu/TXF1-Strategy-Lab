"""Hammer_Long v0.0.11 機構審查｜主對話逐條核對（獨立重算，不引用審查程式的任何函式）
用途：審查報告 HAMMER_V011_INSTITUTIONAL_REVIEW_20261204.md 的關鍵數字，用自己寫的算法再算一次，逐條標「相符／不符」。
執行（在專案根目錄，約 30 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_inst_review_verify.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：VERIFY 完成：N 項核對，M 項相符
輸出：docs/research/rebound_20261127/inst_review/VERIFY_20261204.csv
"""
import math
import shutil
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
DATA = sys.argv[1]
WARM = pd.Timestamp("2020-01-30 16:01")
PX = 41596.0
N01 = NormalDist()
rows = []


def chk(item, reviewer, mine, ok):
    rows.append(dict(項目=item, 審查報告=reviewer, 主對話重算=mine, 結果="相符" if ok else "不符"))


# ---------- 1. 逐筆統計 ----------
T = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time", "exit_time"])
L = pd.read_csv(DOC / "hammer_v011/fix/final/exit_legs.csv", parse_dates=["entry_time", "time"])
yr = T.entry_time.dt.year
P = {"2018–2025": T[yr <= 2025], "2026": T[yr == 2026], "2020–2026": T[(yr >= 2020) & (T.entry_time != WARM)]}
assert len(P["2020–2026"]) == 72 and P["2020–2026"].net_pts.sum() == 9850, "基準不是 72 組／9,850 點"
rng = np.random.default_rng(11)


def tstats(s):
    s = s.to_numpy(float)
    n, m, sd = len(s), s.mean(), s.std(ddof=1)
    w = (s > 0).mean()
    z = 1.959963985
    den = 1 + z * z / n
    c = (w + z * z / (2 * n)) / den
    h = z * math.sqrt(w * (1 - w) / n + z * z / (4 * n * n)) / den
    bm = s[rng.integers(0, n, (20000, n))].mean(1)
    return dict(n=n, mean=m, t=m / (sd / math.sqrt(n)), lo=np.percentile(bm, 2.5), hi=np.percentile(bm, 97.5),
                win=100 * w, wlo=100 * (c - h), whi=100 * (c + h), pf=s[s > 0].sum() / -s[s < 0].sum(), sr=m / sd)


REV = {"2018–2025": (50, 13.5, 0.58, -30.8, 59.8, 54.0, 40.4, 67.0, 1.24),
       "2026": (28, 347.7, 2.25, 67.6, 660.3, 67.9, 49.3, 82.1, 3.45),
       "2020–2026": (72, 136.8, 2.12, 20.9, 270.1, 56.9, 45.4, 67.7, 2.45)}
ST = {}
for k, d in P.items():
    s = tstats(d.net_pts)
    ST[k] = s
    r = REV[k]
    ok = (s["n"] == r[0] and abs(s["mean"] - r[1]) < 0.06 and abs(s["t"] - r[2]) < 0.006 and abs(s["win"] - r[5]) < 0.06
          and abs(s["wlo"] - r[6]) < 0.06 and abs(s["whi"] - r[7]) < 0.06 and abs(s["pf"] - r[8]) < 0.006
          and abs(s["lo"] - r[3]) < 8 and abs(s["hi"] - r[4]) < 12)
    chk(f"逐筆統計 {k}", f"{r[0]} 組、平均 {r[1]}、t {r[2]}、bootstrap {r[3]}～{r[4]}、勝率 {r[5]}%（{r[6]}–{r[7]}）、PF {r[8]}",
        f"{s['n']} 組、平均 {s['mean']:.1f}、t {s['t']:.2f}、bootstrap {s['lo']:.1f}～{s['hi']:.1f}（亂數不同，允許小差）、"
        f"勝率 {s['win']:.1f}%（{s['wlo']:.1f}–{s['whi']:.1f}）、PF {s['pf']:.2f}", ok)

# ---------- 2. 集中度 ----------
s72 = P["2020–2026"].net_pts.sort_values(ascending=False).to_numpy(float)
rm = {k: s72[k:].sum() for k in (1, 3, 5)}
r5 = s72[5:]
t5 = r5.mean() / (r5.std(ddof=1) / math.sqrt(len(r5)))
chk("拿掉最好 1／3／5 組", "6,664／3,679／1,963 點；拿掉 5 組後 t 0.76",
    f"{rm[1]:,.0f}／{rm[3]:,.0f}／{rm[5]:,.0f} 點；t {t5:.2f}", (rm[1], rm[3], rm[5]) == (6664, 3679, 1963) and abs(t5 - 0.76) < 0.006)
m26 = P["2026"].groupby(P["2026"].entry_time.dt.month).net_pts.sum()
top3 = m26.loc[[3, 7, 11]]
others = m26.drop([3, 7, 11])
chk("2026 月份集中", "3 月 +3,017、7 月 +3,222、11 月 +3,616＝2026 獲利 101.2%；其他 5 個有交易的月份合計虧損",
    f"{top3.loc[3]:+,.0f}、{top3.loc[7]:+,.0f}、{top3.loc[11]:+,.0f}＝{100 * top3.sum() / m26.sum():.1f}%；其他 {len(others)} 個月合計 {others.sum():+,.0f}",
    tuple(top3) == (3017, 3222, 3616) and round(100 * top3.sum() / m26.sum(), 1) == 101.2 and len(others) == 5 and others.sum() < 0)
share = 100 * P["2026"].net_pts.sum() / 9850
pre = T[(yr >= 2020) & (yr <= 2025) & (T.entry_time != WARM)].net_pts.sum()
chk("2026 佔 2020–2026 獲利、2020–2025 合計", "98.8%；114 點", f"{share:.1f}%；{pre:,.0f} 點", round(share, 1) == 98.8 and pre == 114)

# ---------- 3. 1 分 K ----------
raw = pd.read_csv(DATA, skipinitialspace=True, header=0, usecols=range(6), names=["d", "t", "o", "h", "l", "c"])
ts = pd.to_datetime(raw.d + " " + raw.t.str[:8], format="%Y/%m/%d %H:%M:%S")
o, hi_, lo_, cl = (raw[c].to_numpy(float) for c in "ohlc")
chk("資料根數", "2,435,281 根", f"{len(raw):,} 根", len(raw) == 2435281)
idx = pd.Series(np.arange(len(ts)), index=ts)
in26 = (ts.dt.year == 2026).to_numpy()
i26 = np.flatnonzero(in26)
chg26 = 100 * (cl[i26[-1]] / o[i26[0]] - 1)
chk("2026 台指期漲幅", "+43.26%", f"{chg26:+.2f}%", round(chg26, 2) == 43.26)

# 跌破停損與最差浮動（2 口；出一半後剩 1 口）
breach, deep, worst_float, worst_slip = 0, 0.0, 0.0, 0.0
for tr in T.itertuples():
    a, b = idx[tr.entry_time], idx[tr.exit_time]
    if b <= a:
        continue
    lows = lo_[a:b]
    if lows.min() < tr.stop:
        breach += 1
        deep = max(deep, tr.stop - lows.min())
    legs = L[L.entry_time == tr.entry_time].sort_values("time")
    lots = np.full(b - a, 2.0)  # 每組進場 2 口
    for lg in legs.itertuples():
        k = idx[lg.time] - a
        lots[k:] -= lg.qty
    lots = np.clip(lots, 0, None)
    worst_float = min(worst_float, float((lots * (lows - tr.entry)).min()))
    worst_slip = min(worst_slip, float((lots * (lows - tr.entry - 5)).min()))  # 進場價含每口 5 點滑價
chk("持倉中盤中跌破停損價", "42／78 組；最深再跌 367 點", f"{breach}／{len(T)} 組；最深 {deep:.0f} 點", breach == 42 and round(deep) == 367)
chk("單組最差浮動（2 口）", "−1,408 點＝本金 14.08%",
    f"含進場滑價 {worst_slip:,.0f} 點＝本金 {100 * -worst_slip * 200 / 2e6:.2f}%（不含滑價 {worst_float:,.0f} 點）", round(worst_slip) == -1408)

# 60 分 K：日盤 :45 收、夜盤整點收
hm = ts.dt.hour * 100 + ts.dt.minute
day = ((hm >= 846) & (hm <= 1345)).to_numpy()
bucket = np.where(day, ((ts - pd.Timedelta(minutes=45)).dt.ceil("h") + pd.Timedelta(minutes=45)).to_numpy(), ts.dt.ceil("h").to_numpy())
g = pd.DataFrame({"b": bucket, "o": o, "l": lo_, "c": cl}).groupby("b", sort=True).agg(o=("o", "first"), l=("l", "min"), c=("c", "last"))
oc = 100 * (g.c / g.o - 1)
ol = 100 * (g.l / g.o - 1)
w1, w2 = oc.idxmin(), ol.idxmin()
pts1 = PX * -oc.min() / 100
chk("60 分 K 最大開到收跌幅", "4.07%（2024-08-05 09:45）→ 每口 1,691 點、大台 2 口＝本金 33.8%、微台 2 口／15 萬＝22.5%",
    f"{-oc.min():.2f}%（{w1:%Y-%m-%d %H:%M}）→ 每口 {pts1:,.0f} 點、本金 {100 * pts1 * 400 / 2e6:.1f}%、微台 {100 * pts1 * 20 / 150000:.1f}%",
    round(-oc.min(), 2) == 4.07 and f"{w1:%Y-%m-%d %H:%M}" == "2024-08-05 09:45" and round(100 * pts1 * 400 / 2e6, 1) == 33.8
    and round(100 * pts1 * 20 / 150000, 1) == 22.5)
chk("60 分 K 最大開到低跌幅", "6.11%（2021-05-12 11:45）＝本金 50.8%",
    f"{-ol.min():.2f}%（{w2:%Y-%m-%d %H:%M}）＝本金 {100 * PX * -ol.min() / 100 * 400 / 2e6:.1f}%",
    round(-ol.min(), 2) == 6.11 and f"{w2:%Y-%m-%d %H:%M}" == "2021-05-12 11:45")
lev_big, lev_micro = PX * 200 * 2 / 2e6, PX * 10 * 2 / 150000
chk("名目槓桿", "大台 2 口／200 萬 8.32 倍；微台 2 口／15 萬 5.55 倍", f"{lev_big:.2f} 倍；{lev_micro:.2f} 倍",
    round(lev_big, 2) == 8.32 and round(lev_micro, 2) == 5.55)

# 2026 在場時間與同曝險買進持有
t26 = P["2026"]
in_mkt = sum(idx[r.exit_time] - idx[r.entry_time] for r in t26.itertuples())
lot_min = 0.0
for r in t26.itertuples():
    for lg in L[L.entry_time == r.entry_time].itertuples():
        lot_min += lg.qty * (idx[lg.time] - idx[r.entry_time])
drift = (cl[i26[-1]] - o[i26[0]]) / len(i26)
gross26 = t26.gross_pts.sum()
chk("2026 在場時間、同曝險買進持有", "在場 2.22% 的分鐘；同曝險買進持有 406 點；策略毛利 10,256 點；每口每小時 75.83 vs 3.00",
    f"在場 {100 * in_mkt / len(i26):.2f}%；同曝險買進持有 {drift * lot_min:,.0f} 點；毛利 {gross26:,.0f} 點；每口每小時 {gross26 / (lot_min / 60):.2f} vs {drift * 60:.2f}",
    round(100 * in_mkt / len(i26), 2) == 2.22 and gross26 == 10256 and abs(drift * lot_min - 406) < 25)

# 隨機進場安慰劑（2026，任意分鐘、同盤內、同每口持有分鐘、同滑價）：獨立寫法
sess = np.cumsum(np.r_[1, (np.diff(ts.to_numpy()).astype("timedelta64[m]").astype(int) > 60)])
send = pd.Series(np.arange(len(ts))).groupby(sess).transform("max").to_numpy()
room = send - np.arange(len(ts))
null = np.zeros(5000)
for r in t26.itertuples():
    a = idx[r.entry_time]
    legs = [(lg.qty, idx[lg.time] - a) for lg in L[L.entry_time == r.entry_time].itertuples()]
    hmax = max(h for _, h in legs)
    pool = i26[room[i26] >= hmax]
    st = pool[rng.integers(0, len(pool), 5000)]
    pnl = sum(q * (o[st + h] - o[st]) for q, h in legs)
    null += pnl - (r.gross_pts - r.net_pts)
p_pl = (null >= t26.net_pts.sum()).mean()
chk("安慰劑 2026（任意分鐘）", "p＝0.0014；安慰劑平均 −370 點", f"p＝{p_pl:.4f}；安慰劑平均 {null.mean():,.0f} 點（獨立寫法）", p_pl < 0.01)

# ---------- 4. DSR（Bailey & López de Prado 2014） ----------
EG = 0.5772156649


def dsr(x, N, V):
    x = np.asarray(x, float)
    sd = x.std(ddof=1)
    sr = x.mean() / sd
    z = (x - x.mean()) / x.std(ddof=0)
    g3, g4 = (z ** 3).mean(), (z ** 4).mean()
    sr0 = math.sqrt(V) * ((1 - EG) * N01.inv_cdf(1 - 1 / N) + EG * N01.inv_cdf(1 - 1 / (N * math.e)))
    return N01.cdf((sr - sr0) * math.sqrt(len(x) - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr * sr))


pct = lambda d: d.net_pts / 2 / d.entry * 100  # 每口名目 %
d2526 = T[T.entry_time >= "2025-01-01"]
V = 0.008116  # 審查程式實測的試驗間 SR 變異（B6_dsr.csv），兩個口徑共用
for unit, f, rev, tgt in (("每口名目 %", pct, "2020–2026 0.20；2025–2026 0.75", (0.20, 0.75)),
                          ("點數", lambda d: d.net_pts, "2020–2026 0.30；2025–2026 0.73（B6_dsr.csv 點數列）", (0.30, 0.73))):
    da = {N: dsr(f(P["2020–2026"]), N, V) for N in (10, 1058)}
    ds = {N: dsr(f(d2526), N, V) for N in (10, 1058)}
    chk(f"DSR {unit}（N＝1,058）", rev, f"2020–2026 {da[1058]:.2f}；2025–2026 {ds[1058]:.2f}｜N＝10：{da[10]:.2f}／{ds[10]:.2f}",
        abs(da[1058] - tgt[0]) < 0.015 and abs(ds[1058] - tgt[1]) < 0.015)
zz = N01.inv_cdf(0.95) + N01.inv_cdf(0.80)
for unit, f, rev, tgt in (("每口名目 %", pct, "2020–2026 SR 0.206 → 146 組；2026 SR 0.451 → 31 組", (146, 31)),
                          ("點數", lambda d: d.net_pts, "（審查原文沒寫點數口徑）", (100, 35))):
    sa, s6 = (f(P[k]).mean() / f(P[k]).std(ddof=1) for k in ("2020–2026", "2026"))
    na, n6 = math.ceil((zz / sa) ** 2), math.ceil((zz / s6) ** 2)
    chk(f"證明優勢需要的組數 {unit}（單尾 5%、檢定力 80%）", rev, f"2020–2026 SR {sa:.3f} → {na} 組；2026 SR {s6:.3f} → {n6} 組", (na, n6) == tgt)

# ---------- 5. 前瞻標準 bootstrap（照 hammer_v011_forward.py 的判定） ----------


def fwd(pool, n=20, draws=20000):
    x = pool[rng.integers(0, len(pool), (draws, n))]
    eq = x.cumsum(1)
    mdd = (np.maximum.accumulate(eq, 1).clip(min=0) - eq).max(1)
    tot, win = eq[:, -1], 100 * (x > 0).mean(1)
    gain, loss = np.where(x > 0, x, 0).sum(1), -np.where(x < 0, x, 0).sum(1)
    pf = np.where(loss > 0, gain / np.where(loss > 0, loss, 1), 99.0)
    stop = (x.min(1) < -1092) | (mdd > 2322)
    ok = (tot > 0) & (win >= 50) & (np.round(pf, 2) >= 1.5) & (mdd <= 1638) & ~stop
    return 100 * ok.mean(), 100 * stop.mean()


x26 = P["2026"].net_pts.to_numpy(float)
x26s = x26 * PX / P["2026"].entry.to_numpy(float)
xpre = P["2018–2025"].net_pts.to_numpy(float) * PX / P["2018–2025"].entry.to_numpy(float)
sc = {"B 無優勢（2018–2025 換算今價、平均移到 0）": (fwd(xpre - xpre.mean()), (18.5, 60.2)),
      "D 無優勢（2026 換算今價、平均移到 0）": (fwd(x26s - x26s.mean()), (7.8, 79.1)),
      "E 有優勢（2026 原點數）": (fwd(x26), (74.6, 7.4)),
      "F 有優勢（2026 換算今價）": (fwd(x26s), (45.4, 52.0))}
for k, ((pp, ps), (rp, rs)) in sc.items():
    chk(f"前瞻 20 組 {k}", f"通過 {rp}%、觸發停止 {rs}%", f"通過 {pp:.1f}%、觸發停止 {ps:.1f}%", abs(pp - rp) < 1.5 and abs(ps - rs) < 1.5)
worst_s = x26s.min()
p_draw = 100 * (1 - (1 - 1 / 28) ** 20)
chk("F 的停止率來源", "換算今價後最差一筆 −1,160 點、只有 1 組超過門檻", f"最差 {worst_s:,.0f} 點、超過 −1,092 的 {(x26s < -1092).sum()} 組；20 組抽到它的機率 {p_draw:.1f}%",
    round(worst_s) == -1160 and (x26s < -1092).sum() == 1)
months = (pd.Timestamp("2027-06-30") - pd.Timestamp("2026-12-04")).days / 30.4375
rate = len(T) / ((pd.Timestamp("2026-12-03") - pd.Timestamp("2018-01-02")).days / 30.4375)
chk("期限前預期組數（2018–2026 頻率）", "每月 0.73 組、2027-06-30 前 5.0 組", f"每月 {rate:.2f} 組、{rate * months:.1f} 組", round(rate, 2) == 0.73 and round(rate * months, 1) == 5.0)

# ---------- 6. 成本（專案口徑：每口每邊 32 元、期交稅每邊 0.002%） ----------
for k, d in (("2018–2025", P["2018–2025"]), ("2020–2026", P["2020–2026"]), ("2026", P["2026"])):
    slip = d.gross_pts - d.net_pts
    fee = (4 * 32 + 4 * 0.00002 * d.entry * 200) / 200  # 2 口×進出 2 邊；稅以進場價近似
    base = d.net_pts.sum()
    both = (d.net_pts - slip - fee)
    pfb = both[both > 0].sum() / -both[both < 0].sum()
    rev = {"2018–2025": "扣費 −14.4%、滑價加倍 −144.1%、兩者 −158.5%（PF 0.88）", "2020–2026": "兩者 −15.9%（PF 2.10）", "2026": "兩者 −6.4%"}[k]
    mine = f"扣費 {100 * -fee.sum() / base:+.1f}%、滑價加倍 {100 * -slip.sum() / base:+.1f}%、兩者 {100 * (both.sum() - base) / base:+.1f}%（PF {pfb:.2f}）"
    target = {"2018–2025": -158.5, "2020–2026": -15.9, "2026": -6.4}[k]
    chk(f"成本敏感度 {k}", rev, mine, abs(100 * (both.sum() - base) / base - target) < 0.6)

out = pd.DataFrame(rows)
out.to_csv(OUT / "VERIFY_20261204.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 250, "display.max_colwidth", 200)
for r in rows:
    print(f"[{r['結果']}] {r['項目']}\n    審查：{r['審查報告']}\n    重算：{r['主對話重算']}")
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"VERIFY 完成：{len(rows)} 項核對，{(out.結果 == '相符').sum()} 項相符")
