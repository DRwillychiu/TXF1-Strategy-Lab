"""L6 MA 空長週期＋參數最佳化，滾動樣本外判斷（第二輪）。
標準：docs/research/l6_timeframe_20261202/L6_TF_opt_criteria_20261203.md（先寫死，程式啟動核對 SHA）。
Usage: python -X utf8 scripts/research/l6_timeframe_20261202/l6_tf_opt.py "<TXF1 1 分鐘.txt>"
上架組裝檔不改，只換 K 棒週期、BAR_MIN 與網格參數。
"""
import datetime as dt
import hashlib
import math
import statistics as st
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
CRIT = ROOT / "docs/research/l6_timeframe_20261202/L6_TF_opt_criteria_20261203.md"

FASTS = [3, 5, 8, 12, 18, 25]
RATIOS = [2.0, 2.8, 4.0]
SLOPES = [0.0, 0.01, 0.02, 0.035, 0.05]
BAR_KEYS = ["QuickStop_MaxBars", "MaxHoldingBars", "Struct_Lookback", "ATR_Len", "Gap_Scope_Bars", "Gap_KB_Scope_Bars"]
TFS = [5, 10, 15, 30, 60]
START = dt.datetime(2020, 1, 1)
TEST_YEARS = [2022, 2023, 2024, 2025, 2026]
Z, MIN_IS_N = 2.24, 15
EPOCH = dt.datetime(1970, 1, 1)
NB_MIN = "--nb-min" in sys.argv

_cache = {}


def _init(path):
    from txfcore.quotes import fast
    _cache["mins"] = fast.load_minutes(path).between(1190101)


def _bars(n):
    if n not in _cache:
        from txfcore.types.bar5 import Bar5
        b = _cache["mins"].bars(n)
        _cache[n] = [Bar5(EPOCH + dt.timedelta(minutes=int(t)), o, h, l, c, v)
                     for t, o, h, l, c, v in zip(b.ts.tolist(), b.o.tolist(), b.h.tolist(), b.l.tolist(), b.c.tolist(), b.v.tolist())]
    return _cache[n]


def params_for(n, fi, ri, si, mode):
    from txfcore.strategies import l6_macrossshort_v100 as m
    p = m.load_params()
    if (fi, ri, si, mode) != ("base",) * 4:
        f = FASTS[fi]
        p["ZLEMA_Fast"] = float(f); p["ZLEMA_Slow"] = float(round(f * RATIOS[ri])); p["MinSlope_Rate"] = SLOPES[si]
        if mode == "time":
            for k in BAR_KEYS:
                p[k] = float(max(2 if k == "ATR_Len" else 1, round(p[k] * 5 / n)))
    return p


def job(task):
    from txfcore.modules.gates import l6_session
    from txfcore.strategies import l6_macrossshort_v100 as m
    n, fi, ri, si, mode = task
    l6_session.BAR_MIN = n
    tr = m.run(_bars(n), params_for(n, fi, ri, si, mode)).trades
    return task, [(t.entry_dt, t.exit_dt, t.net_ntd) for t in tr if t.exit_dt and t.entry_dt >= START]


def seq_stats(tr):
    eq = pk = mdd = 0.0
    for _, _, x in tr:
        eq += x; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    return len(tr), eq, mdd


def score(tr):
    n, net, mdd = seq_stats(tr)
    return net / max(mdd, 1.0), n, net


def tstat(x):
    return st.mean(x) / (st.stdev(x) / math.sqrt(len(x))) if len(x) > 2 and st.stdev(x) > 0 else 0.0


def neighbors(key):
    fi, ri, si, mode = key
    out = [key]
    for d in (-1, 1):
        if 0 <= fi + d < len(FASTS): out.append((fi + d, ri, si, mode))
        if 0 <= ri + d < len(RATIOS): out.append((fi, ri + d, si, mode))
        if 0 <= si + d < len(SLOPES): out.append((fi, ri, si + d, mode))
    return out


def walk_forward(res):
    """res: {(fi,ri,si,mode): trades}. 回傳 (樣本外交易, 每年挑到的參數)。"""
    oos, picks = [], {}
    for y in TEST_YEARS:
        cut = dt.datetime(y, 1, 1)
        isc = {k: score([t for t in v if t[0] < cut]) for k, v in res.items()}
        best = None
        for k, (sc, n, net) in isc.items():
            if n < MIN_IS_N or net <= 0:
                continue
            # 敏感度（--nb-min，12/3 看結果後加，不列入判決）：相鄰組樣本內不到 15 筆時記 0，避免回撤≈0 的極少筆數組合灌高分數
            nb = [(isc[j][0] if (not NB_MIN or isc[j][1] >= MIN_IS_N) else 0.0) for j in neighbors(k) if j in isc]
            cand = (sum(nb) / len(nb), n)
            if best is None or cand > best[0]:
                best = (cand, k)
        if best is None:
            picks[y] = None
            continue
        k = best[1]; picks[y] = (k, best[0][0])
        oos += [t for t in res[k] if cut <= t[0] < dt.datetime(y + 1, 1, 1)]
    return oos, picks


def desc(k):
    fi, ri, si, mode = k
    return f"{FASTS[fi]}/{round(FASTS[fi] * RATIOS[ri])} 斜率{SLOPES[si]} {'原根數' if mode == 'orig' else '時間換算'}"


def main():
    assert hashlib.sha256(CRIT.read_bytes()).hexdigest().startswith("393cc4c02b909c0b"), "標準檔被改過"
    path = sys.argv[1]
    if NB_MIN:
        print("【敏感度版 --nb-min：不列入判決】")
    tasks = [(5, "base", "base", "base", "base")]
    for n in TFS:
        for mode in (("orig",) if n == 5 else ("orig", "time")):
            tasks += [(n, fi, ri, si, mode) for fi in range(len(FASTS)) for ri in range(len(RATIOS)) for si in range(len(SLOPES))]
    tasks.sort(key=lambda t: t[0])  # 5K 最慢，先送
    with Pool(20, initializer=_init, initargs=(path,)) as pool:
        out = dict(pool.map(job, tasks, chunksize=2))

    base = out.pop((5, "base", "base", "base", "base"))
    g = out[(5, 5, 1, 4, "orig")]  # 25/70、0.05 ＝ 上架值
    assert [t[:2] for t in g] == [t[:2] for t in base] and len(base) == 153, "網格上架點和上架參數不同"
    print(f"第 0 步：網格裡 25/70、斜率 0.05 那組＝上架參數（{len(base)} 筆，2020 起）")
    bdaily = defaultdict(float)
    for _, x_dt, x in base:
        bdaily[x_dt.date()] += x

    print("\n滾動樣本外（每年只用之前的資料挑參數；考試年 2022–2026）")
    verdict = {}
    for n in TFS:
        res = {k[1:]: v for k, v in out.items() if k[0] == n}
        oos, picks = walk_forward(res)
        x = [t[2] for t in oos]
        cnt, net, mdd = seq_stats(oos)
        early = sum(t[2] for t in oos if t[0] < dt.datetime(2025, 1, 1))
        late = sum(t[2] for t in oos if t[0] >= dt.datetime(2025, 1, 1))
        yr = {y: sum(t[2] for t in oos if t[0].year == y) for y in TEST_YEARS}
        pos = sum(1 for v in yr.values() if v > 0)
        ratio = net / mdd if mdd > 0 else float("inf") if net > 0 else 0.0
        tv = tstat(x)
        ok = [tv >= Z, early > 0 and late > 0, pos >= 3, ratio >= 2, cnt >= 30]
        daily = defaultdict(float)
        for _, x_dt, v in oos:
            daily[x_dt.date()] += v
        ks = sorted(set(daily) | set(bdaily))
        try:
            c = st.correlation([daily.get(k, 0.0) for k in ks], [bdaily.get(k, 0.0) for k in ks])
        except st.StatisticsError:
            c = float("nan")
        verdict[n] = all(ok)
        print(f"\n== {n}K {'（陽性對照）' if n == 5 else ''}==")
        for y in TEST_YEARS:
            pk = picks[y]
            print(f"  {y} 挑：{desc(pk[0]) + f'（樣本內高原分數 {pk[1]:.2f}）' if pk else '無合格組合，空手'} → 考試 {yr[y]:,.0f}")
        print(f"  樣本外 {cnt} 筆｜每筆 {st.mean(x) if x else 0:,.0f}｜t {tv:.2f}｜淨利 {net:,.0f}｜2022–24 {early:,.0f}｜2025起 {late:,.0f}"
              f"｜回撤 {mdd:,.0f}｜淨利/回撤 {ratio:.2f}｜正年 {pos}/5｜和 5K 上架版每日相關 {c:.2f}")
        print(f"  t≥{Z} {ok[0]}｜兩段皆正 {ok[1]}｜≥3 年正 {ok[2]}｜淨利/回撤≥2 {ok[3]}｜≥30 筆 {ok[4]} → {'通過' if all(ok) else '不通過'}")
        # 參考（不列入判斷）：全期最佳
        full = sorted(((score(v), k) for k, v in res.items()), key=lambda z: z[0][0], reverse=True)[:3]
        print("  參考・全期（2020 起）淨利/回撤前 3：" + "；".join(f"{desc(k)} {s[1]} 筆 {s[2]:,.0f}（{s[0]:.2f}）" for s, k in full))

    print("\n判決：陽性對照 5K", "通過" if verdict[5] else "不通過", "｜長週期通過：",
          [f"{n}K" for n in TFS[1:] if verdict[n]] or "無")


if __name__ == "__main__":
    main()
