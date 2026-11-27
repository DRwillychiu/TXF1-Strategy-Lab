"""L2 V1.1.0（＝v5.12 T12 預設，Reb_On 0）MC 報表 對 Python 逐筆比對（2026-11-22）。

用法：python scripts/research/l2_v512_mccheck_20261122/check.py <MC報表.xlsx> <1分K檔> [輸出.md]
- MC 報表：Willy 11/22 跑的 `TXF1  L2_TrendShort_v1.1.0 策略回測績效報告.xls`（內容是 xlsx，複製成 .xlsx 再讀；原檔不動）
- 1 分 K：Willy 11/21 匯出 `Multichart_9/報價/近月數據/TXF1 1 分鐘.txt`（2000 起，12 欄）
- Python：scripts/research/l2_v5_12_20261116/predict.py 的 L2V512（v5.11 ＋ 三項出場，預設 ＝ .pla）
- 同一根兩張買停損都碰到的先後，跑兩種假設：worst（較差價先）、open（離開盤價近的先）
- 參數：報表「設定」頁的 47 個值，逐一對 .pla Inputs 預設值
Python 結果是推論；MC 報表是答案。
"""
import collections, dataclasses, datetime as dt, os, re, sys
import openpyxl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts", "research", "l2_v5_12_20261116"))
from predict import L2V512, L2TrendShortV511                                              # noqa: E402
from txfcore.engine.fill_mc12 import IntrabarPolicy                     # noqa: E402
from txfcore.instruments.spec import TXF                                # noqa: E402
from txfcore.profiles import mc_compat                                  # noqa: E402
from txfcore.quotes.bars import aggregate_bars                          # noqa: E402
from txfcore.quotes.history import MC12MinuteSource                     # noqa: E402
from txfcore.types.mctime import mc_date_to_date                        # noqa: E402

PLA = os.path.join(ROOT, "strategies", "research", "L2_TrendShort", "L2_v1.1.0", "L2_TrendShort_v1.1.0.pla")
EXIT_ALIAS = {"ENGINE_STOP": "Stop Loss"}


def ts(d_, t):
    return dt.datetime.combine(mc_date_to_date(d_), dt.time(t // 100, t % 100)).strftime("%Y-%m-%d %H:%M")


def read_mc(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = list(wb["交易明細"].iter_rows(values_only=True))
    hdr = next(i for i, r in enumerate(rows) if r and r[0] == "交易編號")
    trades, cur = [], None
    for r in rows[hdr + 1:]:
        if not r or r[2] is None:
            continue
        when = dt.datetime.combine(r[4].date(), r[5]).strftime("%Y-%m-%d %H:%M")
        if str(r[2]).startswith("進入"):
            cur = dict(entry_dt=when, entry_label=r[3], entry_px=float(r[6]), qty=int(r[7]), net=round(float(r[8])))
        else:
            cur.update(exit_dt=when, exit_label=r[3], exit_px=float(r[6]))
            trades.append(cur); cur = None
    sett = {r[0]: r[1] for r in wb["設定"].iter_rows(values_only=True) if r and r[0]}
    return trades, sett


def pla_defaults():
    txt = open(PLA, encoding="ascii").read()
    blk = re.sub(r"\{[^}]*\}", "", txt[txt.index("Inputs:"):])   # 先去註解（註解裡有分號）
    blk = blk[:blk.index(";")]
    return re.findall(r"(\w+)\s*\(\s*([^)]+?)\s*\)", blk)


def norm(v):
    s = str(v).strip().lower()
    try:
        return float(s)
    except ValueError:
        return s


def run_py(b60, pol, first_entry, strat=None):
    res = mc_compat.single_runner(strat or L2V512(), pol).run(b60)
    out = []
    for t in res.trades:
        e = ts(t.entry_date, t.entry_time)
        if e < first_entry:
            continue
        out.append(dict(entry_dt=e, entry_label=t.entry_label, entry_px=float(t.entry_price), qty=int(t.quantity),
                        exit_dt=ts(t.exit_date, t.exit_time), exit_label=EXIT_ALIAS.get(t.exit_label, t.exit_label),
                        exit_px=float(t.exit_price), net=round(t.net_ntd(TXF))))
    return out


KEY = ("entry_dt", "entry_label", "entry_px", "exit_dt", "exit_label", "exit_px", "net")
key = lambda t: tuple(t[k] for k in KEY)


def stats(tr):
    eq = pk = mdd = 0; yr = collections.defaultdict(lambda: [0, 0])
    for t in sorted(tr, key=lambda x: x["exit_dt"]):
        eq += t["net"]; pk = max(pk, eq); mdd = max(mdd, pk - eq)
        yr[t["exit_dt"][:4]][0] += 1; yr[t["exit_dt"][:4]][1] += t["net"]
    return len(tr), eq, mdd, dict(sorted(yr.items()))


def main(mc_path, data_path, out_path=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    L = []
    p = lambda *a: (print(*a), L.append(" ".join(str(x) for x in a)))
    mc, sett = read_mc(mc_path)
    st = stats(mc)
    p(f"MC：{len(mc)} 筆，{mc[0]['entry_dt']} → {mc[-1]['exit_dt']}，淨利 {st[1]:,}，平倉最大回撤 {st[2]:,}")
    p(f"報表策略名稱：{sett.get('策略名稱')}；滑價：{sett.get('滑價')}；佣金：{sett.get('佣金')}")

    # 參數逐一比對
    vals = [x.strip() for x in str(sett["策略參數"]).strip("() ").split(",")]
    dfl = pla_defaults()
    bad = [(n, d, v) for (n, d), v in zip(dfl, vals) if norm(d) != norm(v)]
    p(f"參數：報表 {len(vals)} 個、.pla {len(dfl)} 個；不同 {len(bad)} 個 {bad if bad else ''}")
    p(f"  Reb_On（第 {[n for n, _ in dfl].index('Reb_On') + 1} 個）報表值 = {vals[[n for n, _ in dfl].index('Reb_On')]}")

    mins = list(MC12MinuteSource(data_path).stream())
    p(f"1 分 K：{ts(mins[0].mc_date, mins[0].mc_time)} → {ts(mins[-1].mc_date, mins[-1].mc_time)}，{len(mins):,} 根")
    last_mc = max(t["exit_dt"] for t in mc)
    for start in (1180910, 1180102):   # 1180910：和 MC 暖機對齊（試 0402～0925，只有 0910 起完全相同）
        b60 = list(aggregate_bars([m for m in mins if m.mc_date >= start], 60))
        for name, pol in (("worst", mc_compat.POLICY),
                          ("open", dataclasses.replace(mc_compat.POLICY, intrabar=IntrabarPolicy.OPEN_PROXIMITY))):
            py = [t for t in run_py(b60, pol, mc[0]["entry_dt"]) if t["exit_dt"] <= last_mc]
            a, b = collections.Counter(map(key, mc)), collections.Counter(map(key, py))
            same = sum((a & b).values())
            p(f"\n[資料起點 {ts(start, 0)[:10]}｜同根停損 {name}] MC {len(mc)} 筆、Python {len(py)} 筆、逐筆 7 欄相同 {same}；完全相同 {a == b}")
            if a != b:
                p("  只在 MC：")
                for x in sorted((a - b).elements()): p("   ", x)
                p("  只在 Python：")
                for x in sorted((b - a).elements()): p("   ", x)

    # 對照組：v5.11（Python，10/5 上架版）。Python v5.11 對 MC v5.10 96/96 逐筆相同 → 推論但有依據
    b60 = list(aggregate_bars([m for m in mins if m.mc_date >= 1180910], 60))
    v511 = [t for t in run_py(b60, mc_compat.POLICY, mc[0]["entry_dt"], L2TrendShortV511()) if t["exit_dt"] <= last_mc]
    p("\n對照：MC v5.12 T12（V1.1.0）vs Python v5.11（大台 2 口、MC 口徑；平倉回撤）")
    for lo, hi, lab_ in (("2018", "2026-09-24 23:59", "2018-10 → 2026-09-24"),
                         ("2018", "2025-12-31 23:59", "2018-10 → 2025-12-31"),
                         ("2018", last_mc, "2018-10 → " + last_mc[:10]),
                         ("2020-01-31", last_mc, "2020-01-31 → " + last_mc[:10])):
        a = stats([t for t in mc if lo <= t["entry_dt"] and t["exit_dt"] <= hi])
        b = stats([t for t in v511 if lo <= t["entry_dt"] and t["exit_dt"] <= hi])
        p(f"  {lab_}：v5.12 MC {a[0]} 筆 淨利 {a[1]:,} 回撤 {a[2]:,}｜v5.11 Py {b[0]} 筆 淨利 {b[1]:,} 回撤 {b[2]:,}｜差 {a[1] - b[1]:+,}")
    ya, yb = stats(mc)[3], stats(v511)[3]
    p("\n逐年（以出場日歸年）：年｜v5.12 MC 筆、淨利｜v5.11 Py 筆、淨利｜差")
    for y in sorted(set(ya) | set(yb)):
        x, z = ya.get(y, [0, 0]), yb.get(y, [0, 0])
        p(f"  {y}  {x[0]:>3} {x[1]:>12,}   {z[0]:>3} {z[1]:>12,}   {x[1] - z[1]:+,}")
    ka, kb = collections.Counter(map(key, mc)), collections.Counter(map(key, v511))
    p("\n和 v5.11 不同的交易｜只在 v5.12（MC）：")
    for x in sorted((ka - kb).elements()): p("   ", x)
    p("只在 v5.11（Python）：")
    for x in sorted((kb - ka).elements()): p("   ", x)
    lab = collections.Counter(t["exit_label"] for t in mc)
    p("\nMC 出場單名：", dict(sorted(lab.items())))
    p("三項新單出現次數：", {k: lab.get(k, 0) for k in ("TS_SPTier", "TS_LimitDn", "TS_Rebound")})
    for t in mc:
        if t["exit_label"] in ("TS_SPTier", "TS_LimitDn", "TS_Rebound"):
            p("   ", key(t))
    if out_path:
        open(out_path, "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
