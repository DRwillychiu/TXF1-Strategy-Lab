"""Hammer_Long v0.0.9 逐根稽核：和 hammer_v009_ref.py 同一套邏輯（由它產生，只多了記錄），
每一根 60 分 K 收盤時記下每個進場條件過不過、有沒有進場，再算「如果這根收盤後下一分鐘買進，抱到當盤清倉前最多能漲多少」。
用途：反過來查 2025–2026 哪些大反彈沒有進場、是被哪個條件擋掉。
執行（在專案根目錄，約 15 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v009_baraudit.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt" KeyMode=0 tag=baraudit_key0
預期最後一行：BARAUDIT 完成：N 根 60 分 K，進場 M 次
輸出：docs/research/rebound_20261127/hammer_v009/<tag>/bars.csv（每根 60 分 K 一列）＋ trades.csv
欄位：mfe_pts＝進場價到當盤清倉前最高價的點數；mfe_pct＝占進場價百分比；mae_pts＝到最高點之前最多倒退幾點；
     low_broken＝到最高點之前有沒有跌破這根 K 的最低點。這些是事後才知道的結果，只能用來檢討，不能當進場條件。
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

P = dict(EntryQty=2, HalfQty=1, WaveLen=5, FadeDropPct=0.37632523647990723,
         TrendLen=20, TrendShift=5, TrendMode=4, VolMode=1, VolLen=14, VolMult=1.5,
         CandleColor=0, WickMult=2.0, UpperMaxRatio=1.0, MinBody=1.0, MaxLowerWick=0.0,
         StopFrac=0.3333333, StopMode=0, LowBreakFrom=2, MoveBar=2, MoveOffset=3.0,
         MALen=5, TargetLen=5, TailMode=0, AlignS=5, AlignM=10, AlignL=20,
         TargetMode=1, TrailPricePct=0.5, TrailGivePct=40.0, KeyMode=2, KeyLen=60, KeyBreakBars=3, EntryCheckSlip=5, FlatOn=1,
         DayFlatFrom=1340, DayFlatCheck=1344, NightFlatFrom=455, NightFlatCheck=459,
         SettleOn=1, SettleFlatFrom=1250, SettleFlatCheck=1300, MinHoldToFlat=60,
         DayEnd=1345, NightEnd=500, BlockMinutes=60, DayStart=845, NightStart=1500, tag="default")
for a in sys.argv[2:]:
    k, v = a.split("=", 1)
    P[k] = v if k == "tag" else float(v) if isinstance(P[k], float) else int(v)
SLIP = 5.0
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/research/rebound_20261127/hammer_v009" / str(P["tag"])
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(Path(sys.argv[1]), skipinitialspace=True)
df.columns = [c.strip("<>") for c in df.columns]
ts = pd.to_datetime(df.Date + " " + df.Time.str[:5], format="%Y/%m/%d %H:%M")
O, H, L, C, V = (df[c].to_numpy(float).tolist() for c in ("Open", "High", "Low", "Close", "TotalVolume"))
MK = (ts.astype("int64") // 60_000_000_000).tolist()
MOD = (ts.dt.hour * 60 + ts.dt.minute).tolist()
TSL = ts.tolist()
N = len(O)


def m(hhmm):
    return (hhmm // 100) * 60 + hhmm % 100


DS, DE, NS, NE = m(P["DayStart"]), m(P["DayEnd"]), m(P["NightStart"]), m(P["NightEnd"])
SF, SC = m(P["SettleFlatFrom"]), m(P["SettleFlatCheck"])
DF, DC, NF, NC = m(P["DayFlatFrom"]), m(P["DayFlatCheck"]), m(P["NightFlatFrom"]), m(P["NightFlatCheck"])
BM = P["BlockMinutes"]
NEED = max(P["TrendLen"] + P["TrendShift"], P["VolLen"], P["WaveLen"], P["MALen"], P["TargetLen"]) + 1
if P["TrendMode"] >= 3:
    NEED = max(NEED, P["AlignL"] + 1)
if P["KeyMode"] > 0:
    NEED = max(NEED, P["KeyLen"] + P["KeyBreakBars"] + 2)

# Data2 序列（已收盤的 60 分 K），索引 -1＝最新一根
d2o, d2h, d2l, d2c, d2v = [], [], [], [], []
prior_key = 0
sess = 0
block_key = -1
bcount = 0
b_o = b_h = b_l = b_c = b_v = 0.0
b_last = False
hist_n = 0
down = was_down = used = False
wick_stop = active_stop = target = 0.0
held = 0
was_long = False
stop_moved = tail = invalid = False
hh = 0.0
pos = 0
orders = []
trades, legs = [], []
bars_log = []
cur = None
late_n = 0
flat_fail = []
check_n = 0
cur_day = prev_day = None
settle = False
settle_days, settle_fail, settle_check_n = [], [], 0
exit_sent = False
exit_check_n, exit_fail = 0, []
DOM = ts.dt.day.tolist()
DTE = ts.dt.date.tolist()


def exit_leg(i, name, px, q, slip):
    global pos, cur
    pos -= q
    cur["legs"].append((name, px, q, slip))
    legs.append(dict(entry_time=cur["entry_time"], name=name, time=TSL[i], price=px, qty=q, left=pos))
    if pos == 0:
        gross = sum((p - cur["entry"]) * qq for _, p, qq, _ in cur["legs"])
        cost = SLIP * P["EntryQty"] + sum(s * qq for _, _, qq, s in cur["legs"])
        trades.append(dict(entry_time=cur["entry_time"], entry=cur["entry"], exit_time=TSL[i],
                           exits="+".join(f"{n}x{qq}" for n, _, qq, _ in cur["legs"]),
                           gross_pts=gross, net_pts=gross - cost, stop=cur.get("stop"), target=cur.get("target")))
        cur = None


def fill(i):
    global pos, cur
    o, h, l = O[i], H[i], L[i]
    for od in [x for x in orders if x[0] == "mkt"]:
        _, name, qty = od
        if name == "HM_Entry":
            if pos == 0:
                pos = qty
                cur = dict(entry_time=TSL[i], entry=o, legs=[])
        elif pos > 0:
            exit_leg(i, name, o, pos if qty is None else min(qty, pos), SLIP)
    rest = [x for x in orders if x[0] != "mkt"]
    if pos == 0 or not rest:
        return
    seq = ["lmt", "stp"] if (h - o) < (o - l) else ["stp", "lmt"]
    for kind in seq:
        for _, name, qty, px in sorted([x for x in rest if x[0] == kind], key=lambda x: -x[3]):
            if pos == 0:
                return
            if kind == "stp" and l <= px:
                exit_leg(i, name, min(o, px), pos, SLIP)
            if kind == "lmt" and h >= px:
                exit_leg(i, name, max(o, px), pos if qty is None else min(qty, pos), 0.0)


for i in range(N):
    if orders:
        fill(i)
    orders = []
    mk, mod = MK[i], MOD[i]
    brk = prior_key > 0 and mk - prior_key > 60
    if brk:
        sess += 1
    # ---- Data2：時段範本切 60 分 K ----
    if DS < mod <= DE:
        el, slen = mod - DS, DE - DS
    else:
        el = mod - NS if mod > NS else mod + 1440 - NS
        slen = NE + 1440 - NS
    slot = (el - 1) // BM
    slot_end = min((slot + 1) * BM, slen)
    ckey = sess * 1000 + slot
    new = False
    if bcount > 0 and ckey != block_key:       # 上一根最後一分鐘缺：這一根才看到
        d2o.append(b_o); d2h.append(b_h); d2l.append(b_l); d2c.append(b_c); d2v.append(b_v)
        f_last = b_last
        new, bcount = True, 0
        late_n += 1
    if bcount == 0:
        b_o, b_h, b_l, b_v, block_key = O[i], H[i], L[i], 0.0, ckey
    b_h, b_l, b_c = max(b_h, H[i]), min(b_l, L[i]), C[i]
    b_v += V[i]
    bcount += 1
    b_last = slot_end >= slen
    if not new and el >= slot_end:
        d2o.append(b_o); d2h.append(b_h); d2l.append(b_l); d2c.append(b_c); d2v.append(b_v)
        f_last = b_last
        new, bcount = True, 0

    # ---- 清倉時段 ----
    flat = P["FlatOn"] == 1
    # ---- 結算日：只在日盤 K 棒上判斷；第三個週三＝第一個週三＋14 天 ----
    in_day = DS < mod <= DE
    if in_day and DTE[i] != cur_day:
        prev_day, cur_day = cur_day, DTE[i]
        third = 1 + (2 - cur_day.replace(day=1).weekday()) % 7 + 14
        if prev_day is None:
            settle = cur_day.day == third
        else:
            settle = cur_day.day >= third and (
                (prev_day.year, prev_day.month) != (cur_day.year, cur_day.month) or prev_day.day < third)
        if settle:
            settle_days.append(cur_day)
    st = P["SettleOn"] == 1 and flat and settle and in_day and DTE[i] == cur_day
    in_order = flat and ((DF - 1 <= mod <= DC - 1) or (NF - 1 <= mod <= NC - 1)) or (st and SF - 1 <= mod <= SC - 1)
    is_check = flat and ((DC <= mod <= DE) or (NC <= mod <= NE)) or (st and SC <= mod <= DE)
    no_entry = in_order or is_check
    if st:
        to_flat = SF - mod - 1
    elif in_day:
        to_flat = DF - mod - 1
    elif mod > DE:
        to_flat = NF + 1440 - mod - 1
    else:
        to_flat = NF - mod - 1
    too_late = flat and P["MinHoldToFlat"] > 0 and to_flat < P["MinHoldToFlat"]

    exit_flat, code, half = False, 0, False
    if pos > 0:
        if not was_long:
            held, stop_moved, tail = 0, False, False
            invalid = O[i] <= wick_stop or (P["TargetMode"] == 1 and target <= O[i] + P["EntryCheckSlip"])
            hh = H[i]
            cur["stop"], cur["target"] = wick_stop, target
        hh = max(hh, H[i])
        if invalid:
            code = 1
        if in_order or is_check or (flat and brk):
            exit_flat = True
    if is_check and mod in (DC, NC):
        check_n += 1
        if pos != 0:
            flat_fail.append((TSL[i], pos))

    if st and mod == SC:
        settle_check_n += 1
    if st and mod >= SC and pos != 0:
        settle_fail.append((TSL[i], pos))

    if exit_sent:
        exit_check_n += 1
        if pos != 0:
            exit_flat = True
            exit_fail.append((TSL[i], pos))
    exit_sent = False

    if new:
        hist_n += 1
        if hist_n > NEED:
            c = lambda j: d2c[-1 - j]  # noqa: E731  c(0)＝剛收盤那根，c(1)＝前一根
            f_o, f_h, f_l, f_c, f_v = d2o[-1], d2h[-1], d2l[-1], d2c[-1], d2v[-1]
            mean_s = sum(c(j) for j in range(P["MALen"])) / P["MALen"]
            W = P["WaveLen"]
            down = c(1) < c(W)
            if not down or not was_down:
                used = False
            drop = 100 * (c(W) - c(1)) / c(W) if c(W) > 0 else 0.0
            t_now = sum(c(j) for j in range(1, P["TrendLen"] + 1))
            t_old = sum(c(j + P["TrendShift"]) for j in range(1, P["TrendLen"] + 1))
            tm = P["TrendMode"]
            ma_s = sum(c(j) for j in range(1, P["AlignS"] + 1)) / P["AlignS"]
            ma_m = sum(c(j) for j in range(1, P["AlignM"] + 1)) / P["AlignM"]
            ma_l = sum(c(j) for j in range(1, P["AlignL"] + 1)) / P["AlignL"]
            aligned = ma_s > ma_m > ma_l
            trend_ok = (tm == 2 or (tm == 0 and t_now <= t_old) or (tm == 1 and t_now > t_old)
                        or (tm == 3 and not aligned) or (tm == 4 and t_now <= t_old and not aligned))
            km, KL, KB = P["KeyMode"], P["KeyLen"], P["KeyBreakBars"]
            key_ok = True
            if km == 1:
                sup = min(d2l[-1 - j] for j in range(1, KL + 1))
                key_ok = f_l < sup and f_c > sup
            elif km == 2:
                sup = min(d2l[-1 - j] for j in range(KB + 1, KB + KL + 1))
                key_ok = min(d2c[-1 - j] for j in range(0, KB + 1)) < sup
            vw = sorted(d2v[-1 - j] for j in range(1, P["VolLen"] + 1))
            n = P["VolLen"]
            med = (vw[n // 2 - 1] + vw[n // 2]) / 2 if n % 2 == 0 else vw[(n + 1) // 2 - 1]
            vbase = med if P["VolMode"] == 1 else sum(vw) / n
            vr = f_v / vbase if vbase > 0 else 0.0
            body = abs(f_c - f_o)
            lw = min(f_o, f_c) - f_l
            uw = f_h - max(f_o, f_c)
            cc = P["CandleColor"]
            color_ok = cc == 0 or (cc == 1 and f_c > f_o) or (cc == 2 and f_c < f_o)
            ham = (body >= P["MinBody"] and color_ok and lw >= P["WickMult"] * body
                   and uw <= P["UpperMaxRatio"] * body
                   and (P["MaxLowerWick"] <= 0 or lw <= P["MaxLowerWick"]))
            c_stop = float(np.floor(min(f_o, f_c) - lw * P["StopFrac"]))
            c_tgt = max(d2h[-1 - j] for j in range(1, P["TargetLen"] + 1))
            sig = down and drop > P["FadeDropPct"] and trend_ok and ham and vr >= P["VolMult"] and key_ok
            k2 = None
            if hist_n > 60 + 3 + 2:
                sup2 = min(d2l[-1 - j] for j in range(4, 64))
                k2 = min(d2c[-1 - j] for j in range(0, 4)) < sup2
            bars_log.append(dict(
                idx=i, bar_end=TSL[i], o=f_o, h=f_h, l=f_l, c=f_c, v=f_v, body=body, lower=lw, upper=uw,
                down=down, drop_pct=round(drop, 4), slope_flat=t_now <= t_old, ma_bull=aligned, trend_ok=trend_ok,
                vol_ratio=round(vr, 3), ham=ham, body_ok=body >= P["MinBody"], wick_ok=lw >= P["WickMult"] * body,
                upper_ok=uw <= P["UpperMaxRatio"] * body, key2=k2, sig=sig, used=used, last_bar=f_last,
                no_entry=no_entry, too_late=too_late, in_pos=pos > 0,
                entered=bool(pos == 0 and sig and not used and not f_last and not no_entry and not too_late),
                stop=c_stop, target=c_tgt))
            if pos > 0:
                held += 1
                if not exit_flat and code == 0:
                    if f_c <= active_stop:
                        code = 2
                    elif held >= P["LowBreakFrom"] and f_c <= d2l[-2]:
                        code = 3
                    else:
                        if held == P["MoveBar"] and f_l <= wick_stop and f_c > wick_stop:
                            active_stop, stop_moved = f_l - P["MoveOffset"], True
                        if tail and P["TailMode"] == 1 and f_c < mean_s:
                            code = 4
                        if not tail and f_c > mean_s:
                            tail = True
                            if pos > P["HalfQty"]:
                                half = True
            elif sig and not used and not f_last and not no_entry and not too_late:
                wick_stop = active_stop = c_stop
                target = c_tgt
                used = True
                orders.append(("mkt", "HM_Entry", P["EntryQty"]))
        was_down = down

    if pos > 0:
        if exit_flat or code in (1, 2, 3):
            exit_sent = True
        if exit_flat:
            orders.append(("mkt", "HM_Flat", None))
        elif code:
            orders.append(("mkt", {1: "HM_Invalid", 2: "HM_CloseStop", 3: "HM_LowBreak", 4: "HM_MAExit"}[code], None))
        else:
            if half:
                orders.append(("mkt", "HM_MAHalf", P["HalfQty"]))
            if P["StopMode"] == 1 or stop_moved:
                orders.append(("stp", "HM_Stop", None, active_stop))
            if tail and P["TailMode"] == 0:
                if P["TargetMode"] == 1:
                    orders.append(("lmt", "HM_Target", (pos - P["HalfQty"]) if half else None, target + 1))
                else:
                    if P["TargetMode"] == 2:
                        tstop = float(np.floor(hh * (1 - P["TrailPricePct"] / 100)))
                    else:
                        tstop = float(np.floor(hh - (hh - cur["entry"]) * P["TrailGivePct"] / 100))
                    orders.append(("stp", "HM_Trail", None, tstop))
    prior_key = mk
    was_long = pos > 0

for r in bars_log:
    i0 = r["idx"] + 1
    r["entry_time"] = r["entry_px"] = r["mfe_pts"] = r["mfe_pct"] = r["mae_pts"] = r["low_broken"] = r["peak_time"] = None
    if i0 >= N or MK[i0] - MK[i0 - 1] > 60:
        continue
    e = O[i0]
    hi, lo_run, lo_at_peak, pk = -1e18, 1e18, 1e18, i0
    j = i0
    while j < N:
        if j > i0 and MK[j] - MK[j - 1] > 60:
            break
        md = MOD[j]
        if (DS < md <= DE and md >= DF - 1) or (NF - 1 <= md <= NE):
            break
        lo_run = min(lo_run, L[j])
        if H[j] > hi:
            hi, lo_at_peak, pk = H[j], lo_run, j
        j += 1
    if hi < 0:
        continue
    r.update(entry_time=TSL[i0], entry_px=e, mfe_pts=hi - e, mfe_pct=round(100 * (hi - e) / e, 3),
             mae_pts=e - lo_at_peak, low_broken=lo_at_peak < r["l"], peak_time=TSL[pk])
bl = pd.DataFrame(bars_log).drop(columns=["idx"])
bl.to_csv(OUT / "bars.csv", index=False, encoding="utf-8-sig")
tr = pd.DataFrame(trades)
lg = pd.DataFrame(legs)
if tr.empty:
    tr = pd.DataFrame(columns=["entry_time", "entry", "exit_time", "exits", "gross_pts", "net_pts", "stop", "target"])
    tr.to_csv(OUT / "trades.csv", index=False, encoding="utf-8-sig")
    print("全期：0 組")
    print("輸出：", OUT)
    sys.exit(0)
tr.to_csv(OUT / "trades.csv", index=False, encoding="utf-8-sig")
lg.to_csv(OUT / "exit_legs.csv", index=False, encoding="utf-8-sig")
tr["year"] = pd.to_datetime(tr.entry_time).dt.year
g = tr.groupby("year")
tab = pd.DataFrame({"進場組數": g.size(),
                    "勝率%": g.net_pts.apply(lambda s: round(100 * (s > 0).mean(), 1)),
                    "扣滑價點數": g.net_pts.sum().round(0)}).reindex(range(2000, 2027), fill_value=0)
print("參數：", {k: v for k, v in P.items()})
print(tab.T.to_string())
s = tr.net_pts
pf = s[s > 0].sum() / max(1e-9, -s[s < 0].sum())
eq = s.cumsum()
mdd = (eq.cummax() - eq).max()
ex = s.drop(s.idxmax())
pf_ex = ex[ex > 0].sum() / max(1e-9, -ex[ex < 0].sum())
print(f"全期：{len(tr)} 組｜勝率 {100 * (s > 0).mean():.1f}%｜PF {pf:.2f}｜扣掉最大一筆 PF {pf_ex:.2f}｜"
      f"合計 {s.sum():.0f} 點｜平倉回撤 {mdd:.0f} 點（{P['EntryQty']} 口）｜晚一分鐘才看到的 60 分 K {late_n} 次")
print("出場方式（次數）：", lg.name.value_counts().to_dict())
stops = lg[lg.name.isin(["HM_CloseStop", "HM_Stop", "HM_Trail", "HM_LowBreak", "HM_Invalid", "HM_Flat"])]
ok = bool((stops.left == 0).all())
print(f"清倉檢查 13:44／04:59 共 {check_n} 次，持倉不為零：{len(flat_fail)} 次", flat_fail[:5])
print(f"結算日 {len(settle_days)} 天｜13:00 檢查 {settle_check_n} 次｜結算日 13:00 起持倉不為零：{len(settle_fail)} 次", settle_fail[:5])
pd.DataFrame({"settle_day": settle_days}).to_csv(OUT / "settle_days.csv", index=False)
print(f"市價全出後下一分鐘檢查 {exit_check_n} 次，持倉不為零：{len(exit_fail)} 次", exit_fail[:5])
print("全部停損出場都出清：" + ("通過" if ok else "不通過"))
print("輸出：", OUT)
print(f"BARAUDIT 完成：{len(bl)} 根 60 分 K，進場 {int(bl.entered.sum())} 次")
