"""L1 V1.1.0 單支 MC 報表核對（2026-11-22）。
Usage: python -I scripts/research/l1_mc_check_20261122/l1_mc_check.py <L1 單支報表.xls> <投組報表.xls> <L1 上架 .pla> <out.md>

做什麼：
1. 報表的 32 個輸入值 ＝ .pla 預設值（證明圖上跑的是 V1.1.0 預設）
2. 策略屬性：壓縮、細部資料、滑價、手續費
3. 績效：大台原值與微台（÷20）、帳戶 15 萬占比、逐年
4. 和 11/20 投組報表裡 L1（訊號 TL*）在重疊期間逐筆比對（進出場時間、價格、出場訊號）
"""
import collections, datetime as dt, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "tools"))
import mc_report

SCALE, CAP = 20, 150000


def ts(d, t): return dt.datetime.combine(d.date(), t)


def single_trades(wb):
    T, cur = [], None
    for r in list(wb["交易明細"].iter_rows(values_only=True))[3:]:
        if r[2] and "進入" in r[2]: cur = dict(i=ts(r[4], r[5]), ip=r[6], q=r[7], pnl=r[8])
        elif r[2] and "離開" in r[2] and cur:
            cur.update(o=ts(r[4], r[5]), op=r[6], sig=r[3]); T.append(cur); cur = None
    return T, cur


def port_l1(wb):
    P, cur = {}, None
    for r in list(wb["交易明細"].iter_rows(values_only=True))[3:]:
        if r[1] == "TXF1" and str(r[4]).startswith("TL"): cur = (ts(r[5], r[6]), r[7], r[8]); continue
        if r[1] is None and cur and r[3] and "離開" in r[3]:
            k = (cur[0], cur[1], ts(r[5], r[6]), r[7], r[4]); P[k] = P.get(k, 0) + cur[2]; cur = None
        elif r[1] == "TXF1": cur = None
    return P


def main(single, port, pla, out):
    L = []
    w = L.append
    wb = mc_report._open(single)
    cfg = {r[0]: r[1] for r in wb["設定"].iter_rows(values_only=True) if r[0]}
    st = {r[0]: r[1] for r in wb["策略分析"].iter_rows(values_only=True) if r[0]}
    T, opn = single_trades(wb)
    txt = open(pla, encoding="ascii").read()
    blk = re.sub(r"\{[^}]*\}", "", txt.split("Inputs:")[1]).split(";")[0]
    dflt = re.findall(r"^\s*\w+\s*\(\s*([^()]*?)\s*\)", blk, re.M)
    rep = [x.strip() for x in cfg["策略參數"].strip("()").split(",")]
    n = lambda s: str(float(s)) if re.match(r"^-?[\d.]+$", s) else s.lower()
    diffs = [(i + 1, a, b) for i, (a, b) in enumerate(zip(dflt, rep)) if n(a) != n(b)]
    w("# L1 V1.1.0 單支 MC 報表核對（2026-11-22）\n")
    w(f"- 報表：Willy 11/22 匯出 `{os.path.basename(single)}`（策略名稱 {cfg['策略名稱']}）")
    w(f"- 產生：`python -I scripts/research/l1_mc_check_20261122/l1_mc_check.py <報表> <投組報表> <pla> <out.md>`\n")
    w("## 一、設定")
    w(f"- 輸入值：報表 {len(rep)} 個、.pla 預設 {len(dflt)} 個，不同 {len(diffs)} 個 → {'全部 ＝ V1.1.0 預設' if not diffs and len(rep)==len(dflt) else diffs}")
    for k in ("壓縮", "細部資料", "滑價", "佣金", "原始資本", "開始日期", "結束日期"):
        w(f"- {k}：{cfg.get(k)}")
    w("- 開始日期 ＝ 第一筆交易時間（MC 慣例）；IOG 不在報表設定頁，待 Willy 確認圖上是開的\n")
    net = sum(t["pnl"] for t in T); eq = pk = mdd = 0
    for t in T: eq += t["pnl"]; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    assert net == st["淨利"], (net, st["淨利"])
    assert -mdd == st["最大平倉交易虧損"], (mdd, st["最大平倉交易虧損"])
    wins = sum(t["pnl"] > 0 for t in T)
    w("## 二、績效（大台原值；微台 ＝ ÷20；占比以多方帳戶 15 萬計）")
    w("| 項目 | 大台（MC） | 微台 | 占 15 萬 |\n|---|---|---|---|")
    for k, v in (("淨利", net), ("最大平倉交易虧損", st["最大平倉交易虧損"]), ("最大策略虧損（含持倉）", st["最大策略虧損"])):
        w(f"| {k} | {v:,.0f} | {v/SCALE:,.0f} | {v/SCALE/CAP:.1%} |")
    w(f"\n- 筆數 {len(T)}；勝率 {wins/len(T):.1%}；獲利因子 {st['獲利因子']:.2f}；期末持倉：{'無' if opn is None else opn}")
    w(f"- 最大策略虧損日 {st['最大策略虧損日期']}；最大平倉虧損日 {st['最大平倉交易虧損日期']}")
    w(f"- 最後一筆出場 {T[-1]['o']}（{T[-1]['sig']}）；之後到報表結束 {cfg['結束日期']} 沒有交易\n")
    by = collections.defaultdict(lambda: [0, 0, 0])
    for t in T:
        b = by[(t["o"].year, (t["o"].month - 1) // 3 + 1)]; b[0] += 1; b[1] += t["pnl"]; b[2] += t["pnl"] > 0
    w("| 季（出場） | 筆數 | 勝率 | 淨利（微台） |\n|---|---|---|---|")
    for k in sorted(by): w(f"| {k[0]} Q{k[1]} | {by[k][0]} | {by[k][2]/by[k][0]:.0%} | {by[k][1]/SCALE:,.0f} |")
    sg = collections.Counter(t["sig"] for t in T)
    w("\n- 出場訊號：" + "、".join(f"{k} {v}" for k, v in sg.most_common()) + "\n")
    P = port_l1(mc_report._open(port))
    p_end, lo = max(k[2] for k in P), T[0]["i"]
    Pk = {k for k in P if k[0] >= lo}
    Sk = {(t["i"], t["ip"], t["o"], t["op"], t["sig"]) for t in T if t["o"] <= p_end}
    w("## 三、和 11/20 投組報表的 L1 比對（重疊期間）")
    w(f"- 投組 L1：{len(P)} 筆（2020-12 起），最後出場 {p_end}；重疊 {lo} ～ {p_end}")
    w(f"- 完全相同 {len(Pk & Sk)}；只在投組 {len(Pk - Sk)}；只在單支 {len(Sk - Pk)}")
    w("- 前 10 筆差異：")
    for k in sorted(Pk - Sk)[:10]: w(f"  - 投組 {k[0]:%Y-%m-%d %H:%M} {k[1]} → {k[2]:%m-%d %H:%M} {k[3]} {k[4]}")
    for k in sorted(Sk - Pk)[:10]: w(f"  - 單支 {k[0]:%Y-%m-%d %H:%M} {k[1]} → {k[2]:%m-%d %H:%M} {k[3]} {k[4]}")
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main(*sys.argv[1:5])
