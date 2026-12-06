"""Hammer_Long_v0.0.3 的 Python 對照版：逐根 1 分 K 照 .txt 的邏輯走，用來確認
(1) 2000–2026 每年都有交易；(2) 所有停損類出場都一次出清全部口數。
只讀原始資料，結果另存 docs/research/rebound_20261127/hammer_v003/。

執行（在專案根目錄）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v003_ref.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt
  可加參數覆蓋預設，例：StopMode=1 CandleColor=0 tag=stop1
預期：印出逐年筆數表，最後一行「全部停損出場都出清：通過」。

成交假設（照 MC，IOG 關閉）：
- 每根 K 收盤算一次，下的單在下一根成交；市價單＝下一根開盤。
- 停損單：開盤已在停損價下＝開盤成交，否則碰到停損價成交。
- 限價賣單：開盤已在限價上＝開盤成交，否則碰到限價成交。
- 同一根同時碰到停損與限價：開盤離高點近＝先走高點再走低點，否則先低後高（MC 預設路徑）。
- 成本口徑同 MC 報表：滑價每口每邊 5 點（限價單不計），手續費 0。
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

P = dict(BlockMinutes=60, CandleColor=2, WickMult=2.0, UpperMaxRatio=1.0, MaxLowerWick=0.0,
         TrendMode=0, FadeDropPct=0.37632523647990723, VolMult=1.5, StopMode=0,
         SessionExitMode=0, ResearchEntrySlip=5, DayStart=845, DayEnd=1345,
         NightStart=1500, NightEnd=500, tag="default")
for a in sys.argv[2:]:
    k, v = a.split("=", 1)
    P[k] = v if k == "tag" else type(P[k])(float(v)) if isinstance(P[k], float) else int(v)
SLIP = 5.0
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/research/rebound_20261127/hammer_v003" / str(P["tag"])
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(Path(sys.argv[1]), skipinitialspace=True)
df.columns = [c.strip("<>") for c in df.columns]
ts = pd.to_datetime(df.Date + " " + df.Time.str[:5], format="%Y/%m/%d %H:%M")
O = df.Open.to_numpy(float).tolist()
H = df.High.to_numpy(float).tolist()
L = df.Low.to_numpy(float).tolist()
C = df.Close.to_numpy(float).tolist()
V = df.TotalVolume.to_numpy(float).tolist()
MK = (ts.astype("int64") // 60_000_000_000).tolist()
MOD = (ts.dt.hour * 60 + ts.dt.minute).tolist()
TSL = ts.tolist()
N = len(O)


def m(hhmm):
    return (hhmm // 100) * 60 + hhmm % 100


DS, DE, NS, NE = m(P["DayStart"]), m(P["DayEnd"]), m(P["NightStart"]), m(P["NightEnd"])
BM = P["BlockMinutes"]

# ---- 狀態 ----
prior_key = 0
sess = 0
block_key = -1
bcount = 0
b_o = b_h = b_l = b_c = b_v = 0.0
b_last = False
hc = [0.0] * 26
hh = [0.0] * 26
hl = [0.0] * 26
hv = [0.0] * 26
hist_n = 0
down = was_down = used = False
wick_stop = active_stop = target = 0.0
held = 0
was_long = False
stop_moved = tail = invalid = False
pos = 0
orders = []            # 本根收盤下、下一根成交的單
trades = []            # 每組進場一列
legs = []              # 每次出場一列
cur = None
late_n = 0


def fill(i):
    """執行上一根收盤下的單，回傳是否有成交。"""
    global pos, cur
    if not orders:
        return
    o, h, l = O[i], H[i], L[i]
    # 市價單先在開盤成交
    for od in [x for x in orders if x[0] == "mkt"]:
        kind, name, qty = od
        if name == "H60Entry":
            if pos == 0:
                pos = 2
                cur = dict(entry_time=TSL[i], entry=o, qty=2, legs=[])
        elif pos > 0:
            q = pos if qty is None else min(qty, pos)
            exit_leg(i, name, o, q, SLIP)
    rest = [x for x in orders if x[0] != "mkt"]
    if pos == 0 or not rest:
        return
    high_first = (h - o) < (o - l)
    seq = ["lmt", "stp"] if high_first else ["stp", "lmt"]
    for kind in seq:
        for od in [x for x in rest if x[0] == kind]:
            if pos == 0:
                return
            _, name, qty, px = od
            if kind == "stp" and l <= px:
                exit_leg(i, name, min(o, px), pos, SLIP)
            if kind == "lmt" and h >= px:
                q = pos if qty is None else min(qty, pos)
                exit_leg(i, name, max(o, px), q, 0.0)


def exit_leg(i, name, px, q, slip):
    global pos, cur
    pos -= q
    cur["legs"].append((name, TSL[i], px, q, slip))
    legs.append(dict(entry_time=cur["entry_time"], name=name, time=TSL[i], price=px, qty=q, left=pos))
    if pos == 0:
        gross = sum((p - cur["entry"]) * qq for _, _, p, qq, _ in cur["legs"])
        cost = SLIP * 2 + sum(s * qq for _, _, _, qq, s in cur["legs"])
        trades.append(dict(entry_time=cur["entry_time"], entry=cur["entry"],
                           exit_time=TSL[i], exits="+".join(f"{n}x{qq}" for n, _, _, qq, _ in cur["legs"]),
                           gross_pts=gross, net_pts=gross - cost,
                           stop=cur["stop"], target=cur["target"]))
        cur = None


for i in range(N):
    fill(i)
    orders = []
    mk, mod = MK[i], MOD[i]
    brk = prior_key > 0 and mk - prior_key > 60
    if brk:
        sess += 1
    if DS < mod <= DE:
        el, slen = mod - DS, DE - DS
    else:
        el = mod - NS if mod > NS else mod + 1440 - NS
        slen = NE + 1440 - NS
    slot = (el - 1) // BM
    slot_end = min((slot + 1) * BM, slen)
    ckey = sess * 1000 + slot
    s_end = el >= slen
    pre_end = el == slen - 1

    new = False
    if bcount > 0 and ckey != block_key:
        f_o, f_h, f_l, f_c, f_v, f_last = b_o, b_h, b_l, b_c, b_v, b_last
        new, bcount = True, 0
        late_n += 1
    if bcount == 0:
        b_o, b_h, b_l, b_v, block_key = O[i], H[i], L[i], 0.0, ckey
    b_h, b_l, b_c = max(b_h, H[i]), min(b_l, L[i]), C[i]
    b_v += V[i]
    bcount += 1
    b_last = slot_end >= slen
    if not new and el >= slot_end:
        f_o, f_h, f_l, f_c, f_v, f_last = b_o, b_h, b_l, b_c, b_v, b_last
        new, bcount = True, 0

    exit_sess, code, half = False, 0, False
    if pos > 0:
        if not was_long:
            held, stop_moved, tail = 0, False, False
            rentry = O[i] + P["ResearchEntrySlip"]
            invalid = O[i] <= wick_stop or target <= rentry
            cur["stop"], cur["target"] = wick_stop, target
        if invalid:
            code = 1
        if P["SessionExitMode"] == 0 and (s_end or brk):
            exit_sess = True
        if P["SessionExitMode"] == 1 and (pre_end or s_end or brk):
            exit_sess = True

    if new:
        if hist_n >= 25:
            mean_s = (f_c + sum(hc[1:5])) / 5
            down = hc[1] < hc[5]
            if not down or not was_down:
                used = False
            drop = 100 * (hc[5] - hc[1]) / hc[5] if hc[5] > 0 else 0.0
            t_now, t_old = sum(hc[1:21]), sum(hc[6:26])
            tm = P["TrendMode"]
            trend_ok = tm == 2 or (tm == 0 and t_now <= t_old) or (tm == 1 and t_now > t_old)
            vw = sorted(hv[1:15])
            med = (vw[6] + vw[7]) / 2
            vr = f_v / med if med > 0 else 0.0
            body = abs(f_c - f_o)
            lw = min(f_o, f_c) - f_l
            uw = f_h - max(f_o, f_c)
            cc = P["CandleColor"]
            color_ok = cc == 0 or (cc == 1 and f_c > f_o) or (cc == 2 and f_c < f_o)
            ham = (body > 0 and color_ok and lw >= P["WickMult"] * body and uw <= P["UpperMaxRatio"] * body
                   and (P["MaxLowerWick"] <= 0 or lw <= P["MaxLowerWick"]))
            c_stop = float(np.floor(min(f_o, f_c) - lw / 3))
            c_tgt = max(hh[1:6])
            sig = down and drop > P["FadeDropPct"] and trend_ok and ham and vr >= P["VolMult"]
            if pos > 0:
                held += 1
                if not exit_sess and code == 0:
                    if f_c <= active_stop:
                        code = 2
                    elif held >= 2 and f_c <= hl[1]:
                        code = 3
                    else:
                        if held == 2 and f_l <= wick_stop and f_c > wick_stop:
                            active_stop, stop_moved = f_l, True
                        if not tail and f_c > mean_s:
                            tail = True
                            if pos == 2:
                                half = True
            elif sig and not used and not f_last:
                wick_stop = active_stop = c_stop
                target = c_tgt
                used = True
                orders.append(("mkt", "H60Entry", 2))
        was_down = down
        hc[2:26], hh[2:26], hl[2:26], hv[2:26] = hc[1:25], hh[1:25], hl[1:25], hv[1:25]
        hc[1], hh[1], hl[1], hv[1] = f_c, f_h, f_l, f_v
        hist_n = min(hist_n + 1, 25)

    if pos > 0:
        if exit_sess:
            orders.append(("mkt", "H60SessExit", None))
        elif code:
            orders.append(("mkt", {1: "H60Invalid", 2: "H60CloseStop", 3: "H60LowBreak"}[code], None))
        else:
            if half:
                orders.append(("mkt", "H60MAHalf", 1))
            if P["StopMode"] == 1 or stop_moved:
                orders.append(("stp", "H60Stop", None, active_stop))
            if tail and (pos == 1 or half):
                orders.append(("lmt", "H60Target", 1, target + 1))
    prior_key = mk
    was_long = pos > 0

tr = pd.DataFrame(trades)
lg = pd.DataFrame(legs)
tr.to_csv(OUT / "trades.csv", index=False, encoding="utf-8-sig")
lg.to_csv(OUT / "exit_legs.csv", index=False, encoding="utf-8-sig")
tr["year"] = pd.to_datetime(tr.entry_time).dt.year
g = tr.groupby("year")
tab = pd.DataFrame({
    "進場組數": g.size(),
    "勝率%": g.net_pts.apply(lambda s: round(100 * (s > 0).mean(), 1)),
    "扣滑價點數合計(2口)": g.net_pts.sum().round(0),
    "每組平均": g.net_pts.mean().round(1),
}).reindex(range(2000, 2027), fill_value=0)
print(f"參數：{ {k: v for k, v in P.items()} }")
print(tab.to_string())
pf = tr.net_pts[tr.net_pts > 0].sum() / max(1e-9, -tr.net_pts[tr.net_pts < 0].sum())
eq = tr.net_pts.cumsum()
mdd = (eq.cummax() - eq).max()
print(f"全期：{len(tr)} 組｜勝率 {100 * (tr.net_pts > 0).mean():.1f}%｜PF {pf:.2f}｜"
      f"平倉權益最大回撤 {mdd:.0f} 點（2 口，大台×200＝{mdd * 200:,.0f} 元）｜晚收的時段 K {late_n} 次")
print("出場方式（次數）：", lg.name.value_counts().to_dict())
stops = lg[lg.name.isin(["H60CloseStop", "H60Stop", "H60LowBreak", "H60Invalid", "H60SessExit"])]
ok = (stops.left == 0).all()
print(f"停損類出場 {len(stops)} 次，出場後剩餘口數全為 0：{'通過' if ok else '不通過'}")
yrs_missing = [y for y in range(2000, 2027) if tab.loc[y, "進場組數"] == 0]
print("沒有交易的年份：", yrs_missing or "無")
print("全部停損出場都出清：" + ("通過" if ok else "不通過"))
print("輸出：", OUT)
