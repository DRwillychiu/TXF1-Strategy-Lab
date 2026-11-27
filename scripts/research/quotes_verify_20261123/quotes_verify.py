"""報價模組驗證（Willy 11/23：「針對報價模組做非常嚴格且詳細的落地，包含錄製系統的驗證以及各種驗證」）。
A 1 分 K 原始檔品質；B 合成 K 棒 對 MC 自己匯出的 5／15／60 分與日 K；C 1 分 K 對凱基逐筆錄製（成交列）。
Usage: python -X utf8 quotes_verify.py <近月數據資料夾> <凱基 TXF 逐筆資料夾（txf_YYYYMMDD.csv）> <out.md>
原始檔只讀不改。
"""
import collections
import glob
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from txfcore.quotes import fast  # noqa: E402

START = 1170601            # 夜盤 2017-05-15 上線；之後才是現在的時段結構
T0 = int(np.datetime64("2017-06-01T00:00", "m").astype(np.int64))
SHIFT = 1.0   # MC 的 1 分 K 比交易所整分鐘晚 1 秒切（11/23 掃描 9 天：0 秒 只有約 8% 相同，晚 1 秒 98% 相同）


def fmt(v):
    return f"{v:,}"


def to_dt(ts):
    return np.datetime64("1970-01-01T00:00", "m") + np.asarray(ts).astype("timedelta64[m]")


def part_a(m, L):
    ts = m.ts
    open_, length, off, ok = m._session()
    bad_ohlc = (m.l > np.minimum(m.o, m.c)) | (m.h < np.maximum(m.o, m.c))
    L += ["## A. 1 分 K 原始檔品質（2017-06-01 起）", "",
          f"- 根數：{fmt(len(ts))}；期間 {to_dt(ts[0])} ～ {to_dt(ts[-1])}",
          f"- 時間重複：{fmt(int((np.diff(ts) == 0).sum()))} 根；時間倒退：{fmt(int((np.diff(ts) < 0).sum()))} 根",
          f"- 開高低收不合理：{fmt(int(bad_ohlc.sum()))} 根",
          f"- 落在交易時段外（不在 08:46–13:45、15:01–05:00）：{fmt(int((~ok).sum()))} 根",
          f"- 成交量為 0：{fmt(int((m.v == 0).sum()))} 根"]
    sid = open_[ok]
    start = np.flatnonzero(np.r_[True, sid[1:] != sid[:-1]])
    end = np.r_[start[1:], len(sid)] - 1
    n = end - start + 1
    ln = length[ok][start]
    first_off, last_off = off[ok][start], off[ok][end]
    is_day = (sid[start] % 1440) == fast.DAY_OPEN
    miss = ln - n
    for name, sel in (("日盤", is_day), ("夜盤", ~is_day)):
        ms = miss[sel]
        L.append(f"- {name} {fmt(int(sel.sum()))} 個時段：第一根不在開盤後第 1 分鐘 {int((first_off[sel] != 1).sum())} 個；"
                 f"最後一根不在收盤那一分鐘 {int((last_off[sel] != ln[sel]).sum())} 個；"
                 f"一分鐘都不缺 {int((ms == 0).sum())} 個（{(ms == 0).mean() * 100:.1f}%）；"
                 f"缺 1–5 分 {int(((ms >= 1) & (ms <= 5)).sum())}；缺 6–30 分 {int(((ms > 5) & (ms <= 30)).sum())}；"
                 f"缺超過 30 分 {int((ms > 30).sum())}")
    big = np.flatnonzero(miss > 30)
    if len(big):
        L += ["", "缺超過 30 分鐘的時段（開盤時刻、應有、實有）：", ""]
        L += [f"- {to_dt(sid[start][i])}　應有 {ln[i]}　實有 {n[i]}" for i in big[:30]]
        if len(big) > 30:
            L.append(f"- …共 {len(big)} 個")
    L.append("")


def read_mc(path):
    df = pd.read_csv(path, header=0, skipinitialspace=True)
    df.columns = [c.strip("<> ") for c in df.columns]
    dt = pd.to_datetime(df["Date"] + " " + df["Time"].str.slice(0, 5), format="%Y/%m/%d %H:%M")
    df["ts"] = dt.values.astype("datetime64[m]").astype(np.int64)
    return df


def part_b(m_all, folder, L):
    L += ["## B. 合成 K 棒 對 MC 自己匯出的 K 棒", "",
          "> 兩邊都只取 2017-06-01 起、到兩個檔共同的最後時刻。比同一個收盤時刻的開、高、低、收、量。", "",
          "| 週期 | MC 根數 | Python 根數 | 只有 MC | 只有 Python | 兩邊都有 | 開高低收全同 | 開高低收不同 | 量不同 |",
          "|---|---|---|---|---|---|---|---|---|"]
    details = []
    jobs = (("5 分", "TXF1 5 分鐘.txt", lambda mm: mm.bars(5)), ("15 分", "TXF1 15 分鐘.txt", lambda mm: mm.bars(15)),
            ("45 分", "TXF1 45 分鐘.txt", lambda mm: mm.bars(45)),
            ("60 分", "TXF1 60 分鐘.txt", lambda mm: mm.bars(60)), ("日", "TXF1 1 日.txt", lambda mm: mm.daily()),
            ("週", "TXF1 1 週.txt", lambda mm: mm.weekly()))
    jobs = tuple(j for j in jobs if os.path.exists(os.path.join(folder, j[1])))
    pairs = (("Open", "o"), ("High", "h"), ("Low", "l"), ("Close", "c"))
    for label, fn, make in jobs:
        mc = read_mc(os.path.join(folder, fn))
        t1 = int(min(mc["ts"].max(), m_all.ts[-1]))
        mc = mc[(mc["ts"] >= T0) & (mc["ts"] <= t1)]
        cut = m_all.ts <= t1
        mm = fast.Minutes(*(a[cut] for a in (m_all.ts, m_all.o, m_all.h, m_all.l, m_all.c, m_all.v)))
        b = make(mm)
        keep = (b.ts >= T0) & (b.ts <= t1)
        py = pd.DataFrame(dict(ts=b.ts[keep], o=b.o[keep], h=b.h[keep], l=b.l[keep], c=b.c[keep], v=b.v[keep]))
        j = mc.merge(py, on="ts", how="outer", indicator=True)
        both = j[j["_merge"] == "both"]
        same = np.ones(len(both), dtype=bool)
        for a, c in pairs:
            same &= (both[a].values == both[c].values)
        vdiff = both["TotalVolume"].values != both["v"].values
        only_mc, only_py = j[j["_merge"] == "left_only"], j[j["_merge"] == "right_only"]
        L.append(f"| {label} | {fmt(len(mc))} | {fmt(len(py))} | {fmt(len(only_mc))} | {fmt(len(only_py))} | {fmt(len(both))} | "
                 f"{fmt(int(same.sum()))} | {fmt(int((~same).sum()))} | {fmt(int(vdiff.sum()))} |")
        details.append((label, both[~same], only_mc, only_py, t1))
    L.append("")
    for label, bad, only_mc, only_py, t1 in details:
        L.append(f"### {label}（比到 {to_dt(t1)}）")
        if len(bad) == 0 and len(only_mc) == 0 and len(only_py) == 0:
            L += ["- 完全相同。", ""]
            continue
        if len(bad):
            yr = collections.Counter(pd.Series(to_dt(bad["ts"].values)).dt.year)
            which = "、".join(f"{k} {int((bad[a].values != bad[c].values).sum())}" for k, (a, c) in zip("開高低收", pairs))
            mx = max(float(np.abs(bad[a].values - bad[c].values).max()) for a, c in pairs)
            L += [f"- 價格不同 {len(bad)} 根：逐年 " + "、".join(f"{y} 年 {n}" for y, n in sorted(yr.items())) +
                  f"；哪一欄不同：{which}；最大差 {mx:,.0f} 點", "- 前 8 根（時刻｜MC 開高低收｜Python 開高低收）："]
            for _, r in bad.head(8).iterrows():
                L.append(f"  - {to_dt(r['ts'])}｜{r['Open']:.0f} {r['High']:.0f} {r['Low']:.0f} {r['Close']:.0f}｜"
                         f"{r['o']:.0f} {r['h']:.0f} {r['l']:.0f} {r['c']:.0f}")
        for name, d in (("只有 MC", only_mc), ("只有 Python", only_py)):
            if len(d):
                yr = collections.Counter(pd.Series(to_dt(d["ts"].values)).dt.year)
                L.append(f"- {name} {len(d)} 根：逐年 " + "、".join(f"{y} 年 {n}" for y, n in sorted(yr.items())) +
                         "；前 5 根 " + "、".join(str(x) for x in to_dt(d["ts"].head(5).values)))
        L.append("")


def part_c(m_all, tick_dir, L):
    L += ["## C. 1 分 K 對 凱基逐筆錄製（成交列）", "",
          "> 錄製：minipc2 的 kgi_recorder（凱基 QuoteCom）。交易所時間到百分之一秒（10 毫秒），本機收到時間到毫秒。",
          "> 只取成交筆數最多的合約，依交易所時間切成 1 分 K，和 MC 1 分 K 同一分鐘比開高低收與量。頭尾兩分鐘不比。",
          "> **切法：MC 的 HH:MM 那根 ＝ 交易所時間 (HH:MM−1):01.00 ～ HH:MM:00.99**（比整分鐘晚 1 秒）。照整分鐘切只有約 8% 相同。", "",
          "| 日期 | 合約 | 錄到的時間 | 成交筆數 | 可比的分鐘 | 開高低收全同 | 不同 | 量相同 | 收到比交易所慢（中位數／95%） |",
          "|---|---|---|---|---|---|---|---|---|"]
    cols = ["seq", "run_id", "conn", "recv_local", "recv_mono_us", "in_window", "dt", "kind", "symbol", "market",
            "exch_time_raw", "exch_time", "price_decimal", "price", "price_sign", "qty", "total_qty"]
    notes = []
    for f in sorted(glob.glob(os.path.join(tick_dir, "txf_*.csv"))):
        date = os.path.basename(f)[4:12]
        df = pd.read_csv(f, header=None, usecols=range(17), names=cols, dtype=str)
        tr = df[df["dt"] == "20020"]
        tr = tr[tr["price"].notna() & tr["qty"].notna()]
        if tr.empty:
            L.append(f"| {date} | — | — | 0 | | | | | |")
            continue
        sym = tr["symbol"].value_counts().idxmax()
        tr = tr[tr["symbol"] == sym]
        raw = tr["exch_time_raw"].astype(np.int64).values          # HHMMSScc
        sec = raw // 1000000 * 3600 + raw // 10000 % 100 * 60 + raw // 100 % 100 + raw % 100 / 100
        minute = np.floor((sec - SHIFT) / 60).astype(np.int64) + 1
        d64 = np.datetime64(f"{date[:4]}-{date[4:6]}-{date[6:]}")
        base = int(d64.astype("datetime64[m]").astype(np.int64))
        g = pd.DataFrame(dict(ts=base + minute, px=tr["price"].astype(float).values, q=tr["qty"].astype(float).values))
        g = g.groupby("ts").agg(o=("px", "first"), h=("px", "max"), l=("px", "min"), c=("px", "last"), v=("q", "sum")).iloc[1:-1]
        idx = np.minimum(np.searchsorted(m_all.ts, g.index.values), len(m_all.ts) - 1)
        hit = m_all.ts[idx] == g.index.values
        gi, ii = g[hit], idx[hit]
        same = ((gi["o"].values == m_all.o[ii]) & (gi["h"].values == m_all.h[ii]) &
                (gi["l"].values == m_all.l[ii]) & (gi["c"].values == m_all.c[ii]))
        vsame = gi["v"].values == m_all.v[ii]
        recv = pd.to_datetime(tr["recv_local"]).values.astype("datetime64[ms]")
        exch = d64.astype("datetime64[ms]") + np.round(sec * 1000).astype("timedelta64[ms]")
        lag = (recv - exch).astype(np.int64)
        L.append(f"| {date} | {sym} | {tr['exch_time'].iloc[0][:8]}–{tr['exch_time'].iloc[-1][:8]} | {fmt(len(tr))} | {len(gi)} | "
                 f"{int(same.sum())} | {int((~same).sum())} | {int(vsame.sum())} | {np.median(lag):.0f}／{np.percentile(lag, 95):.0f} 毫秒 |")
        for k in np.flatnonzero(~same)[:3]:
            notes.append(f"- {date} {to_dt(gi.index.values[k])}：凱基 {gi['o'].values[k]:.0f} {gi['h'].values[k]:.0f} "
                         f"{gi['l'].values[k]:.0f} {gi['c'].values[k]:.0f}｜MC {m_all.o[ii][k]:.0f} {m_all.h[ii][k]:.0f} "
                         f"{m_all.l[ii][k]:.0f} {m_all.c[ii][k]:.0f}")
        if int((~hit).sum()):
            notes.append(f"- {date}：凱基有成交、MC 1 分 K 沒有那一分鐘：{int((~hit).sum())} 個")
    if notes:
        L += ["", "不同的例子（開 高 低 收）：", ""] + notes
    L.append("")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    folder, tick_dir, out = sys.argv[1:4]
    m_all = fast.load_minutes(os.path.join(folder, "TXF1 1 分鐘.txt"))
    L = ["# 報價模組驗證（2026-11-23，推論：Python 自行計算）", "",
         "> 程式：`scripts/research/quotes_verify_20261123/quotes_verify.py`。原始檔只讀不改。", ""]
    part_a(m_all.between(START), L)
    part_b(m_all, folder, L)
    part_c(m_all, tick_dir, L)
    Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
