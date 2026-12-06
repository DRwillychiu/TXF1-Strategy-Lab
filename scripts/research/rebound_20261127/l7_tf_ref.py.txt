"""L7_ReboundLong 降週期研究版（Willy 12/5「7 組全跑」；設計 docs/research/rebound_20261127/L7_TF_REDUCTION_RESEARCH_20261205.md 第 4、6 節）。
複製凍結的 l7_v0012_ref.py（凍結檔不動），只改「什麼時候判斷進場、用哪根 K 判斷」；出場全部照 v0.0.12（60 分 K）。
  SigMode 0＝原本（60 分 K 收盤判斷，逐筆＝v0.0.12）。
  SigMode 1＝訊號用另一組 K 棒：SigTF 分鐘、起點位移 SigOff 分鐘（盤別開盤起算）。下跌波、趨勢、量比、目標、停損全用這組 K 棒，
          回看根數依時間換算（×60÷SigTF），% 門檻照舊。C＝SigTF 30／15；D＝SigTF 60、SigOff 15／30／45（開收盤留短 K）。
  SigMode 2＝槌子用 1 分 K 組成的視窗，下跌波、趨勢、目標照舊用已收盤的 60 分 K：
          WinSched 1＝A 滾動 60 分：每分鐘（開盤滿 60 分鐘起）用最近 60 分鐘判斷。
          WinSched 2＝回歸檢查：只在 60 分 K 收盤那一分鐘判斷（應＝v0.0.12）。
          WinSched 3＝B 盤中提前：60 分 K 收盤照判斷，另外在每根第 EarlyN 分鐘用「目前為止」判斷。
          量比＝視窗量 ÷ 前 VolLen 個同盤別、同一結束時間、同長度視窗量的中位數。同一波下跌只進一次（波＝連續下跌的 60 分 K）。
結果另存 docs/research/rebound_20261127/l7_tf/<tag>/；trades.csv 多 sig_time（判斷那一分鐘）、sig_kind、sig_low、wave 欄。
以下是 l7_exit_ref.py（＝l7_v0012_ref.py）的原說明：
L7_ReboundLong 出場研究版（12/4 Willy 三項：第一口獲利後保本、停損改用 1 分 K、訊號降週期）。
複製 l7_stop_ref.py，再加 3 個預設關閉的輸入（凍結的 hammer_v011_ref.py 不動）：
  BEMode    第一口（均線出場那口）平倉後，剩下的口數保本。0＝關；1＝停在進場價；2＝整組不賠，停在 2×進場價 − 第一口出場價。
  BECheck   保本怎麼出：1＝1 分 K 收盤 ≤ 保本價，下一分鐘開盤市價全出（HM_BEc）；2＝盤中停損單，碰到就出（HM_BEs）；3＝60 分 K 收盤 ≤ 保本價，下一分鐘開盤市價全出（HM_BE60）。
  BEProfit  1＝第一口出場價 > 進場價才啟動（Willy「平倉賺錢後」）；0＝不管賺賠都啟動（只用來和舊輸入 BE2 對帳）。
停損改用 1 分 K 用既有輸入：StopTF=1（1 分 K 收盤 ≤ 停損線）、StopMode=1（盤中停損單）、StopFrac=1（停損線移到槌子最低點）。
新輸入全部關閉時，逐筆和 l7_stop_ref.py／v0.0.11 相同。結果另存 docs/research/rebound_20261127/l7_exit/<tag>/。
以下是 l7_stop_ref.py 的原說明：
L7_ReboundLong 停損研究版（複製 l7_atr_blind_ref.py，再加 4 個預設關閉的停損輸入；凍結的 hammer_v011_ref.py 不動）。
協定：docs/research/rebound_20261127/HAMMER_V012_STOP_PROTOCOL_DRAFT_20261204.md（防線①–④）。
  CapATR        防線① 盤中安全網：持倉中掛停損單在 floor(進場價 − CapATR × 訊號 ATR14)，全部口數。0＝關。委託名 HM_Net。
  CapSlip       HM_Net 成交的滑價（每口每邊點數），預設 5；壓力測試用 20。
  StopTF        防線③ 破線後的主動防線：每根 StopTF 分 K（盤別開盤起算）收盤 ≤ 停損線，下一分鐘開盤市價全出。0＝關。委託名 HM_TFStop。
  TimeStopBars  防線④ 時間停損：進場後第 N 根 60 分 K 收盤仍低於進場價，下一分鐘開盤市價全出。0＝關。委託名 HM_TimeStop。
新輸入全部關閉時，逐筆和 hammer_v011_ref.py 完全相同（回歸檢查）。結果另存 docs/research/rebound_20261127/l7_stop/<tag>/。
以下是 l7_atr_blind_ref.py 的原說明：
L7_ReboundLong 門檻 ATR 化研究版（複製 hammer_v011_ref.py，加 3 個預設關閉的新輸入；凍結的 hammer_v011_ref.py 不動）。
  WickATR  訊號 K 下引線 >= WickATR × ATR 才算槌子。0＝關。
  DropATR  前 WaveLen 根到前 1 根的收盤跌幅點數 > DropATR × ATR 才算下跌波。0＝關。
  ATRLen   ATR 根數：訊號 K 在內的 60 分 K 平均真實區間，預設 14。
新輸入全部關閉時，逐筆和 hammer_v011_ref.py 完全相同（l7_atr_blind_run.py 做回歸檢查）。
結果另存 docs/research/rebound_20261127/l7_atr_blind/<tag>/；trades.csv 多 4 欄：atr、lw_pts、drop_pts、sig_close。
以下是 hammer_v011_ref.py 的原說明：
Hammer_Long v0.0.11 的 Python 對照版（由 hammer_v010_ref.py 加上 5 個預設關閉的新輸入產生）。
新輸入全部用預設值（關閉）時，逐筆和 hammer_v010_ref.py 完全相同。
  MinWickPct  訊號 K 下引線 ÷ 訊號 K 收盤價 >= X% 才算槌子。0＝關。
  VolaMinPct  進場前最近 VolaLen 個已收盤日盤的（最高−最低）÷收盤 平均 >= X% 才進場。0＝關。
  ReEntryMax  被「收盤跌破停損」出場後，同一波下跌裡可以再進場的次數。0＝關。
  CapPts      持倉中掛停損單在 進場價 − X 點（全部口數）。0＝關。委託名 HM_Cap。
  BE2         均線出場那口成交後，剩下的口數掛停損單在進場價。0＝關。委託名 HM_BE。
以下是 v0.0.10 的說明：
Hammer_Long v0.0.10 的 Python 對照版（由 hammer_v009_ref.py 加上 VolMode 3 產生）。
VolMode 1、2 的結果和 hammer_v009_ref.py 完全相同（v0.0.9 已和 MC 報表逐筆核對）。
VolMode 3＝本根量 ÷ 前 VolLen 根「同一盤別、同一個時段位置」的 60 分 K 成交量中位數 >= VolMult；
  例：16:00 收盤那根，和前 VolLen 個交易日 16:00 收盤那根比；只用之前的資料；同時段不足 VolLen 根時不出訊號。
和 MC 程式的一個差別（不影響進場）：結算日日盤最後一根（13:30 收）在這裡和平常 13:45 那根算同一時段，
  MC 是分開算；但當盤最後一根本來就不進場。
只讀原始資料，結果另存 docs/research/rebound_20261127/hammer_v011/<tag>/。
執行（在專案根目錄）：
  python -I -X utf8 scripts/research/rebound_20261127/hammer_v011_ref.py "C:/Users/WILLY CHIU/Downloads/TXF1 1 分鐘.txt" KeyMode=0 VolMode=3 VolLen=20 VolMult=1.5 tag=key0_slot20x1.5
預期最後一行：輸出： ...hammer_v011\<tag>
口徑：2 口、扣滑價每口每邊 5 點（限價單不扣）、點數。
"""
import sys
from collections import deque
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
         DayEnd=1345, NightEnd=500, BlockMinutes=60, DayStart=845, NightStart=1500,
         MinWickPct=0.0, VolaLen=20, VolaMinPct=0.0, ReEntryMax=0, CapPts=0.0, BE2=0, WickATR=0.0, DropATR=0.0, ATRLen=14, CapATR=0.0, CapSlip=5.0, StopTF=0, TimeStopBars=0,
         BEMode=0, BECheck=1, BEProfit=1, SigMode=0, SigTF=60, SigOff=0, WinSched=1, EarlyN=30, tag="default")
for a in sys.argv[2:]:
    k, v = a.split("=", 1)
    P[k] = v if k == "tag" else float(v) if isinstance(P[k], float) else int(v)
SLIP = 5.0
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/research/rebound_20261127/l7_tf" / str(P["tag"])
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

# ---- L7 降週期：新模式只支援 v0.0.12 用到的設定，其他設定一律擋下（避免默默算錯）----
SM = P["SigMode"]
if SM in (1, 2):
    assert P["KeyMode"] == 0 and P["VolMode"] == 3 and P["VolaMinPct"] == 0 and P["WickATR"] == 0 \
        and P["DropATR"] == 0 and P["CapATR"] == 0 and P["ReEntryMax"] == 0, "降週期模式只支援 v0.0.12 的設定"
assert SM in (0, 1, 2)
KS = 60 // P["SigTF"] if SM == 1 else 1
if SM == 1:
    assert P["SigTF"] in (15, 30, 60) and 0 <= P["SigOff"] < P["SigTF"]
LK = (P["WaveLen"] * KS, P["TrendLen"] * KS, P["TrendShift"] * KS, P["AlignS"] * KS, P["AlignM"] * KS,
      P["AlignL"] * KS, P["TargetLen"] * KS)
NEED_S = max(LK[1] + LK[2], P["VolLen"], LK[0], P["MALen"] * KS, LK[6]) + 1
if P["TrendMode"] >= 3:
    NEED_S = max(NEED_S, LK[5] + 1)


def ctx_eval(c, hi, lk):
    """下跌波、趨勢、目標（和原本 new 區塊同一算法、同一加總順序）。c(j)、hi(j)：j≥1＝槌子之前已收盤的 K 棒。"""
    W, TL, TS, AS, AM, AL, TG = lk
    down = c(1) < c(W)
    drop = 100 * (c(W) - c(1)) / c(W) if c(W) > 0 else 0.0
    t_now = sum(c(j) for j in range(1, TL + 1))
    t_old = sum(c(j + TS) for j in range(1, TL + 1))
    tm = P["TrendMode"]
    ma_s = sum(c(j) for j in range(1, AS + 1)) / AS
    ma_m = sum(c(j) for j in range(1, AM + 1)) / AM
    ma_l = sum(c(j) for j in range(1, AL + 1)) / AL
    aligned = ma_s > ma_m > ma_l
    trend_ok = (tm == 2 or (tm == 0 and t_now <= t_old) or (tm == 1 and t_now > t_old)
                or (tm == 3 and not aligned) or (tm == 4 and t_now <= t_old and not aligned))
    ok = down and drop > P["FadeDropPct"] and trend_ok
    return down, ok, max(hi(j) for j in range(1, TG + 1)), c(W) - c(1)


def ham_eval(fo, fh, fl, fc, fv, vbase):
    """槌子與量比（和原本同一算法）。回傳 (成立, 停損線, 下引線點數)。"""
    vr = fv / vbase if vbase > 0 else 0.0
    body = abs(fc - fo)
    lw = min(fo, fc) - fl
    uw = fh - max(fo, fc)
    cc = P["CandleColor"]
    color_ok = cc == 0 or (cc == 1 and fc > fo) or (cc == 2 and fc < fo)
    ham = (body >= P["MinBody"] and color_ok and lw >= P["WickMult"] * body
           and uw <= P["UpperMaxRatio"] * body
           and (P["MaxLowerWick"] <= 0 or lw <= P["MaxLowerWick"])
           and (P["MinWickPct"] <= 0 or lw * 100 >= P["MinWickPct"] * fc))
    return ham and vr >= P["VolMult"], float(np.floor(min(fo, fc) - lw * P["StopFrac"])), lw


def vol_base(sv):
    """前 VolLen 個量的中位數（和原本 slot_base 同算法）；不足 VolLen 個回 0（不出訊號）。"""
    nn = P["VolLen"]
    if len(sv) < nn:
        return 0.0
    w3 = sorted(list(sv)[-nn:])
    return (w3[nn // 2 - 1] + w3[nn // 2]) / 2 if nn % 2 == 0 else w3[(nn + 1) // 2 - 1]


class Series:
    """訊號用 K 棒（SigMode 1）：和原本 Data2 同一切法（盤別開盤起算、最後一分鐘缺時下一分鐘才收），可位移起點。"""

    def __init__(self, tf, off):
        self.tf, self.off = tf, off
        self.o, self.h, self.l, self.c, self.v = [], [], [], [], []
        self.bcount, self.key = 0, None
        self.bo = self.bh = self.bl = self.bc = self.bv = 0.0
        self.blast, self.bsid, self.late = False, None, 0

    def _close(self):
        self.o.append(self.bo); self.h.append(self.bh); self.l.append(self.bl); self.c.append(self.bc); self.v.append(self.bv)
        self.bcount = 0

    def step(self, i, sess_, el_, slen_, stype_):
        k = (el_ - 1 - self.off) // self.tf
        end = min(self.off + (k + 1) * self.tf, slen_)
        key = (sess_, k)
        new_, last_, sid_ = False, None, None
        if self.bcount > 0 and key != self.key:
            self._close()
            new_, last_, sid_ = True, self.blast, self.bsid
            self.late += 1
        if self.bcount == 0:
            self.bo, self.bh, self.bl, self.bv, self.key = O[i], H[i], L[i], 0.0, key
            self.bsid = (stype_, k)
        self.bh, self.bl, self.bc = max(self.bh, H[i]), min(self.bl, L[i]), C[i]
        self.bv += V[i]
        self.bcount += 1
        self.blast = end >= slen_
        if not new_ and el_ >= end:
            self._close()
            new_, last_, sid_ = True, self.blast, self.bsid
        return new_, last_, sid_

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
slot_hist = {}
b_sid = f_sid = None
slot_base = 0.0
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
# v0.0.11
b_day = f_day = None
day_run = False
day_date = None
day_h = day_l = day_c = 0.0
vola_hist = []          # 已收盤日盤的振幅 %，最後一個＝最新
vola_now = float("nan")
re_used = 0
sig_wick = sig_vola = float("nan")
sig_atr = sig_lw = sig_drop = sig_close = float("nan")
sig_re = False
# L7 停損研究：防線③ 的 TF 分 K 狀態
tf_prev_key = None
tf_prev_end = True
tf_prev_close = 0.0
# L7 降週期狀態
wave_id = None                       # 60 分 K 的下跌波編號（＝這一波第一根下跌 K 的 hist_n）
used_wave = None                     # SigMode 2：已進場的那一波
sig_time = sig_kind = sig_wave = None
sig_low = float("nan")
late_now = False
SB = Series(P["SigTF"], P["SigOff"]) if SM == 1 else None
s_hist, s_slot = 0, {}
s_down = s_was_down = s_used = False
rw, rw_sess, rw_v = deque(), None, 0.0   # SigMode 2：本盤別最近 60 分鐘的 1 分 K
r_hist = {}                          # SigMode 2：(盤別, 結束分鐘, 視窗長度) → 量
ctx_cache = (None, None)
n_roll_eval = 0


def exit_leg(i, name, px, q, slip):
    global pos, cur
    pos -= q
    if name == "HM_MAHalf":
        cur["p1"] = px                       # L7 出場研究：第一口出場價（保本用）
    cur["legs"].append((name, px, q, slip))
    legs.append(dict(entry_time=cur["entry_time"], name=name, time=TSL[i], price=px, qty=q, left=pos))
    if pos == 0:
        gross = sum((p - cur["entry"]) * qq for _, p, qq, _ in cur["legs"])
        cost = SLIP * P["EntryQty"] + sum(s * qq for _, _, qq, s in cur["legs"])
        trades.append(dict(entry_time=cur["entry_time"], entry=cur["entry"], exit_time=TSL[i],
                           exits="+".join(f"{n}x{qq}" for n, _, qq, _ in cur["legs"]),
                           gross_pts=gross, net_pts=gross - cost, stop=cur.get("stop"), target=cur.get("target"),
                           wick_pct=cur.get("wick_pct"), vola20=cur.get("vola20"), reentry=cur.get("reentry"),
                           atr=cur.get("atr"), lw_pts=cur.get("lw_pts"), drop_pts=cur.get("drop_pts"), sig_close=cur.get("sig_close"),
                           sig_time=cur.get("sig_time"), sig_kind=cur.get("sig_kind"), sig_low=cur.get("sig_low"),
                           wave=cur.get("wave")))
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
                exit_leg(i, name, min(o, px), pos, P["CapSlip"] if name == "HM_Net" else SLIP)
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
    late_now = False
    if bcount > 0 and ckey != block_key:       # 上一根最後一分鐘缺：這一根才看到
        d2o.append(b_o); d2h.append(b_h); d2l.append(b_l); d2c.append(b_c); d2v.append(b_v)
        f_last = b_last
        f_sid = b_sid
        f_day = b_day
        new, bcount = True, 0
        late_n += 1
        late_now = True
    if bcount == 0:
        b_o, b_h, b_l, b_v, block_key = O[i], H[i], L[i], 0.0, ckey
        b_sid = ("D" if DS < mod <= DE else "N", slot)
    b_h, b_l, b_c = max(b_h, H[i]), min(b_l, L[i]), C[i]
    b_day = DTE[i]
    b_v += V[i]
    bcount += 1
    b_last = slot_end >= slen
    if not new and el >= slot_end:
        d2o.append(b_o); d2h.append(b_h); d2l.append(b_l); d2c.append(b_c); d2v.append(b_v)
        f_last = b_last
        f_sid = b_sid
        f_day = b_day
        new, bcount = True, 0

    # ---- L7 降週期：訊號 K 棒（SigMode 1）、本盤別 1 分 K 視窗（SigMode 2）----
    stype = "D" if DS < mod <= DE else "N"
    s_new = False
    if SM == 1:
        s_new, s_last, s_sid = SB.step(i, sess, el, slen, stype)
    if SM == 2:
        if sess != rw_sess:
            rw.clear()
            rw_sess, rw_v = sess, 0.0
        rw.append((el, i))
        rw_v += V[i]
        while rw[0][0] <= el - 60:
            rw_v -= V[rw.popleft()[1]]

    # ---- L7 停損研究：防線③ 的 TF 分 K（盤別開盤起算，時間＝結束時間；最後一分鐘缺時，下一分鐘才看到）----
    tf_end_now = tf_late = False
    tf_late_close = 0.0
    if P["StopTF"] > 0:
        TF = P["StopTF"]
        tf_key = sess * 100000 + (el - 1) // TF
        tf_end_now = el % TF == 0
        tf_late = tf_prev_key is not None and tf_key != tf_prev_key and not tf_prev_end
        tf_late_close = tf_prev_close
        tf_prev_key, tf_prev_end, tf_prev_close = tf_key, tf_end_now, C[i]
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
            cur["wick_pct"], cur["vola20"], cur["reentry"] = sig_wick, sig_vola, sig_re
            cur["atr"], cur["lw_pts"], cur["drop_pts"], cur["sig_close"] = sig_atr, sig_lw, sig_drop, sig_close
            cur["sig_time"], cur["sig_kind"], cur["sig_low"], cur["wave"] = sig_time, sig_kind, sig_low, sig_wave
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
        sv = slot_hist.setdefault(f_sid, [])
        nn = P["VolLen"]
        if len(sv) >= nn:
            w3 = sorted(sv[-nn:])
            slot_base = (w3[nn // 2 - 1] + w3[nn // 2]) / 2 if nn % 2 == 0 else w3[(nn + 1) // 2 - 1]
        else:
            slot_base = 0.0
        sv.append(d2v[-1])
        # v0.0.11：日盤振幅。日盤的 60 分 K 累計當天最高最低；換日或進到夜盤時結算一天。
        if f_sid[0] == "D":
            if not day_run or f_day != day_date:
                if day_run:
                    vola_hist.append(100 * (day_h - day_l) / day_c)
                day_run, day_date, day_h, day_l = True, f_day, d2h[-1], d2l[-1]
            else:
                day_h, day_l = max(day_h, d2h[-1]), min(day_l, d2l[-1])
            day_c = d2c[-1]
        elif day_run:
            vola_hist.append(100 * (day_h - day_l) / day_c)
            day_run = False
        VL = P["VolaLen"]
        if len(vola_hist) >= VL:
            vola_now = sum(vola_hist[-1 - j] for j in range(VL)) / VL   # 從最新往回加，和 MC 同順序
        else:
            vola_now = float("nan")
        vola_ok = P["VolaMinPct"] <= 0 or (len(vola_hist) >= VL and vola_now >= P["VolaMinPct"])
        if hist_n > NEED:
            c = lambda j: d2c[-1 - j]  # noqa: E731  c(0)＝剛收盤那根，c(1)＝前一根
            f_o, f_h, f_l, f_c, f_v = d2o[-1], d2h[-1], d2l[-1], d2c[-1], d2v[-1]
            mean_s = sum(c(j) for j in range(P["MALen"])) / P["MALen"]
            W = P["WaveLen"]
            down = c(1) < c(W)
            if not down or not was_down:
                used = False
                re_used = 0
            if down and not was_down:            # L7 降週期：下跌波編號
                wave_id = hist_n
            elif not down:
                wave_id = None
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
            vbase = med if P["VolMode"] == 1 else slot_base if P["VolMode"] == 3 else sum(vw) / n
            vr = f_v / vbase if vbase > 0 else 0.0
            body = abs(f_c - f_o)
            lw = min(f_o, f_c) - f_l
            uw = f_h - max(f_o, f_c)
            AL = P["ATRLen"]   # L7：訊號 K 在內的 AL 根 60 分 K 平均真實區間
            atr = sum(max(d2h[-1 - j], d2c[-2 - j]) - min(d2l[-1 - j], d2c[-2 - j]) for j in range(AL)) / AL
            cc = P["CandleColor"]
            color_ok = cc == 0 or (cc == 1 and f_c > f_o) or (cc == 2 and f_c < f_o)
            ham = (body >= P["MinBody"] and color_ok and lw >= P["WickMult"] * body
                   and uw <= P["UpperMaxRatio"] * body
                   and (P["MaxLowerWick"] <= 0 or lw <= P["MaxLowerWick"])
                   and (P["MinWickPct"] <= 0 or lw * 100 >= P["MinWickPct"] * f_c)
                   and (P["WickATR"] <= 0 or lw >= P["WickATR"] * atr))
            c_stop = float(np.floor(min(f_o, f_c) - lw * P["StopFrac"]))
            c_tgt = max(d2h[-1 - j] for j in range(1, P["TargetLen"] + 1))
            sig = (down and drop > P["FadeDropPct"] and trend_ok and ham and vr >= P["VolMult"] and key_ok
                   and vola_ok and (P["DropATR"] <= 0 or (c(W) - c(1)) > P["DropATR"] * atr))
            if pos > 0:
                held += 1
                if not exit_flat and code == 0:
                    if f_c <= active_stop:
                        code = 2
                        if re_used < P["ReEntryMax"]:      # v0.0.11：同一波可以再進一次
                            used = False
                            re_used += 1
                    elif held >= P["LowBreakFrom"] and f_c <= d2l[-2]:
                        code = 3
                    elif P["TimeStopBars"] > 0 and held == P["TimeStopBars"] and f_c < cur["entry"]:
                        code = 5                                   # L7 停損研究：防線④ 時間停損
                    else:
                        if held == P["MoveBar"] and f_l <= wick_stop and f_c > wick_stop:
                            active_stop, stop_moved = f_l - P["MoveOffset"], True
                        if tail and P["TailMode"] == 1 and f_c < mean_s:
                            code = 4
                        if not tail and f_c > mean_s:
                            tail = True
                            if pos > P["HalfQty"]:
                                half = True
            elif SM == 0 and sig and not used and not f_last and not no_entry and not too_late:
                wick_stop = active_stop = c_stop
                target = c_tgt
                used = True
                sig_time, sig_kind, sig_low, sig_wave = TSL[i], "std60", f_l, wave_id
                sig_wick = 100 * lw / f_c
                sig_vola = vola_now
                sig_re = re_used > 0
                sig_atr, sig_lw, sig_drop, sig_close = atr, lw, c(W) - c(1), f_c
                orders.append(("mkt", "HM_Entry", P["EntryQty"]))
        was_down = down

    # ---- L7 降週期 SigMode 1：訊號 K 棒收盤時判斷（下跌波、趨勢、量比、目標、停損都用這組 K 棒）----
    if SM == 1 and s_new:
        s_hist += 1
        sv = s_slot.setdefault(s_sid, [])
        s_base = vol_base(sv)
        sv.append(SB.v[-1])
        if s_hist > NEED_S:
            s_down, ctx_ok, s_tgt, s_drop = ctx_eval(lambda j: SB.c[-1 - j], lambda j: SB.h[-1 - j], LK)
            if not s_down or not s_was_down:
                s_used = False
            if pos == 0 and ctx_ok and not s_used and not s_last and not no_entry and not too_late:
                ok_h, s_stop, s_lw = ham_eval(SB.o[-1], SB.h[-1], SB.l[-1], SB.c[-1], SB.v[-1], s_base)
                if ok_h:
                    wick_stop = active_stop = s_stop
                    target = s_tgt
                    s_used = True
                    sig_wick = 100 * s_lw / SB.c[-1]
                    sig_vola, sig_re = vola_now, False
                    sig_atr, sig_lw, sig_drop, sig_close = float("nan"), s_lw, s_drop, SB.c[-1]
                    sig_time, sig_kind, sig_low, sig_wave = TSL[i], f"s{P['SigTF']}o{P['SigOff']}", SB.l[-1], None
                    orders.append(("mkt", "HM_Entry", P["EntryQty"]))
        s_was_down = s_down

    # ---- L7 降週期 SigMode 2：槌子用 1 分 K 視窗；下跌波、趨勢、目標用已收盤的 60 分 K ----
    if SM == 2:
        ws = P["WinSched"]
        wins = []
        if ws == 1 and el >= 60:
            wins = [60]
        elif ws == 2 and el % 60 == 0:
            wins = [60]
        elif ws == 3 and el % 60 == 0:
            wins = [60]
        elif ws == 3 and el % 60 == P["EarlyN"]:
            wins = [P["EarlyN"]]
        for wl in wins:
            fv = rw_v if wl == 60 else sum(V[j] for e_, j in rw if e_ > el - wl)
            hq = r_hist.setdefault((stype, el, wl), deque(maxlen=P["VolLen"]))
            if pos == 0 and not no_entry and not too_late and el < slen:
                ontime = new and not late_now          # 60 分 K 剛好在這一分鐘收盤
                sft = 1 if ontime else 0
                if hist_n + (0 if ontime else 1) > NEED:
                    ck = (len(d2c), sft)
                    if ctx_cache[0] != ck:
                        ctx_cache = (ck, ctx_eval(lambda j: d2c[-j - sft], lambda j: d2h[-j - sft], LK))
                    r_down, r_ok, r_tgt, r_drop = ctx_cache[1]
                    if ontime:
                        assert r_down == down, "60 分 K 收盤時，視窗的下跌波必須等於原本的下跌波"
                        cand = wave_id
                    else:
                        cand = wave_id if (down and wave_id is not None) else hist_n + 1
                    if r_ok and cand != used_wave:
                        n_roll_eval += 1
                        sub = [j for e_, j in rw if e_ > el - wl]
                        fo, fh, fl, fc = O[sub[0]], max(H[j] for j in sub), min(L[j] for j in sub), C[i]
                        ok_h, r_stop, r_lw = ham_eval(fo, fh, fl, fc, fv, vol_base(hq))
                        if ok_h:
                            wick_stop = active_stop = r_stop
                            target = r_tgt
                            used_wave = cand
                            sig_wick = 100 * r_lw / fc
                            sig_vola, sig_re = vola_now, False
                            sig_atr, sig_lw, sig_drop, sig_close = float("nan"), r_lw, r_drop, fc
                            sig_time, sig_kind, sig_low, sig_wave = TSL[i], f"win{wl}", fl, cand
                            orders.append(("mkt", "HM_Entry", P["EntryQty"]))
            hq.append(fv)

    # L7 停損研究：防線③（TF 分 K 收盤 ≤ 停損線；進場那一分鐘不算）
    tf_exit = (P["StopTF"] > 0 and pos > 0 and was_long and not exit_flat and code == 0
               and ((tf_end_now and C[i] <= active_stop) or (tf_late and tf_late_close <= active_stop)))
    # L7 出場研究：第一口獲利平倉後保本
    be_lvl = None
    p1_ok = cur is not None and cur.get("p1") is not None and (P["BEProfit"] == 0 or cur["p1"] > cur["entry"])
    if P["BEMode"] > 0 and pos > 0 and p1_ok:
        be_lvl = cur["entry"] if P["BEMode"] == 1 else 2 * cur["entry"] - cur["p1"]
    be_close = C[i] if P["BECheck"] == 1 else (d2c[-1] if P["BECheck"] == 3 and new else None)
    be_exit = (be_lvl is not None and be_close is not None and was_long and not exit_flat and code == 0
               and not tf_exit and be_close <= be_lvl)
    if pos > 0:
        if exit_flat or code in (1, 2, 3, 5) or tf_exit or be_exit:
            exit_sent = True
        if exit_flat:
            orders.append(("mkt", "HM_Flat", None))
        elif code:
            orders.append(("mkt", {1: "HM_Invalid", 2: "HM_CloseStop", 3: "HM_LowBreak", 4: "HM_MAExit", 5: "HM_TimeStop"}[code], None))
        elif tf_exit:
            orders.append(("mkt", "HM_TFStop", None))
        elif be_exit:
            orders.append(("mkt", "HM_BEc" if P["BECheck"] == 1 else "HM_BE60", None))
        else:
            if half:
                orders.append(("mkt", "HM_MAHalf", P["HalfQty"]))
            if P["StopMode"] == 1 or stop_moved:
                orders.append(("stp", "HM_Stop", None, active_stop))
            if P["CapPts"] > 0:
                orders.append(("stp", "HM_Cap", None, cur["entry"] - P["CapPts"]))
            if P["CapATR"] > 0:                                    # L7 停損研究：防線① 盤中安全網
                orders.append(("stp", "HM_Net", None, float(np.floor(cur["entry"] - P["CapATR"] * cur["atr"]))))
            if P["BE2"] == 1 and tail and not half and pos <= P["EntryQty"] - P["HalfQty"]:
                orders.append(("stp", "HM_BE", None, cur["entry"]))
            if be_lvl is not None and P["BECheck"] == 2:
                orders.append(("stp", "HM_BEs", None, be_lvl))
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

tr = pd.DataFrame(trades)
lg = pd.DataFrame(legs)
if tr.empty:
    tr = pd.DataFrame(columns=["entry_time", "entry", "exit_time", "exits", "gross_pts", "net_pts", "stop", "target",
                               "wick_pct", "vola20", "reentry"])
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
print(f"降週期：SigMode {SM}｜SigTF {P['SigTF']}｜SigOff {P['SigOff']}｜WinSched {P['WinSched']}｜EarlyN {P['EarlyN']}｜"
      f"視窗槌子判斷 {n_roll_eval} 次｜訊號 K 晚一分鐘才收 {SB.late if SB else 0} 次｜NEED_S {NEED_S}｜LK {LK}")
print("出場方式（次數）：", lg.name.value_counts().to_dict())
stops = lg[lg.name.isin(["HM_CloseStop", "HM_Stop", "HM_Trail", "HM_LowBreak", "HM_Invalid", "HM_Flat", "HM_Cap", "HM_BE", "HM_Net", "HM_TFStop", "HM_TimeStop", "HM_BEc", "HM_BEs", "HM_BE60"])]
ok = bool((stops.left == 0).all())
print(f"清倉檢查 13:44／04:59 共 {check_n} 次，持倉不為零：{len(flat_fail)} 次", flat_fail[:5])
print(f"結算日 {len(settle_days)} 天｜13:00 檢查 {settle_check_n} 次｜結算日 13:00 起持倉不為零：{len(settle_fail)} 次", settle_fail[:5])
pd.DataFrame({"settle_day": settle_days}).to_csv(OUT / "settle_days.csv", index=False)
print(f"市價全出後下一分鐘檢查 {exit_check_n} 次，持倉不為零：{len(exit_fail)} 次", exit_fail[:5])
print("全部停損出場都出清：" + ("通過" if ok else "不通過"))
print("輸出：", OUT)
