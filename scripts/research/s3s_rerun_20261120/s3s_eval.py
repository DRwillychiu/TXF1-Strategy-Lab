"""S3_S 加進組合的評估（標準：docs/ops/S3S_rerun_20261120/S3S_eval_criteria_20261120.md，看新報表前寫死）。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_eval.py <S3_S 報表.xls> <L6 報表.xls> <六支投組報表.xls> <out.md> [舊 S3_S 報表.xls（重現比對）]
口徑：MC 大台 2 口 → 微台 2 口 ÷20。每日損益以出場日（日曆日）合併。
"""
import collections
import datetime as dt
import shutil
import statistics as st
import sys
import tempfile
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402

SCALE = 20
OLD_END = dt.datetime(2026, 7, 25, 5, 0)


def tr_of(path):
    out = []
    for t in trades(load(path)):
        t["x"] = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M")
        t["e"] = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M")
        t["net"] = float(t["net_ntd"]) / SCALE
        out.append(t)
    return out


def daily_of(tr):
    d = collections.defaultdict(float)
    for t in tr:
        d[t["x"].date()] += t["net"]
    return d


def portfolio_daily(path):
    tmp = tempfile.mkdtemp()
    wb = openpyxl.load_workbook(shutil.copy(path, tmp + "/r.xlsx"), read_only=True, data_only=True)
    return {r[0].date(): r[1] / SCALE for r in wb["Daily 週期分析"].iter_rows(values_only=True)
            if isinstance(r[0], dt.datetime)}


def curve(d):
    eq = pk = mdd = 0.0
    for k in sorted(d):
        eq += d[k]; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    return eq, mdd


def corr(a, b):
    keys = sorted(set(a) | set(b))
    x = [a.get(k, 0.0) for k in keys]; y = [b.get(k, 0.0) for k in keys]
    return st.correlation(x, y)


def main():
    s3, l6, pf, out = sys.argv[1:5]
    old = sys.argv[5] if len(sys.argv) > 5 else None
    S, L6 = tr_of(s3), tr_of(l6)
    P = portfolio_daily(pf)
    end = max(P)
    L = ["# S3_S 加進組合評估", "", f"- S3_S：{len(S)} 筆，{S[0]['e']:%Y-%m-%d} ～ {S[-1]['x']:%Y-%m-%d}；六支投組到 {end}",
         "- 口徑：微台 2 口（MC 大台 2 口 ÷20），推論", ""]
    ok = {}

    # 零、重現
    if old:
        O = tr_of(old)
        a = [(t["entry_dt"], t["exit_dt"], t["entry_px"], t["exit_px"]) for t in S if t["x"] <= OLD_END]
        b = [(t["entry_dt"], t["exit_dt"], t["entry_px"], t["exit_px"]) for t in O]
        ok["零"] = a == b
        L += ["## 零、重現（對 7/28 報表）", f"- 新報表 07-25 前 {len(a)} 筆、舊報表 {len(b)} 筆；逐筆相同：{'是' if ok['零'] else '否'}", ""]
        if not ok["零"]:
            diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y][:5]
            L.append(f"- 第一個不同：{[(a[i], b[i]) for i in diff]}")
    # 一、單支
    net = sum(t["net"] for t in S)
    top5 = sum(sorted((t["net"] for t in S), reverse=True)[:5])
    by = collections.defaultdict(float)
    for t in S:
        by[t["x"].year] += t["net"]
    pos = sum(v > 0 for v in by.values())
    c1 = [net > 0, net - top5 > 0, pos >= len(by) / 2]
    ok["一"] = all(c1)
    L += ["## 一、單支", "| 條件 | 數字 | 判定 |", "|---|---|---|",
          f"| 淨利 > 0 | {net:,.0f} | {'✓' if c1[0] else '✗'} |",
          f"| 拿掉最好 5 筆仍 > 0 | {net - top5:,.0f}（最好 5 筆合計 {top5:,.0f}） | {'✓' if c1[1] else '✗'} |",
          f"| 賺錢年數 ≥ 一半 | {pos} / {len(by)} 年 | {'✓' if c1[2] else '✗'} |", "",
          "| 年 | 筆數 | 淨利 |", "|---|---|---|"]
    cnt = collections.Counter(t["x"].year for t in S)
    L += [f"| {y} | {cnt[y]} | {by[y]:,.0f} |" for y in sorted(by)]
    # 二、組合
    sd = {k: v for k, v in daily_of(S).items() if k <= end}
    comb = dict(P)
    for k, v in sd.items():
        comb[k] = comb.get(k, 0.0) + v
    n6, m6 = curve(P); n7, m7 = curve(comb)
    r6, r7 = n6 / m6, n7 / m7
    c = corr(sd, {k: v for k, v in daily_of(L6).items() if k <= end})
    c2 = [r7 >= r6, c <= 0.5, m7 - m6 <= 15000]
    ok["二"] = all(c2)
    L += ["", "## 二、加進組合（每日平倉合併）", "| 項目 | 六支 | 七支（＋S3_S） | 判定 |", "|---|---|---|---|",
          f"| 淨利 | {n6:,.0f} | {n7:,.0f} | |",
          f"| 最深回落 | {m6:,.0f} | {m7:,.0f}（增加 {m7 - m6:,.0f}） | {'✓' if c2[2] else '✗'}（上限 +15,000） |",
          f"| 淨利 ÷ 最深回落 | {r6:.2f} | {r7:.2f} | {'✓' if c2[0] else '✗'} |",
          f"| S3_S 與 L6 每日損益相關 | | {c:.2f} | {'✓' if c2[1] else '✗'}（上限 0.5） |"]
    # 三、只列出
    new = [t for t in S if t["x"] > OLD_END]
    l6d = daily_of(L6)
    both = sorted(k for k, v in sd.items() if v > 0 and l6d.get(k, 0) > 0)
    big = sorted(sd, key=lambda k: -sd[k])[:5]
    L += ["", "## 三、只列出", f"- 2026-07-26 以後：{len(new)} 筆、淨利 {sum(t['net'] for t in new):,.0f}",
          f"- S3_S 賺錢的日子裡，L6 同一天也賺錢：{len(both)} 天 / {sum(1 for v in sd.values() if v > 0)} 天",
          "- S3_S 最賺的 5 天，L6 同一天損益：" + "、".join(f"{k}（S3_S {sd[k]:,.0f}／L6 {l6d.get(k, 0):,.0f}）" for k in big)]
    verdict = all(ok.values())
    L += ["", "## 判定", f"- {'通過：提案加進空方帳戶（範圍變動，待 Willy /ok）' if verdict else '不通過：不加進組合'}（零：{ok.get('零', '未比對')}，一：{ok['一']}，二：{ok['二']}）"]
    Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
    sys.stdout.buffer.write(("\n".join(L) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
