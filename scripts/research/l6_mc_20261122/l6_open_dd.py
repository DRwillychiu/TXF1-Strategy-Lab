"""L6 V1.0.0 含持倉最大虧損：Python 逐根 5 分 K 盯市，先用 MC 口徑對 MC 報表「最大策略虧損」-465,600 驗方法，再換算微台 2 口。
用法：set TXF1_MIN_DATA=<1 分 K> 後 python scripts/research/l6_mc_20261122/l6_open_dd.py
"""
import os, sys, datetime as D
sys.path.insert(0, ".")
from txfcore.strategies import s16_s_v1_26 as s16
from txfcore.quotes.history import MC12MinuteSource
from tests.test_l6_v020_clean import REMOVED

PLA = s16.PLA_L6_LIVE
params = {**{k: float(v) for k, v in REMOVED.items()}, **s16.pla_params(PLA)}
END = D.datetime(2026, 11, 21, 5, 0)
bars = s16.aggregate_5m(MC12MinuteSource(os.environ["TXF1_MIN_DATA"], validate=False).stream(), D.datetime(2019, 1, 1), END)
tr = [t for t in s16.run(bars, params, s16.holiday_tail(PLA), settle_shift=s16.settle_shift(PLA)).trades if t.exit_dt]
print("trades", len(tr), "net MC", round(sum(t.net_ntd for t in tr)))

def micro_cost(t):  # 微台 2 口：稅 0.002% 雙邊、手續費每口每邊 12、滑價＝MC 口徑 ÷20（同 l6_stopline_check）
    return (t.entry_px + t.exit_px) * 10 * 0.00002 * 2 + 12 * 2 * 2

def curve(mode, unit, open_cost="both"):
    """unit='mc' 大台2口(200×2)；'micro' 微台2口(10×2)。mode: close＝收盤盯市；hl＝高點算虧、低點算峰。回傳 (平倉MDD, 含持倉MDD, 發生日)"""
    bpv = 200 * 2 if unit == "mc" else 10 * 2
    k = 1 if unit == "mc" else 1 / 20
    closed = 0.0; peak = 0.0; mdd = 0.0; when = None; cpk = 0.0; cmdd = 0.0
    ti = 0; open_t = None
    for b in bars:
        while ti < len(tr) and tr[ti].entry_dt <= b.dt and open_t is None:
            open_t = tr[ti]; ti += 1
        if open_t is not None:
            t = open_t
            slip = (t.entry_slip + t.exit_slip) if open_cost == "both" else t.entry_slip  # entry＝持倉中只扣進場滑價（MC 做法待驗）
            cost = slip * k + (micro_cost(t) / (1 if open_cost == "both" else 2) if unit == "micro" else 0)
            if b.dt >= t.exit_dt:
                closed += t.net_ntd * k - (micro_cost(t) if unit == "micro" else 0)
                open_t = None
                eq_lo = eq_hi = closed
                cpk = max(cpk, closed); cmdd = min(cmdd, closed - cpk)
            else:
                lo_px, hi_px = (b.c, b.c) if mode == "close" else (b.h, b.l)
                eq_lo = closed + (t.entry_px - lo_px) * bpv - cost
                eq_hi = closed + (t.entry_px - hi_px) * bpv - cost
        else:
            eq_lo = eq_hi = closed
        peak = max(peak, eq_hi)
        if eq_lo - peak < mdd: mdd, when = eq_lo - peak, b.dt
    return round(cmdd), round(mdd), when

for unit in ("mc", "micro"):
    for mode in ("close", "hl"):
        for oc in ("both", "entry"):
            print(unit, mode, oc, curve(mode, unit, oc))
