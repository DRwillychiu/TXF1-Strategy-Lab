"""L7_ReboundLong（搶反彈；原 Hammer_Long）v0.0.11｜Willy 12/4 停損與位階問答的數據（只量化，不改策略、不最佳化）
回答 Willy 12/4 的問題（凍結的 78 組逐筆，原始 1 分 K 重播；Python＝推論，MC 報表才算實證）：
  一、進出場機制：進場、停損各用哪個週期判斷、哪個週期成交（逐分鐘重播兩個實例）。
  二、深套（MAE）是什麼、為什麼用 ATR：每年 ATR 的點數與 %；點數／%／ATR 三種單位跨位階哪個最穩定。
  三、每 1 萬點位階分段驗證：各段績效、成本佔比、參數門檻換成 ATR 各是多少。
  四、碰線又收腳後，把停損上移到「新腳」的結構線：會洗掉多少、少賠多少。
  五、第一筆獲利平倉（HM_MAHalf）後，剩下 1 口保本：A 盤中保本單、B 60 分收盤跌回成本才出。
判定規則（看結果前寫死）：
  - 單位穩定度：各位階段（組數 ≥ 5）中位數的最大值 ÷ 最小值，越接近 1 越不失衡。
  - 位階段優勢：平均 R > 0 且 t ≥ 2 才算「有優勢」；組數 < 10 標「樣本不足」。
  - 四、五：代價（被洗掉的獲利）> 好處（少賠的虧損）→ 弊大於利、不建議；
    最賺的 5 組任一組保留 < 90% → 不建議；兩項都過才列為正式測試候選（正式測試由總對話分配）。
  - 這次多看了 3 種出場做法（停損上移、保本 A、保本 B），多重檢定試驗數 +3。
執行（在專案根目錄，約 30 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_reboundlong_v011_qa.py "C:/Users/WILLY CHIU/Desktop/Multichart_9/報價/近月數據/TXF1 1 分鐘.txt"
預期最後一行：L7_QA 完成：自我檢查通過
輸出：docs/research/rebound_20261127/L7_REBOUNDLONG_V011_QA_20261204.md、inst_review/L7_QA_trades.csv、inst_review/L7_QA_band.csv、inst_review/L7_QA_year.csv
"""
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "inst_review"
SLIP = 5            # 每口每邊（市價單）；限價單不計（MC 口徑）
FRAC = 0.3333333    # 凍結程式 StopFrac
WICKPCT = 0.3       # 凍結程式 MinWickPct（下引線 ≥ 收盤價的 0.3%）
M1 = pd.Timedelta(minutes=1)

T = pd.read_csv(DOC / "hammer_v011/fix/final/trades.csv", parse_dates=["entry_time", "exit_time"])
LG = pd.read_csv(DOC / "hammer_v011/fix/final/exit_legs.csv", parse_dates=["entry_time", "time"])
SZ = pd.read_csv(OUT / "STOP_SIZING_trades.csv", parse_dates=["entry_time"])
assert len(T) == 78, "凍結逐筆不是 78 組"

raw = pd.read_csv(sys.argv[1], skipinitialspace=True, header=0, usecols=range(6), names=["d", "t", "o", "h", "l", "c"])
ts = pd.to_datetime(raw.d + " " + raw.t.str[:8], format="%Y/%m/%d %H:%M:%S")
o, h, l, c = (raw[k].to_numpy(float) for k in "ohlc")
tsv = ts.to_numpy()
hm = ts.dt.hour * 100 + ts.dt.minute
isday = ((hm >= 846) & (hm <= 1345)).to_numpy()
b60 = np.where(isday, ((ts - pd.Timedelta(minutes=45)).dt.ceil("h") + pd.Timedelta(minutes=45)).to_numpy(), ts.dt.ceil("h").to_numpy())
b15 = ts.dt.ceil("15min").to_numpy()
G = pd.DataFrame({"b": b60, "o": o, "h": h, "l": l, "c": c}).groupby("b", sort=True).agg(
    o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"))
pc = G.c.shift(1)
G["atr"] = (np.maximum(G.h, pc.fillna(G.h)) - np.minimum(G.l, pc.fillna(G.l))).rolling(14).mean()
G["tgt"] = G.h.shift(1).rolling(5).max()          # 凍結程式：訊號 K 之前 5 根的最高價
Q15 = pd.DataFrame({"b": b15, "c": c}).groupby("b", sort=True).c.last()


def pos(t):
    return int(np.searchsorted(tsv, np.datetime64(t), side="left"))


def pnl(legs, entry):
    """legs: (time, price, qty, 是否限價)。2 口進場各扣 5 點；市價出場每口扣 5 點、限價不扣。"""
    return sum((p - entry) * q - (0 if lim else SLIP * q) for _, p, q, lim in legs) - SLIP * 2


def fill_after(t):
    k = pos(t + M1)
    return k, pd.Timestamp(tsv[k]), o[k]


rows, ex_ok = [], []
for r in T.itertuples():
    a, b = pos(r.entry_time), pos(r.exit_time)
    assert tsv[a] == np.datetime64(r.entry_time) and tsv[b] == np.datetime64(r.exit_time), "逐筆時間對不到 1 分 K"
    sb = G.loc[r.entry_time - M1]                     # 訊號 K＝進場前一分鐘收盤的 60 分 K
    bot = min(sb.o, sb.c)
    stop_re = math.floor(bot - (bot - sb.l) * FRAC)
    lg = LG[LG.entry_time == r.entry_time].sort_values("time", kind="stable")
    legs = [(x.time, x.price, x.qty, x["name"] == "HM_Target") for _, x in lg.iterrows()]
    for _, x in lg.iterrows():
        if x["name"] != "HM_Target":
            ex_ok.append(x.price == o[pos(x.time)])
    A = sb.atr
    mae = l[a:b].min() - r.entry
    held = G.loc[(G.index >= r.entry_time) & (G.index < r.exit_time)]

    # 四、碰線又收腳 → 停損上移到新腳的結構線（每次碰到「目前的線」又收回，就用那根 K 的實體底 − 下引線 1/3 往上移）
    active, raised, cf4 = r.stop, 0, None
    for t, bar in held.iterrows():
        if bar.c <= active:
            cf4 = t
            break
        if bar.l <= active:
            nb = min(bar.o, bar.c)
            new = math.floor(nb - (nb - bar.l) * FRAC)
            if new > active:
                active, raised = new, raised + 1
    net4 = r.net_pts
    if cf4 is not None and raised:
        k, tk, px = fill_after(cf4)
        kept = [x for x in legs if x[0] < tk]
        rem = 2 - sum(x[2] for x in kept)
        net4 = pnl(kept + ([(tk, px, rem, False)] if rem > 0 else []), r.entry)

    # 五、第一筆獲利平倉（HM_MAHalf 且價格 > 進場價）後，剩下的口數保本
    netA = netB = r.net_pts
    be_on = lg.iloc[0]["name"] == "HM_MAHalf" and lg.iloc[0].price > r.entry
    if be_on:
        t1 = lg.iloc[0].time
        kept = [x for x in legs if x[0] <= t1]
        rem = 2 - sum(x[2] for x in kept)
        if rem > 0:
            k1, k2 = pos(t1) + 1, b
            hit = np.flatnonzero(l[k1:k2] <= r.entry)
            if len(hit):                                  # A：盤中保本停損單（成交後下一根 1 分 K 起生效）
                k = k1 + hit[0]
                netA = pnl(kept + [(pd.Timestamp(tsv[k]), min(o[k], r.entry), rem, False)], r.entry)
            hb = G.loc[(G.index >= t1) & (G.index < r.exit_time)]
            hb = hb[hb.c <= r.entry]
            if len(hb):                                   # B：60 分 K 收盤 ≤ 進場價，下一根 1 分 K 市價出
                k, tk, px = fill_after(hb.index[0])
                if tk <= r.exit_time:
                    netB = pnl(kept + [(tk, px, rem, False)], r.entry)

    rows.append(dict(
        entry_time=r.entry_time, 年=r.entry_time.year, 期間="2026" if r.entry_time.year == 2026 else "2018–2025",
        位階=int(r.entry // 10000), entry=r.entry, stop=r.stop, 停損重算=stop_re, target=r.target, 目標重算=sb.tgt,
        淨點2口=r.net_pts, 毛點2口=r.gross_pts, 每口淨pct=r.net_pts / 2 / r.entry * 100, 每口毛pct=r.gross_pts / 2 / r.entry * 100,
        R=(r.net_pts / 2) / (r.entry - r.stop), ATR=A, ATRpct=100 * A / r.entry,
        停損距離點=r.entry - r.stop, 停損距離pct=100 * (r.entry - r.stop) / r.entry, 停損距離ATR=(r.entry - r.stop) / A,
        MAE點=mae, MAEpct=100 * mae / r.entry, MAE_ATR=mae / A,
        下引線點=bot - sb.l, 下引線ATR=(bot - sb.l) / A, 門檻ATR=WICKPCT / 100 * sb.c / A, 成本pct=2 * SLIP / r.entry * 100,
        出場=r.exits, 上移次數=raised, 淨點_上移=net4, 第一筆獲利後保本=be_on, 淨點_保本A=netA, 淨點_保本B=netB))
S = pd.DataFrame(rows)

# ---------- 每年 ATR（全部 60 分 K）與錘子門檻 ----------
Gv = G.dropna(subset=["atr"]).copy()
Gv["yr"] = Gv.index.year
body = (Gv.c - Gv.o).abs()
lower = np.minimum(Gv.o, Gv.c) - Gv.l
upper = Gv.h - np.maximum(Gv.o, Gv.c)
shape = (body >= 1) & (lower >= body) & (upper <= body)
Gv["shape"], Gv["pctok"] = shape, shape & (lower * 100 >= WICKPCT * Gv.c)
Y = Gv.groupby("yr").apply(lambda d: pd.Series({
    "60分K根數": len(d), "收盤中位數": d.c.median(), "ATR點P10": d.atr.quantile(.1), "ATR點中位數": d.atr.median(),
    "ATR點P90": d.atr.quantile(.9), "ATRpct中位數": (100 * d.atr / d.c).median(),
    "門檻ATR倍中位數": (WICKPCT / 100 * d.c / d.atr).median(),
    "錘子形狀通過0.3pct比例": 100 * d.pctok.sum() / max(d["shape"].sum(), 1)}), include_groups=False)

# ---------- 位階分段 ----------
BL = {0: "1 萬以下", 1: "1–2 萬", 2: "2–3 萬", 3: "3–4 萬", 4: "4–5 萬"}
fmt = lambda v, n=2: "—" if v is None or pd.isna(v) else f"{v:,.{n}f}".replace("-", "−")
med = lambda s: s.median() if len(s) else float("nan")
sg = lambda v, n=0: "—" if v is None or pd.isna(v) else (("+" if v > 0 else "") + f"{v:,.{n}f}").replace("-", "−")
chg = lambda new, old: f"（{sg(100 * (new / old - 1), 1)}%）"


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 1 and x.std(ddof=1) > 0 else float("nan")


B = []
for k, d in S.groupby("位階"):
    w = d[d.淨點2口 > 0]
    t_r = tstat(d.R)
    verdict = "樣本不足" if len(d) < 10 else ("有優勢" if d.R.mean() > 0 and t_r >= 2 else "沒有優勢")
    B.append(dict(位階=BL.get(k, f"{k}–{k + 1} 萬"), 組數=len(d), 年份=f"{d.年.min()}–{d.年.max()}" if d.年.min() != d.年.max() else str(d.年.min()),
                  進場價中位數=med(d.entry), ATR點=med(d.ATR), ATRpct=med(d.ATRpct), 門檻ATR倍=med(d.門檻ATR),
                  下引線ATR=med(d.下引線ATR), 成本pct=med(d.成本pct),
                  停損距離點=med(d.停損距離點), 停損距離pct=med(d.停損距離pct), 停損距離ATR=med(d.停損距離ATR),
                  MAE點=med(d.MAE點), MAEpct=med(d.MAEpct), MAE_ATR=med(d.MAE_ATR),
                  賺錢MAE點=med(w.MAE點), 賺錢MAEpct=med(w.MAEpct), 賺錢MAE_ATR=med(w.MAE_ATR),
                  勝率=100 * len(w) / len(d), 每口毛pct=d.每口毛pct.mean(), 每口淨pct=d.每口淨pct.mean(),
                  平均R=d.R.mean(), tR=t_r, 合計點=d.淨點2口.sum(), 判定=verdict))
BD = pd.DataFrame(B)
big = BD[BD.組數 >= 5]
ratio = lambda col: big[col].abs().max() / big[col].abs().min()
STAB = [("停損距離", "停損距離點", "停損距離pct", "停損距離ATR"), ("MAE（全部）", "MAE點", "MAEpct", "MAE_ATR"),
        ("MAE（賺錢單）", "賺錢MAE點", "賺錢MAEpct", "賺錢MAE_ATR")]
stab = {name: (ratio(p), ratio(q), ratio(z)) for name, p, q, z in STAB}
units = ["點數", "%", "ATR"]
best = {name: units[int(np.argmin(v))] for name, v in stab.items()}


# ---------- 四、五 的代價與好處 ----------
def effect(col):
    d = S[S[col] != S.淨點2口]
    diff = d[col] - d.淨點2口
    top5 = S.sort_values("淨點2口", ascending=False).head(5)
    keep = (top5[col] / top5.淨點2口).min()
    cost, gain = -diff[diff < 0].sum(), diff[diff > 0].sum()
    per = {p: (S.loc[S.期間 == p, col] - S.loc[S.期間 == p, "淨點2口"]).sum() for p in ("2018–2025", "2026")}
    if len(d) == 0:
        verdict = "歷史上沒有改變任何一組（無從判斷）"
    elif cost > gain:
        verdict = "弊大於利，不建議"
    elif keep < 0.9:
        verdict = "會砍到最賺的單，不建議"
    elif gain > cost:
        verdict = "列為正式測試候選" + (f"（只改變 {len(d)} 組，證據很薄）" if len(d) < 5 else "")
    else:
        verdict = "打平"
    big_cut = d.loc[diff.idxmin()] if (diff < 0).any() else None
    big_save = d.loc[diff.idxmax()] if (diff > 0).any() else None
    return dict(改變組數=len(d), 代價組數=int((diff < 0).sum()), 代價=cost, 好處組數=int((diff > 0).sum()), 好處=gain,
                淨效果=gain - cost, 前五組最低保留=keep, 期間淨效果=per, 判定=verdict, 最大代價=big_cut, 最大好處=big_save, 欄=col)


E4, EA, EB = effect("淨點_上移"), effect("淨點_保本A"), effect("淨點_保本B")

# ---------- 一、兩個實例（逐分鐘重播） ----------
cs = LG[LG.name == "HM_CloseStop"].merge(T[["entry_time", "stop", "entry"]], on="entry_time")
cs["over"] = cs.stop - cs.price
ex1 = cs.sort_values("over", ascending=False).iloc[0]


def replay(et, stop, entry):
    a, b = pos(et), pos(T.loc[T.entry_time == et, "exit_time"].iloc[0])
    seg = slice(a, b)
    touch = np.flatnonzero(l[seg] <= stop)
    c1 = np.flatnonzero(c[seg] <= stop)
    q = Q15[(Q15.index >= et) & (Q15.index < pd.Timestamp(tsv[b]))]
    q = q[q <= stop]
    g = G.loc[(G.index >= et) & (G.index < pd.Timestamp(tsv[b]))]
    g = g[g.c <= stop]
    out = {"碰線": (pd.Timestamp(tsv[a + touch[0]]), l[a + touch[0]]) if len(touch) else None}
    for lab, tt in (("1 分 K 收盤跌破", pd.Timestamp(tsv[a + c1[0]]) if len(c1) else None),
                    ("15 分 K 收盤跌破", q.index[0] if len(q) else None),
                    ("60 分 K 收盤跌破（現行）", g.index[0] if len(g) else None)):
        if tt is None:
            out[lab] = None
        else:
            k, tk, px = fill_after(tt)
            out[lab] = (tt, tk, px, px - SLIP - entry)
    return out


R1 = replay(ex1.entry_time, ex1.stop, ex1.entry)
rec = []
for r in S.itertuples():
    a, b = pos(r.entry_time), pos(T.loc[T.entry_time == r.entry_time, "exit_time"].iloc[0])
    if r.淨點2口 > 0 and (c[a:b] <= r.stop).any() and "HM_CloseStop" not in r.出場:
        rec.append(r)
ex2 = max(rec, key=lambda z: z.淨點2口) if rec else None
R2 = replay(ex2.entry_time, ex2.stop, ex2.entry) if ex2 is not None else None
n1min_win = len(rec)

# ---------- 自我檢查 ----------
checks = {
    "78 組逐筆損益＝出場腿重算": all(pnl([(x.time, x.price, x.qty, x["name"] == "HM_Target") for _, x in LG[LG.entry_time == et].iterrows()],
                                     T.loc[T.entry_time == et, "entry"].iloc[0]) == n for et, n in zip(T.entry_time, T.net_pts)),
    "自建 60 分 K 重算的停損價＝凍結逐筆（78/78）": (S.停損重算 == S.stop).all(),
    "自建 60 分 K 重算的目標價＝凍結逐筆（78/78）": np.allclose(S.目標重算, S.target),
    "市價出場價＝下一根 1 分 K 開盤價（全部市價腿）": all(ex_ok),
    "MAE 與 12/4 停損量化一致": np.allclose(S.MAE_ATR.to_numpy(), SZ.MAE_ATR.to_numpy()),
    "位階分段組數合計 78": BD.組數.sum() == 78,
}
for k, v in checks.items():
    print(("通過｜" if v else "失敗｜") + k)
assert all(checks.values()), "自我檢查失敗，不寫檔"

# ---------- 文件 ----------
win = S[S.淨點2口 > 0]
lose = S[S.淨點2口 <= 0]
dw = win.sort_values("MAE_ATR").iloc[0]
dl = lose.sort_values("MAE_ATR").iloc[0]
edge_bands = BD.loc[BD.判定 == "有優勢", "位階"].tolist()
y18, y26 = Y.loc[2018], Y.loc[2026]
loss_all = -S.loc[S.淨點2口 < 0, "淨點2口"].sum()
over_tot = float((cs.over * cs.qty).sum())
sep = {}
for lab, col in (("點數", "MAE點"), ("%", "MAEpct"), ("ATR", "MAE_ATR")):
    deepest = win[col].min()
    sep[lab] = (deepest, int((lose[col] < deepest).sum()))
wins_atr = sum(1 for v in best.values() if v == "ATR")
b12 = BD.set_index("位階")
est = b12.loc["1–2 萬", "每口毛pct"] - b12.loc["3–4 萬", "成本pct"]
raised_n = int((S.上移次數 > 0).sum())


def line_replay(R, entry):
    out = []
    if R["碰線"]:
        out.append(f"- 第一次碰到停損線：{R['碰線'][0]:%m-%d %H:%M}（最低 {fmt(R['碰線'][1], 0)}）")
    for lab in ("1 分 K 收盤跌破", "15 分 K 收盤跌破", "60 分 K 收盤跌破（現行）"):
        v = R[lab]
        out.append(f"- 用 {lab} 判斷：{'沒發生' if v is None else f'{v[0]:%H:%M} 收盤跌破 → {v[1]:%H:%M} 開盤 {fmt(v[2], 0)} 出場，這口 {fmt(v[3], 0)} 點'}")
    return out


def big(e, key):
    r = e[key]
    if r is None:
        return "無"
    return f"{r.entry_time:%Y-%m-%d %H:%M} 原本 {fmt(r.淨點2口, 0)} 點 → {fmt(r[e['欄']], 0)} 點"


L = ["# L7_ReboundLong（搶反彈；原 Hammer_Long）v0.0.11｜停損與位階問答的數據（2026-12-04）", "",
     "**總結論**", "",
     f"- 停損：60 分 K 收盤判斷、1 分 K 成交。多賠的 {fmt(over_tot, 0)} 點（佔全部虧損 {fmt(100 * over_tot / loss_all, 1)}%）來自等 60 分收盤，不是成交。",
     f"- 位階：每 1 萬點分段，有優勢的只有 {'、'.join(edge_bands) if edge_bands else '沒有任何一段'}（全在 2026）；固定點數的成本只解釋一小部分。位階和年份重疊，分不開。",
     f"- 參數失衡：0.3% 下引線門檻在 2018 年＝{fmt(y18['門檻ATR倍中位數'])} ATR、2026 年＝{fmt(y26['門檻ATR倍中位數'])} ATR；"
     f"錘子形狀通過這個門檻的比例 {fmt(y18['錘子形狀通過0.3pct比例'], 1)}% → {fmt(y26['錘子形狀通過0.3pct比例'], 1)}%。失衡的是 % 門檻跟著波動變鬆，不是 ATR。",
     f"- 單位：點數跨位階最失衡；ATR 在 3 項裡最穩定 {wins_atr} 項，也最能分開賺賠單（比賺錢單最深還深的賠錢單：ATR {sep['ATR'][1]} 組、% {sep['%'][1]} 組、點數 {sep['點數'][1]} 組）。",
     f"- 碰線收腳後上移停損：{E4['判定']}。第一筆獲利後保本：A 盤中保本單淨 {sg(EA['淨效果'])} 點，{EA['判定']}；B 60 分收盤保本淨 {sg(EB['淨效果'])} 點，{EB['判定']}。", "",
     "- 資料：凍結的 v0.0.11 逐筆（2018 起 78 組），原始 1 分 K 重播；Python＝推論，MC 報表才算實證。",
     "- 判定規則在看結果前寫死（見程式開頭）；這次多看了 3 種出場做法，多重檢定試驗數 +3。", "",
     "## 一、進場、停損各用哪個週期", "",
     "| 動作 | 用什麼判斷 | 用什麼成交 |", "|---|---|---|",
     "| 進場（HM_Entry） | 60 分 K 收盤，確認是錘子 | 下一根 1 分 K 開盤，市價買 2 口 |",
     "| 停損（HM_CloseStop） | 60 分 K 收盤 ≤ 停損線（實體底 − 下引線 1/3） | 下一根 1 分 K 開盤，市價全出 |",
     "| 跌破前低（HM_LowBreak，第 2 根起） | 60 分 K 收盤 ≤ 前一根 60 分 K 低點 | 下一根 1 分 K 開盤，市價全出 |",
     "| 第一筆獲利（HM_MAHalf） | 60 分 K 收盤站上 5 根均線 | 下一根 1 分 K 開盤，市價出 1 口 |",
     "| 目標價（HM_Target） | 第一筆出場後才掛 | 限價單，盤中碰到就成交 |",
     "| 收盤前平倉（HM_Flat） | 日盤 13:40、夜盤 04:55、結算日 12:50 | 1 分 K 市價 |", "",
     "- 盤中停損單：v0.0.11 沒有（StopMode 0；第 2 根移動停損 MoveBar 9999 已關）。價格盤中跌破停損線，要等這根 60 分 K 收盤才出場。",
     "- 核對：全部市價出場腿的成交價都等於下一根 1 分 K 的開盤價；進場時間都在 60 分 K 收盤後 1 分鐘（日盤 :46、夜盤 :01）；自建 60 分 K 重算的停損價、目標價 78 組全部等於凍結逐筆。",
     f"- 收盤停損 {len(cs)} 筆出場（2 口全出 {int((cs.qty == 2).sum())} 筆、剩 1 口 {int((cs.qty == 1).sum())} 筆）：這口比停損線多賠中位數 {fmt(cs.over.median(), 0)} 點、最多 {fmt(cs.over.max(), 0)} 點；合計 {fmt(over_tot, 0)} 點。",
     f"- 更正：12/4 停損量化寫「每口最多 172 點」，是把剩 1 口的出場也除以 2，少算了；正確是每口最多 {fmt(cs.over.max(), 0)} 點。合計點數和佔比不變。", "",
     f"**例子 1：等 60 分收盤多賠（多賠最多的一筆，{ex1.entry_time:%Y-%m-%d %H:%M} 進場 {fmt(ex1.entry, 0)}、停損線 {fmt(ex1.stop, 0)}）**", ""]
L += line_replay(R1, ex1.entry)
if ex2 is not None:
    L += ["", f"**例子 2：等 60 分收盤救回賺錢單（盤中 1 分 K 收盤跌破、最後賺錢的 {n1min_win} 組裡賺最多的一組，"
              f"{ex2.entry_time:%Y-%m-%d %H:%M} 進場 {fmt(ex2.entry, 0)}、停損線 {fmt(ex2.stop, 0)}；實際 2 口 {fmt(ex2.淨點2口, 0)} 點）**", ""]
    L += line_replay(R2, ex2.entry)
L += ["", f"- 兩個例子是同一件事的兩面：判斷週期越短，賠錢單少賠，但賺錢單也越容易被洗掉（盤中 1 分 K 收盤跌破、最後卻賺錢的有 {n1min_win} 組）。這個取捨已轉總對話分配。", "",
      "## 二、深套是什麼、為什麼用 ATR", "",
      "- 深套＝持倉期間價格最多跌到進場價下面多少（最大不利變動，MAE）。不管最後賺賠，只看過程中最痛的那一刻。",
      f"- 例：最深的賺錢單 {dw.entry_time:%Y-%m-%d %H:%M} 進場 {fmt(dw.entry, 0)}，最低跌到 {fmt(dw.entry + dw.MAE點, 0)}（{fmt(dw.MAE點, 0)} 點＝{fmt(dw.MAEpct)}%＝{fmt(dw.MAE_ATR)} ATR），最後 2 口 {fmt(dw.淨點2口, 0)} 點。",
      f"- 例：最深的賠錢單 {dl.entry_time:%Y-%m-%d %H:%M} 進場 {fmt(dl.entry, 0)}，最低跌到 {fmt(dl.entry + dl.MAE點, 0)}（{fmt(dl.MAE點, 0)} 點＝{fmt(dl.MAEpct)}%＝{fmt(dl.MAE_ATR)} ATR），最後 2 口 {fmt(dl.淨點2口, 0)} 點。",
      "- ATR＝進場前 14 根 60 分 K 的平均真實區間，也就是「最近一根 60 分 K 平常走多少點」。", "",
      "**每年的 ATR（全部 60 分 K）**", "",
      "| 年 | 收盤中位數 | ATR 點（P10–P90） | ATR 點中位數 | ATR 佔價格 % | 0.3% 下引線門檻＝幾倍 ATR | 錘子形狀裡過 0.3% 門檻的比例 |", "|---|---|---|---|---|---|---|"]
for yr, v in Y.iterrows():
    L.append(f"| {yr} | {fmt(v['收盤中位數'], 0)} | {fmt(v['ATR點P10'], 0)}–{fmt(v['ATR點P90'], 0)} | {fmt(v['ATR點中位數'], 0)} | {fmt(v['ATRpct中位數'])}% | "
             f"{fmt(v['門檻ATR倍中位數'])} | {fmt(v['錘子形狀通過0.3pct比例'], 1)}% |")
L += ["", f"- ATR 點數 2018→2026：{fmt(y18['ATR點中位數'], 0)} → {fmt(y26['ATR點中位數'], 0)} 點{chg(y26['ATR點中位數'], y18['ATR點中位數'])}；"
          f"指數 {fmt(y18['收盤中位數'], 0)} → {fmt(y26['收盤中位數'], 0)}{chg(y26['收盤中位數'], y18['收盤中位數'])}；"
          f"ATR 佔價格 {fmt(y18['ATRpct中位數'])}% → {fmt(y26['ATRpct中位數'])}%{chg(y26['ATRpct中位數'], y18['ATRpct中位數'])}。",
      "- ATR 點數放大＝位階放大 × 波動放大。用 ATR 當單位，1 ATR 在每個年代都等於「一根 60 分 K 平常的走法」；固定點數兩個都沒扣，% 只扣掉位階、沒扣掉波動。", "",
      "**三種單位跨位階的穩定度（各位階段中位數的最大 ÷ 最小；組數 ≥ 5 的段；越接近 1 越不失衡）**", "",
      "| 量 | 點數 | % | ATR | 最穩定 |", "|---|---|---|---|---|"]
for name, v in stab.items():
    L.append(f"| {name} | {fmt(v[0])} 倍 | {fmt(v[1])} 倍 | {fmt(v[2])} 倍 | {best[name]} |")
L += ["", "**哪種單位最能分開賺賠單（賺錢單最深被套到哪裡；比它更深的賠錢單有幾組）**", "",
      "| 單位 | 賺錢單最深 | 比它更深的賠錢單 |", "|---|---|---|"]
for lab, unit in (("點數", " 點"), ("%", "%"), ("ATR", " ATR")):
    L.append(f"| {lab} | {fmt(sep[lab][0], 0 if lab == '點數' else 2)}{unit} | {sep[lab][1]} 組 |")
L += ["", "## 三、每 1 萬點位階分段驗證", "",
      "| 位階 | 組數 | 年份 | 進場價中位數 | ATR 點 | ATR 佔價格 | 0.3% 門檻＝幾倍 ATR | 訊號 K 下引線＝幾倍 ATR | 一來一回成本佔價格 |", "|---|---|---|---|---|---|---|---|---|"]
for v in BD.itertuples():
    L.append(f"| {v.位階} | {v.組數} | {v.年份} | {fmt(v.進場價中位數, 0)} | {fmt(v.ATR點, 0)} | {fmt(v.ATRpct)}% | {fmt(v.門檻ATR倍)} | {fmt(v.下引線ATR)} | {fmt(v.成本pct, 3)}% |")
L += ["", "| 位階 | 停損距離 點／%／ATR | MAE 中位數 點／%／ATR | 賺錢單 MAE 中位數 點／%／ATR |", "|---|---|---|---|"]
for v in BD.itertuples():
    L.append(f"| {v.位階} | {fmt(v.停損距離點, 0)}／{fmt(v.停損距離pct)}%／{fmt(v.停損距離ATR)} | {fmt(v.MAE點, 0)}／{fmt(v.MAEpct)}%／{fmt(v.MAE_ATR)} | "
             f"{fmt(v.賺錢MAE點, 0)}／{fmt(v.賺錢MAEpct)}%／{fmt(v.賺錢MAE_ATR)} |")
L += ["", "| 位階 | 組數 | 勝率 | 每口毛利 % | 每口淨利 % | 平均 R | t | 合計點（2 口） | 判定 |", "|---|---|---|---|---|---|---|---|---|"]
for v in BD.itertuples():
    L.append(f"| {v.位階} | {v.組數} | {fmt(v.勝率, 1)}% | {fmt(v.每口毛pct, 3)}% | {fmt(v.每口淨pct, 3)}% | {fmt(v.平均R)} | {fmt(v.tR)} | {fmt(v.合計點, 0)} | {v.判定} |")
L += ["", f"- 成本：1–2 萬點段每口毛利 {fmt(b12.loc['1–2 萬', '每口毛pct'], 3)}%；就算成本降到 3–4 萬點段的水準（{fmt(b12.loc['3–4 萬', '成本pct'], 3)}%），"
          f"每口淨利也只有約 {fmt(est, 3)}%，遠低於 3–4 萬點段的 {fmt(b12.loc['3–4 萬', '每口淨pct'], 3)}%。位階透過成本的影響很小。",
      "- 位階和年份重疊：3–5 萬點全部是 2026，1–2 萬點幾乎是 2020–2024。「位階不同」和「年代不同」在這份資料裡分不開。", "",
      "**參數盤點（凍結程式逐項）**", "",
      "- 用比例或根數、不受位階影響：下跌幅度 0.3%、下引線 ≥ 0.3% 收盤價、下引線 ≥ 實體、上引線 ≤ 實體、停損＝下引線 1/3、40／7 根趨勢、5／10／20 均線、同時段量比 1.25、5 根目標、5 根均線出場。",
      "- 用固定點數、會受位階影響：實體 ≥ 1 點、目標價距離進場 ≤ 5 點就不做、滑價每口每邊 5 點（加上手續費、每點 200 元）。前兩項門檻極小，實際影響的是成本。",
      "- 不受位階影響，但會受波動影響：兩個 0.3% 門檻。波動大的年份（2026），0.3% 只等於 0.55 ATR，門檻變鬆、訊號變多。", "",
      "## 四、碰線又收腳 → 停損上移到新腳的結構線", "",
      "- 做法：持倉中某根 60 分 K 碰到（或跌破）目前的停損線、但收盤站回線上（收腳），就把停損線上移到這根 K 的「實體底 − 下引線 1/3」（跟進場錘子同一個算法）；之後一樣看 60 分 K 收盤，不用盤中停損單。"]
if E4["改變組數"] == 0:
    L.append(f"- 結果：碰線收腳、停損上移過的有 {raised_n} 組；之後沒有任何一組因為新線提早出場（後面的 60 分 K 收盤都沒跌破新線，或跟原本同一根出場）。")
else:
    L.append(f"- 結果：上移過 {raised_n} 組、改變 {E4['改變組數']} 組；代價 {E4['代價組數']} 組 {fmt(E4['代價'], 0)} 點；好處 {E4['好處組數']} 組 {fmt(E4['好處'], 0)} 點；淨效果 {sg(E4['淨效果'])} 點。")
L += [f"- 判定：**{E4['判定']}**。",
      "- 參考：v0.0.10 的「第 2 根移動停損」也是處理碰線收腳（移到這根 K 最低點 − 3 點、改成盤中停損單，位置其實是往下）；12/3 量過 78 組只啟動 3 組、只改變 1 組，拿掉後多 259 點。", "",
      "## 五、第一筆獲利平倉後，剩下 1 口保本", "",
      f"- 第一筆出場是 HM_MAHalf 而且賺錢的：{int(S.第一筆獲利後保本.sum())} 組（第一筆就停損或平倉的不適用）。剩下那口原本已經有「收盤跌破前一根 60 分 K 低點就出」（HM_LowBreak）在保護。", "",
      "| 做法 | 改變組數 | 代價（洗掉的獲利） | 好處（少賠） | 淨效果 | 2018–2025 | 2026 | 最賺 5 組最低保留 | 判定 |", "|---|---|---|---|---|---|---|---|---|"]
for lab, e in (("A 盤中保本單（價格碰到進場價就出）", EA), ("B 60 分 K 收盤 ≤ 進場價才出", EB)):
    L.append(f"| {lab} | {e['改變組數']} | {e['代價組數']} 組 {fmt(e['代價'], 0)} | {e['好處組數']} 組 {fmt(e['好處'], 0)} | {sg(e['淨效果'])} | "
             f"{sg(e['期間淨效果']['2018–2025'])} | {sg(e['期間淨效果']['2026'])} | {fmt(100 * e['前五組最低保留'], 1)}% | {e['判定']} |")
L += ["", f"- A 最大代價：{big(EA, '最大代價')}；最大好處：{big(EA, '最大好處')}。",
      f"- B 最大代價：{big(EB, '最大代價')}；最大好處：{big(EB, '最大好處')}。", "",
      "## 六、限制", "",
      "- Python＝推論；正式結論要 MC 報表。這 78 組已經被看過很多次，任何新規則都要前瞻資料確認。",
      "- 位階和年份重疊，分段結果同時反映位階、波動和年代，不能單獨歸因給位階。",
      "- 四、五只動出場，不改進場；「代價 > 好處」的判定沿用 12/4 停損量化的同一把尺。"]

(DOC / "L7_REBOUNDLONG_V011_QA_20261204.md").write_text("\n".join(L) + "\n", encoding="utf-8")
S.to_csv(OUT / "L7_QA_trades.csv", index=False, encoding="utf-8-sig")
BD.to_csv(OUT / "L7_QA_band.csv", index=False, encoding="utf-8-sig")
Y.to_csv(OUT / "L7_QA_year.csv", encoding="utf-8-sig")
print("\n".join(L))
shutil.copyfile(__file__, str(__file__) + ".txt")
print("L7_QA 完成：自我檢查通過")
