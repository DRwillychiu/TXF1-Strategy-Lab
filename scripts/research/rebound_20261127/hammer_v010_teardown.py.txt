"""Hammer_Long v0.0.10 候選參數的逆向拆解：把每個缺點用數字量出來（只描述，不選參數）。
先跑：hammer_v010_opt_check.py（產生 hammer_v010/optcheck/candidate/）
執行（在專案根目錄，約 2 分鐘）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v010_teardown.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt"
預期最後一行：TEARDOWN 完成：拆解 19 組，0 組失敗；自我檢查全部通過
輸出：docs/research/rebound_20261127/HAMMER_V010_TEARDOWN_TABLES_20261203.md（全部表格）
     docs/research/rebound_20261127/HAMMER_V010_TEARDOWN_TRADES_20261203.csv（2025–2026 逐筆＋每筆的量測）
     docs/research/rebound_20261127/hammer_v010/teardown/<設定>/
口徑：2 口、扣滑價每口每邊 5 點（限價單不扣）、點數（大台 1 點 200 元）；主要看 2025–2026。

分組門檻（跑之前寫死，2026-12-03，只用來描述，不拿來挑最好的）：
  報酬風險比＝（目標價＋1 − 進場價）÷（進場價 − 停損價）；分 <1、1–2、>=2。
  下引線大小＝下引線 ÷ 收盤價；分 <0.3%、>=0.3%（0.3% 是上午「大反彈」清單用的門檻）。
  每口計畫風險＝進場價 − 停損價；分 <50 點、50–150 點、>150 點。
  波動＝進場前最近 20 個日盤的（最高−最低）÷收盤 平均；用 52 筆的中位數切兩半。
  進場前跌幅＝訊號 K 前 4 根 60 分 K 的收盤跌幅（和程式的 DropPct 同一個算法）；分 <0.5%、0.5–1%、1–2%、>=2%。
  跌破訊號 K 最低點的粗估：直接改成最低點下 1 點 2 口全出，不重跑。
  滑價情境：每口每邊 5、10、15、20、30 點。
  抽樣：固定亂數種子 20261203，重抽 10,000 次。
"""
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
REF = HERE / "hammer_v010_ref.py"
DOC = ROOT / "docs/research/rebound_20261127"
DATA = sys.argv[1]
CAND = dict(KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, FadeDropPct=0.3, WickMult=1.0, UpperMaxRatio=1.0, WaveLen=5,
            TrendLen=40, TrendShift=7, TrendMode=4)
BIG = 1000000.0
JOBS = [
    ("候選（全部條件）", "cand", {}),
    ("拿掉放量", "no_volume", dict(VolMult=0.0)),
    ("拿掉下引線要求", "no_lower", dict(WickMult=0.0)),
    ("拿掉上引線限制", "no_upper", dict(UpperMaxRatio=BIG)),
    ("拿掉整個槌子形狀", "no_hammer", dict(WickMult=0.0, UpperMaxRatio=BIG)),
    ("拿掉趨勢兩項", "no_trend", dict(TrendMode=2)),
    ("趨勢只留均線沒上升", "trend_slope", dict(TrendMode=0)),
    ("趨勢只留不是多頭排列", "trend_align", dict(TrendMode=3)),
    ("拿掉跌幅門檻", "no_drop", dict(FadeDropPct=0.0)),
    ("只做紅 K 槌子", "red_only", dict(CandleColor=1)),
    ("只做黑 K 槌子", "black_only", dict(CandleColor=2)),
    ("只剩「前面在跌」（其餘全拿掉）", "wave_only", dict(VolMult=0.0, WickMult=0.0, UpperMaxRatio=BIG, TrendMode=2,
                                                     FadeDropPct=0.0)),
    ("停損改成盤中碰到就出", "stop_intrabar", dict(StopMode=1)),
    ("拿掉「收破前一根低點」出場", "no_lowbreak", dict(LowBreakFrom=9999)),
    ("拿掉第 2 根移動停損", "no_movestop", dict(MoveBar=9999)),
    ("離清倉不足 60 分也進場", "no_minhold", dict(MinHoldToFlat=0)),
    ("收盤前不清倉", "no_flat", dict(FlatOn=0)),
    ("離清倉不足 120 分不進場", "minhold120", dict(MinHoldToFlat=120)),
    ("離清倉不足 180 分不進場", "minhold180", dict(MinHoldToFlat=180)),
]


def run(job):
    _, name, par = job
    args = [f"{k}={v}" for k, v in {**CAND, **par}.items()]
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(REF), DATA, *args, f"tag=teardown/{name}"],
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode


with ThreadPoolExecutor(max_workers=6) as ex:
    rcs = list(ex.map(run, JOBS))
fails = sum(rc != 0 for rc in rcs)
checks = []  # (名稱, 是否通過)


def load(name):
    t = pd.read_csv(DOC / f"hammer_v010/teardown/{name}/trades.csv", parse_dates=["entry_time", "exit_time"])
    return t


def st(s):
    s = s.reset_index(drop=True)
    n = len(s)
    if n == 0:
        return dict(組數=0, 勝率="—", 合計=0, 每組平均="—", 獲利因子="—", 扣最大一筆=0, 最大回撤=0)
    gp, gl = s[s > 0].sum(), -s[s < 0].sum()
    eq = s.cumsum()
    return dict(組數=n, 勝率=f"{100 * (s > 0).mean():.1f}%", 合計=int(round(s.sum())), 每組平均=round(s.mean(), 1),
                獲利因子=round(gp / gl, 2) if gl > 0 else "—", 扣最大一筆=int(round(s.sum() - s.max())),
                最大回撤=int(round(float((eq.cummax().clip(lower=0) - eq).max()))))


def md(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(out)


SEC = {}

# ---------- T1 拿掉一個條件看差多少 ----------
rows = []
for label, name, _ in JOBS:
    t = load(name)
    a = st(t.net_pts[t.entry_time.dt.year >= 2025])
    b = t.net_pts[(t.entry_time.dt.year >= 2020) & (t.entry_time.dt.year <= 2024)]
    rows.append({"設定": label, **a, "2020–2024 組數": len(b), "2020–2024 合計": int(round(b.sum()))})
T1 = pd.DataFrame(rows)
T1.insert(2, "組數差", T1.組數 - T1.組數.iloc[0])
T1.insert(5, "合計差", T1.合計 - T1.合計.iloc[0])
SEC["T1"] = md(T1)
cand_all = load("cand")
ref_c = pd.read_csv(DOC / "hammer_v010/optcheck/candidate/trades.csv", parse_dates=["entry_time", "exit_time"])
checks.append(("候選重跑和上一份逐筆相同", cand_all.round(6).equals(ref_c.round(6))))

# ---------- 讀 1 分 K ----------
df = pd.read_csv(Path(DATA), skipinitialspace=True)
df.columns = [c.strip("<>") for c in df.columns]
ts = pd.to_datetime(df.Date + " " + df.Time.str[:5], format="%Y/%m/%d %H:%M")
O, H, L, C = (df[c].to_numpy(float) for c in ("Open", "High", "Low", "Close"))
TS = ts.to_numpy()
pos_of = pd.Series(np.arange(len(ts)), index=ts)
gap = np.diff(TS).astype("timedelta64[m]").astype(int)
sess_last = np.empty(len(TS), dtype=int)  # 每一分鐘所屬那一盤的最後一根位置
last = len(TS) - 1
for i in range(len(TS) - 1, -1, -1):
    if i < len(TS) - 1 and gap[i] > 60:
        last = i
    sess_last[i] = last

# 日盤每日振幅（進場前最近 20 個日盤）
mod = ts.dt.hour * 60 + ts.dt.minute
dmask = (mod > 525) & (mod <= 825)
dd = pd.DataFrame({"d": ts[dmask].dt.date, "h": H[dmask], "l": L[dmask], "c": C[dmask], "t": ts[dmask]})
day = dd.groupby("d").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"), t=("t", "max"))
day["rng"] = 100 * (day.h - day.l) / day.c
day["vol20"] = day.rng.rolling(20).mean()
day = day.dropna().sort_values("t")

# 60 分 K（和對照版同一種切法：一盤一盤、每 60 分一根）
sess_id = np.concatenate([[0], np.cumsum(gap > 60)])
modv = mod.to_numpy()
el = np.where((modv > 525) & (modv <= 825), modv - 525, np.where(modv > 900, modv - 900, modv + 1440 - 900))
bars = pd.DataFrame({"k": sess_id * 1000 + (el - 1) // 60, "t": TS, "c": C}).groupby("k", sort=True).agg(t=("t", "last"), c=("c", "last"))
bar_end, bar_close = bars.t.to_numpy(), bars.c.to_numpy()
bar_ok = 0

# ---------- 2025–2026 逐筆量測 ----------
t = cand_all[cand_all.entry_time.dt.year >= 2025].reset_index(drop=True)
legs = pd.read_csv(DOC / "hammer_v010/teardown/cand/exit_legs.csv", parse_dates=["entry_time", "time"])
legs = legs[legs.entry_time.dt.year >= 2025]
rec = []
stop_ok = 0
for _, r in t.iterrows():
    i0 = int(pos_of[r.entry_time])
    i1 = int(pos_of[r.exit_time])
    sb = (ts >= r.entry_time - pd.Timedelta(minutes=60)) & (ts <= r.entry_time - pd.Timedelta(minutes=1))
    so, sh, sl, sc = O[sb][0], H[sb].max(), L[sb].min(), C[sb][-1]
    body, lw, uw = abs(sc - so), min(so, sc) - sl, sh - max(so, sc)
    stop_ok += int(np.floor(min(so, sc) - lw * 0.3333333) == r.stop)
    lg = legs[legs.entry_time == r.entry_time]
    risk = r.entry - r.stop
    reward = r.target + 1 - r.entry
    lo_hold = min(L[i0:i1].min() if i1 > i0 else r.entry, lg.price.min())
    hi_hold = max(H[i0:i1].max() if i1 > i0 else r.entry, lg.price.max())
    e = sess_last[i0]
    hi_sess = H[i0:e + 1].max()
    hi_after = H[i1:e + 1].max() if e >= i1 else np.nan
    names = "+".join(lg.name.str.replace("HM_", "").tolist())
    mkt_qty = int(lg.qty[lg.name != "HM_Target"].sum())
    v = day.vol20[day.t < r.entry_time]
    half = lg.name.iloc[0] == "HM_MAHalf"
    k = int(np.searchsorted(bar_end, np.datetime64(r.entry_time), side="left")) - 1  # 訊號 K 在 60 分 K 序列的位置
    bar_ok += int(bar_close[k] == sc and bar_end[k] < np.datetime64(r.entry_time))
    drop = 100 * (bar_close[k - 5] - bar_close[k - 1]) / bar_close[k - 5]
    broke = lo_hold < sl
    rec.append(dict(進場時間=r.entry_time, 進場價=r.entry, 停損價=r.stop, 目標價=r.target, 出場時間=r.exit_time,
                    出場方式=names, 毛利點=r.gross_pts, 淨利點=r.net_pts, 市價出場口數=mkt_qty,
                    訊號K實體=body, 訊號K下引線=lw, 訊號K上引線=uw, 下引線佔收盤pct=round(100 * lw / sc, 3),
                    每口計畫風險=risk, 每口目標距離=reward, 報酬風險比=round(reward / risk, 2) if risk > 0 else np.nan,
                    持倉最大浮虧每口=r.entry - lo_hold, 持倉最大浮盈每口=hi_hold - r.entry,
                    進場到收盤最大浮盈每口=hi_sess - r.entry, 出場後到收盤最高價=hi_after,
                    持倉分鐘=int((r.exit_time - r.entry_time).total_seconds() // 60),
                    夜盤=not (8 <= r.entry_time.hour <= 13), 進場前20日盤平均振幅pct=round(float(v.iloc[-1]), 3),
                    訊號K最低=sl, 持倉中跌破訊號K最低=broke, 進場前跌幅pct=round(drop, 3),
                    第一口每口賺=(lg.price.iloc[0] - r.entry) if half else np.nan,
                    第二口低於進場價=bool(half and lg.price.iloc[-1] < r.entry),
                    目標口每口賺=(lg.price.iloc[-1] - r.entry) if lg.name.iloc[-1] == "HM_Target" else np.nan))
m = pd.DataFrame(rec)
m.to_csv(DOC / "HAMMER_V010_TEARDOWN_TRADES_20261203.csv", index=False, encoding="utf-8-sig")
checks.append(("52 筆的停損價都能從訊號 K 重算出來", stop_ok == len(m)))
checks.append(("52 筆的訊號 K 都在 60 分 K 序列裡對得上", bar_ok == len(m)))
checks.append(("2025–2026 是 52 組、合計 8,697 點", len(m) == 52 and round(m.淨利點.sum()) == 8697))
s = m.淨利點


def grp(key, order=None):
    g = []
    for k, x in m.groupby(key, sort=False):
        g.append({"分組": k, **st(x.淨利點)})
    out = pd.DataFrame(g)
    if order:
        out["分組"] = pd.Categorical(out["分組"], order, ordered=True)
        out = out.sort_values("分組")
        out["分組"] = out["分組"].astype(str)
    return out[["分組", "組數", "勝率", "合計", "每組平均", "扣最大一筆"]]


# ---------- T2 賺賠結構 ----------
win, loss = s[s > 0], s[s <= 0]
top5 = s.sort_values(ascending=False).head(5).sum()
T2 = pd.DataFrame([
    {"項目": "賺錢的組數／合計／平均", "數字": f"{len(win)} 組／{win.sum():.0f}／{win.mean():.0f}"},
    {"項目": "賠錢的組數／合計／平均", "數字": f"{len(loss)} 組／{loss.sum():.0f}／{loss.mean():.0f}"},
    {"項目": "賺錢中位數／賠錢中位數", "數字": f"{win.median():.0f}／{loss.median():.0f}"},
    {"項目": "最大 5 筆合計（佔全部獲利）", "數字": f"{top5:.0f}（{100 * top5 / s.sum():.0f}%）"},
    {"項目": "其餘 47 筆合計", "數字": f"{s.sum() - top5:.0f}"},
    {"項目": "持倉分鐘中位數（賺／賠）", "數字": f"{m.持倉分鐘[s > 0].median():.0f}／{m.持倉分鐘[s <= 0].median():.0f}"},
])
SEC["T2"] = md(T2)

# ---------- T3 出場方式 ----------
SEC["T3"] = md(grp("出場方式").sort_values("合計", ascending=False))

# ---------- T4 停損實際賠多少 ----------
full_stop = m[m.出場方式.isin(["CloseStop", "LowBreak", "Stop", "Flat", "Invalid"]) & (m.淨利點 <= 0)].copy()
cs = m[m.出場方式 == "CloseStop"].copy()
cs["實賠每口"] = -cs.毛利點 / 2
cs["倍數"] = cs.實賠每口 / cs.每口計畫風險
later_entry = int((cs.出場後到收盤最高價 > cs.進場價).sum())
later_tgt = int((cs.出場後到收盤最高價 > cs.目標價).sum())
T4 = pd.DataFrame([
    {"項目": "整筆被「收盤跌破停損」出場的組數", "數字": len(cs)},
    {"項目": "每口計畫風險（進場價−停損價）中位數／最大", "數字": f"{cs.每口計畫風險.median():.0f}／{cs.每口計畫風險.max():.0f} 點"},
    {"項目": "每口實際賠（不含滑價）中位數／最大", "數字": f"{cs.實賠每口.median():.0f}／{cs.實賠每口.max():.0f} 點"},
    {"項目": "實際賠 ÷ 計畫風險 中位數／最大", "數字": f"{cs.倍數.median():.2f}／{cs.倍數.max():.2f} 倍"},
    {"項目": "實際賠超過計畫風險 2 倍的組數", "數字": int((cs.倍數 > 2).sum())},
    {"項目": "出場後同一盤又漲回進場價之上", "數字": f"{later_entry} 組（{100 * later_entry / max(1, len(cs)):.0f}%）"},
    {"項目": "出場後同一盤漲過目標價", "數字": f"{later_tgt} 組"},
    {"項目": "52 筆裡持倉中最大浮虧每口 中位數／最大", "數字": f"{m.持倉最大浮虧每口.median():.0f}／{m.持倉最大浮虧每口.max():.0f} 點"},
])
SEC["T4"] = md(T4)

# ---------- T5 進場當下的報酬風險比、下引線大小、計畫風險 ----------
m["報酬風險比分組"] = np.where(m.報酬風險比 < 1, "小於 1", np.where(m.報酬風險比 < 2, "1 到 2", "2 以上"))
m["下引線分組"] = np.where(m.下引線佔收盤pct < 0.3, "下引線小於 0.3%", "下引線 0.3% 以上")
m["風險分組"] = np.where(m.每口計畫風險 < 50, "每口風險小於 50 點", np.where(m.每口計畫風險 <= 150, "50 到 150 點", "大於 150 點"))
SEC["T5a"] = md(grp("報酬風險比分組", ["小於 1", "1 到 2", "2 以上"]))
SEC["T5b"] = md(grp("下引線分組", ["下引線小於 0.3%", "下引線 0.3% 以上"]))
SEC["T5c"] = md(grp("風險分組", ["每口風險小於 50 點", "50 到 150 點", "大於 150 點"]))
T5d = pd.DataFrame([
    {"項目": "每口計畫風險 最小／中位數／最大", "數字": f"{m.每口計畫風險.min():.0f}／{m.每口計畫風險.median():.0f}／{m.每口計畫風險.max():.0f} 點"},
    {"項目": "下引線 最小／中位數／最大", "數字": f"{m.訊號K下引線.min():.0f}／{m.訊號K下引線.median():.0f}／{m.訊號K下引線.max():.0f} 點"},
    {"項目": "實體 最小／中位數／最大", "數字": f"{m.訊號K實體.min():.0f}／{m.訊號K實體.median():.0f}／{m.訊號K實體.max():.0f} 點"},
    {"項目": "報酬風險比 最小／中位數／最大", "數字": f"{m.報酬風險比.min():.2f}／{m.報酬風險比.median():.2f}／{m.報酬風險比.max():.2f}"},
    {"項目": "一進場就無效（馬上市價出場）的組數／合計", "數字": f"{int((m.出場方式 == 'Invalid').sum())} 組／{m.淨利點[m.出場方式 == 'Invalid'].sum():.0f} 點"},
])
SEC["T5d"] = md(T5d)

# ---------- T6 實拿多少 ----------
m["實拿每口"] = m.毛利點 / 2
w = m[m.淨利點 > 0]
T6 = pd.DataFrame([
    {"項目": "賺錢單：進場到當盤收盤的最大浮盈每口（中位數）", "數字": f"{w.進場到收盤最大浮盈每口.median():.0f} 點"},
    {"項目": "賺錢單：實拿每口（中位數）", "數字": f"{w.實拿每口.median():.0f} 點"},
    {"項目": "賺錢單：實拿合計 ÷ 最大浮盈合計", "數字": f"{100 * w.實拿每口.sum() / w.進場到收盤最大浮盈每口.sum():.0f}%"},
    {"項目": "全部 52 筆：最大浮盈每口超過 300 點的組數", "數字": int((m.進場到收盤最大浮盈每口 >= 300).sum())},
    {"項目": "其中最後是賠錢的組數", "數字": int(((m.進場到收盤最大浮盈每口 >= 300) & (m.淨利點 <= 0)).sum())},
    {"項目": "先出一半的組數／剩下那口沒到目標價的組數", "數字": f"{int(m.出場方式.str.startswith('MAHalf').sum())}／"
                                                         f"{int(m.出場方式.str.startswith('MAHalf').sum() - (m.出場方式 == 'MAHalf+Target').sum())}"},
    {"項目": "先出一半之後、剩下那口出場價低於進場價的組數", "數字": int(m.第二口低於進場價.sum())},
    {"項目": "第一口（均線出一半）每口賺 中位數", "數字": f"{m.第一口每口賺[m.出場方式.str.startswith('MAHalf')].median():.0f} 點"},
    {"項目": "到目標價那口 每口賺 中位數", "數字": f"{m.目標口每口賺.dropna().median():.0f} 點"},
])
SEC["T6"] = md(T6)

# ---------- T7 日夜盤與進場時段 ----------
m["盤別"] = np.where(m.夜盤, "夜盤", "日盤")
hr = m.進場時間.dt.hour
m["時段"] = np.where(~m.夜盤, "日盤 08:45–13:45", np.where((hr >= 15) & (hr <= 20), "夜盤 15:00–21:00",
                   np.where((hr >= 21) | (hr == 0), "夜盤 21:00–01:00", "夜盤 01:00–05:00")))
SEC["T7"] = md(grp("時段", ["日盤 08:45–13:45", "夜盤 15:00–21:00", "夜盤 21:00–01:00", "夜盤 01:00–05:00"]))

# ---------- T8 波動高低 ----------
med = m.進場前20日盤平均振幅pct.median()
m["波動"] = np.where(m.進場前20日盤平均振幅pct >= med, f"振幅 {med:.2f}% 以上（較高的一半）", f"振幅低於 {med:.2f}%（較低的一半）")
m["波動短"] = np.where(m.進場前20日盤平均振幅pct >= med, "波動較高的一半", "波動較低的一半")
SEC["T8"] = md(grp("波動"))
yr = []
for y in (2025, 2026):
    d = day[pd.to_datetime(day.t).dt.year == y]
    c0 = C[(ts.dt.year == y).to_numpy()]
    yr.append({"年度": y, "日盤平均振幅": f"{d.rng.mean():.2f}%", "年初價": int(c0[0]), "年底價（2026 到 12/2）": int(c0[-1]),
               "指數漲跌": f"{100 * (c0[-1] / c0[0] - 1):.1f}%",
               "策略組數": int((m.進場時間.dt.year == y).sum()), "策略合計": int(round(m.淨利點[m.進場時間.dt.year == y].sum()))})
SEC["T8b"] = md(pd.DataFrame(yr))

# ---------- T9 滑價 ----------
rows = []
for sl in (5, 10, 15, 20, 30):
    ns = m.毛利點 - sl * (2 + m.市價出場口數)
    rows.append({"每口每邊滑價": f"{sl} 點", **{k: v for k, v in st(ns).items() if k in ("合計", "獲利因子", "扣最大一筆")}})
T9 = pd.DataFrame(rows)
SEC["T9"] = md(T9)
checks.append(("滑價 5 點重算等於原本的 8,697 點", int(T9.合計.iloc[0]) == 8697))
sides = int((2 + m.市價出場口數).sum())
SEC["T9b"] = f"52 組共 {sides} 口次市價成交；每多 1 點滑價少 {sides} 點。打平的滑價＝每口每邊 {m.毛利點.sum() / sides:.1f} 點。"

# ---------- T10 抽樣 ----------
rng = np.random.default_rng(20261203)
arr = s.to_numpy()
tot = rng.choice(arr, size=(10000, len(arr)), replace=True).sum(axis=1)
mon = m.groupby(m.進場時間.dt.strftime("%Y-%m")).淨利點.sum().to_numpy()
totm = rng.choice(mon, size=(10000, len(mon)), replace=True).sum(axis=1)
T10 = pd.DataFrame([
    {"抽法": "一筆一筆重抽（52 筆）", "合計的 5%～95% 範圍": f"{np.percentile(tot, 5):.0f}～{np.percentile(tot, 95):.0f}",
     "合計小於等於 0 的機率": f"{100 * (tot <= 0).mean():.1f}%"},
    {"抽法": f"一個月一個月重抽（{len(mon)} 個月）", "合計的 5%～95% 範圍": f"{np.percentile(totm, 5):.0f}～{np.percentile(totm, 95):.0f}",
     "合計小於等於 0 的機率": f"{100 * (totm <= 0).mean():.1f}%"},
])
SEC["T10"] = md(T10)

# ---------- T11 停損後又彈 ----------
SEC["T11"] = f"2025–2026 被整筆停損（收盤跌破）的 {len(cs)} 組裡，出場後同一盤又漲回進場價之上的有 {later_entry} 組；漲過目標價的有 {later_tgt} 組。"

# ---------- T12 小槌子和低波動是不是同一批 ----------
ct = pd.crosstab(m.下引線分組, m.波動短, values=m.淨利點, aggfunc=["count", "sum"]).fillna(0).round(0).astype(int)
ct.columns = [f"{b}｜{'組數' if a == 'count' else '合計'}" for a, b in ct.columns]
SEC["T12"] = md(ct.reset_index().rename(columns={"下引線分組": "分組"}))

# ---------- T13 進場前跌多少 ----------
m["跌幅分組"] = np.where(m.進場前跌幅pct < 0.5, "跌不到 0.5%", np.where(m.進場前跌幅pct < 1, "0.5% 到 1%",
                     np.where(m.進場前跌幅pct < 2, "1% 到 2%", "2% 以上")))
SEC["T13"] = md(grp("跌幅分組", ["跌不到 0.5%", "0.5% 到 1%", "1% 到 2%", "2% 以上"]))

# ---------- T14 持倉中跌破訊號 K 最低點 ----------
bk = m[m.持倉中跌破訊號K最低]
alt = m.毛利點.copy()
alt[m.持倉中跌破訊號K最低] = -2 * (m.進場價 - (m.訊號K最低 - 1))[m.持倉中跌破訊號K最低]
alt_net = alt - 5 * (2 + np.where(m.持倉中跌破訊號K最低, 2, m.市價出場口數))
T14 = pd.DataFrame([
    {"項目": "持倉中曾跌破訊號 K 最低點的組數", "數字": len(bk)},
    {"項目": "其中最後賺錢的組數", "數字": int((bk.淨利點 > 0).sum())},
    {"項目": "這些組的實際合計", "數字": f"{bk.淨利點.sum():.0f} 點"},
    {"項目": "粗估：跌破最低點 1 點就 2 口全出，這些組的合計", "數字": f"{alt_net[m.持倉中跌破訊號K最低].sum():.0f} 點"},
    {"項目": "粗估：52 組合計／扣最大一筆／最大一筆虧損", "數字": f"{alt_net.sum():.0f}／{alt_net.sum() - alt_net.max():.0f}／{alt_net.min():.0f} 點"},
    {"項目": "現況：最大一筆虧損", "數字": f"{s.min():.0f} 點"},
])
SEC["T14"] = md(T14) + "\n\n粗估的算法：把這些組直接改成「在訊號 K 最低點下 1 點全部出場」，沒有重跑，也沒有考慮跳空和先出一半的先後；只能看方向。"

# ---------- T15 抱到清倉的 ----------
fl = m[m.出場方式 == "Flat"][["進場時間", "出場時間", "每口計畫風險", "持倉最大浮虧每口", "進場到收盤最大浮盈每口", "淨利點"]].copy()
for c_ in ("每口計畫風險", "持倉最大浮虧每口", "進場到收盤最大浮盈每口", "淨利點"):
    fl[c_] = fl[c_].round(0).astype(int)
SEC["T15"] = md(fl.sort_values("淨利點"))

# ---------- T16 逐年（2020 起）----------
rows = []
for y in range(2020, 2027):
    d = day[pd.to_datetime(day.t).dt.year == y]
    c0 = C[(ts.dt.year == y).to_numpy()]
    x = cand_all.net_pts[cand_all.entry_time.dt.year == y]
    rows.append({"年度": y, "指數漲跌": f"{100 * (c0[-1] / c0[0] - 1):.1f}%", "日盤平均振幅": f"{d.rng.mean():.2f}%",
                 "組數": len(x), "勝率": f"{100 * (x > 0).mean():.1f}%", "合計": int(round(x.sum())),
                 "扣最大一筆": int(round(x.sum() - x.max()))})
SEC["T16"] = md(pd.DataFrame(rows))

# ---------- T17 換成金額 ----------
mdd = st(s)["最大回撤"]
rows = []
for label, pts in (("最大一筆虧損", -s.min()), ("最大回撤", mdd), ("持倉中最大浮虧（2 口）", 2 * m.持倉最大浮虧每口.max())):
    rows.append({"項目": label, "點數（2 口）": int(round(pts)), "大台 2 口（1 點 200 元）": f"{pts * 200:,.0f} 元",
                 "微台 2 口（1 點 10 元）": f"{pts * 10:,.0f} 元", "微台佔 15 萬": f"{100 * pts * 10 / 150000:.1f}%"})
SEC["T17"] = md(pd.DataFrame(rows))

# ---------- T18 換月（結算日 15:00 起換成下個月合約）----------
sd = pd.to_datetime(pd.read_csv(DOC / "hammer_v010/teardown/cand/settle_days.csv").settle_day)
sd = sd[sd.dt.year >= 2025]
near = pd.Series(False, index=m.index)
for d_ in sd:
    near |= (m.進場時間 >= d_ + pd.Timedelta(hours=15)) & (m.進場時間 <= d_ + pd.Timedelta(days=1, hours=13, minutes=45))
tsd = pd.Series(ts.dt.normalize().to_numpy())
gaps_s, gaps_n = [], []
for i in np.where(gap > 60)[0]:
    if modv[i] <= 825 and modv[i + 1] > 900 and ts[i].year >= 2025:      # 日盤收 → 當天夜盤開
        g_ = 100 * abs(O[i + 1] - C[i]) / C[i]
        (gaps_s if ts[i].normalize() in set(sd) else gaps_n).append(g_)
T18 = pd.DataFrame([
    {"項目": "2025–2026 結算日天數", "數字": len(sd)},
    {"項目": "日盤收盤到夜盤開盤的跳動 中位數：結算日／平常日", "數字": f"{np.median(gaps_s):.2f}%／{np.median(gaps_n):.2f}%"},
    {"項目": "結算日 15:00 到隔天 13:45 進場的組數／合計", "數字": f"{int(near.sum())} 組／{m.淨利點[near].sum():.0f} 點"},
])
SEC["T18"] = md(T18)

out = ["# Hammer_Long v0.0.10 候選參數｜逆向拆解的全部表格（程式產生，2026-12-03）", "",
       "口徑：2 口、扣滑價每口每邊 5 點、點數；沒特別寫就是 2025–2026 的 52 組。全部是 Python 數字。", ""]
titles = dict(T1="T1 拿掉一個條件看差多少", T2="T2 賺賠結構", T3="T3 依出場方式", T4="T4 停損實際賠多少",
              T5a="T5a 依進場當下的報酬風險比", T5b="T5b 依下引線大小", T5c="T5c 依每口計畫風險", T5d="T5d 進場當下的數字範圍",
              T6="T6 實拿多少", T7="T7 依進場時段", T8="T8 依進場前的波動", T8b="T8b 兩年的行情", T9="T9 滑價加大",
              T9b="T9b 滑價打平點", T10="T10 重抽 10,000 次", T11="T11 停損後又彈", T12="T12 小槌子和低波動是不是同一批",
              T13="T13 依進場前跌幅（前 4 根 60 分 K 的跌幅）", T14="T14 持倉中跌破訊號 K 最低點", T15="T15 整筆抱到清倉的 9 組",
              T16="T16 逐年（候選參數，2020 起）", T17="T17 換成金額", T18="T18 換月前後")
for k, title in titles.items():
    out += [f"## {title}", "", SEC[k], ""]
(DOC / "HAMMER_V010_TEARDOWN_TABLES_20261203.md").write_text("\n".join(out), encoding="utf-8")
shutil.copyfile(Path(__file__), Path(str(Path(__file__)) + ".txt"))
print("\n".join(out))
for name, ok in checks:
    print("自我檢查：", name, "→", "通過" if ok else "不通過")
allok = all(ok for _, ok in checks)
print(f"TEARDOWN 完成：拆解 {len(JOBS)} 組，{fails} 組失敗；自我檢查{'全部通過' if allok else '有不通過'}")
