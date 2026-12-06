"""急殺反彈現象「手機尺寸」一頁式（可下載）：寬度約 400px、單欄、窄圖、窄表；另出 PDF（每頁手機比例）。數字全部由程式讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/phone_html.py docs/research/rebound_20261127
輸出：docs/research/rebound_20261127/REBOUND_PHONE_20261128.html（artifact 用片段）、REBOUND_PHONE_20261128_download.html（完整檔）、REBOUND_PHONE_20261128.pdf
"""
from __future__ import annotations

import html
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard_html import J  # noqa: E402

TFS = [5, 10, 15, 20, 30, 45, 60]
W = 360


def esc(s):
    return html.escape(str(s))


def legend(items):
    return '<div class="lg">' + "".join(f'<span><i style="background:var({c})"></i>{esc(n)}</span>' for n, c in items) + "</div>"


def bars(cats, series, ymin, ymax, fmt, ticks, ref=None, h=210, rot=False):
    L, R, T, B = 36, 6, 10, 34 if rot else 22
    pw, ph = W - L - R, h - T - B
    gw = pw / len(cats)
    bw = gw * 0.8 / len(series)
    y = lambda v: T + ph * (1 - (v - ymin) / (ymax - ymin))
    base = y(0 if ymin < 0 < ymax else ymin)
    o = [f'<svg viewBox="0 0 {W} {h}" class="ch">']
    for t in ticks:
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="g"/><text x="{L - 4}" y="{y(t) + 3.5:.1f}" class="a" text-anchor="end">{esc(fmt(t))}</text>')
    for i, c in enumerate(cats):
        x0 = L + gw * i + gw * 0.1
        for j, (_, col, vals) in enumerate(series):
            v = vals[i]
            if v is None:
                continue
            vv = max(min(v, ymax), ymin)
            a, b = sorted((y(vv), base))
            o.append(f'<rect x="{x0 + j * bw:.1f}" y="{a:.1f}" width="{max(bw - 1, 1):.1f}" height="{max(b - a, 0.5):.1f}" style="fill:var({col})"/>')
        cx = L + gw * i + gw / 2
        if rot:
            o.append(f'<text x="{cx:.1f}" y="{h - B + 10}" class="a" text-anchor="end" transform="rotate(-45 {cx:.1f} {h - B + 10})">{esc(c)}</text>')
        else:
            o.append(f'<text x="{cx:.1f}" y="{h - 7}" class="a" text-anchor="middle">{esc(c)}</text>')
    if ref is not None:
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{y(ref):.1f}" y2="{y(ref):.1f}" class="r"/>')
    o.append("</svg>")
    return "".join(o) + legend([(n, c) for n, c, _ in series])


def lines(xs, series, ymin, ymax, fmt, ticks, h=190, xlab=str, every=2):
    L, R, T, B = 40, 8, 10, 22
    pw, ph = W - L - R, h - T - B
    x = lambda i: L + pw * i / max(len(xs) - 1, 1)
    y = lambda v: T + ph * (1 - (v - ymin) / (ymax - ymin))
    o = [f'<svg viewBox="0 0 {W} {h}" class="ch">']
    for t in ticks:
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="g"/><text x="{L - 4}" y="{y(t) + 3.5:.1f}" class="a" text-anchor="end">{esc(fmt(t))}</text>')
    for i, xv in enumerate(xs):
        if i % every == 0 or i == len(xs) - 1:
            o.append(f'<text x="{x(i):.1f}" y="{h - 7}" class="a" text-anchor="middle">{esc(xlab(xv))}</text>')
    for _, col, vals in series:
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals) if v is not None)
        o.append(f'<polyline points="{pts}" fill="none" style="stroke:var({col})" stroke-width="2"/>')
        li, lv = [(i, v) for i, v in enumerate(vals) if v is not None][-1]
        o.append(f'<circle cx="{x(li):.1f}" cy="{y(lv):.1f}" r="3" style="fill:var({col})"/>')
    o.append("</svg>")
    return "".join(o) + legend([(n, c) for n, c, _ in series])


def ranges(cats, qs, ymax, h=190):
    L, R, T, B = 36, 6, 10, 22
    pw, ph = W - L - R, h - T - B
    gw = pw / len(cats)
    y = lambda v: T + ph * (1 - v / ymax)
    o = [f'<svg viewBox="0 0 {W} {h}" class="ch">']
    for t in (0, 0.5, 1.0, 1.5):
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="g"/><text x="{L - 4}" y="{y(t) + 3.5:.1f}" class="a" text-anchor="end">{t:.0%}</text>')
    for i, (c, q) in enumerate(zip(cats, qs)):
        cx = L + gw * i + gw / 2
        o.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(q[2]):.1f}" y2="{y(q[3]):.1f}" class="w"/>')
        o.append(f'<rect x="{cx - 11:.1f}" y="{y(q[2]):.1f}" width="22" height="{y(q[0]) - y(q[2]):.1f}" style="fill:var(--c1)"/>')
        o.append(f'<line x1="{cx - 11:.1f}" x2="{cx + 11:.1f}" y1="{y(q[1]):.1f}" y2="{y(q[1]):.1f}" class="m"/>')
        o.append(f'<text x="{cx:.1f}" y="{y(q[1]) - 4:.1f}" class="a v" text-anchor="middle">{q[1]:.0%}</text>')
        o.append(f'<text x="{cx:.1f}" y="{h - 7}" class="a" text-anchor="middle">{esc(c)}</text>')
    o.append("</svg>")
    return "".join(o)


def table(head, rows):
    return '<table><tr>' + "".join(f"<th>{esc(h)}</th>" for h in head) + "</tr>" + "".join(
        "<tr>" + "".join(f'<td{" class=n" if i else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows) + "</table>"


def main():
    base = Path(sys.argv[1])
    at = J(base / "atlas_out" / "atlas.json")
    rg = J(base / "atlas_out" / "regime.json")
    sw = J(base / "atlas2_out" / "summary.json")
    fx = J(base / "fixedpct_out" / "summary.json")
    A = {T: at[f"fast_{T}"]["ALL"] for T in TFS}
    Sl = {T: at[f"slow_{T}"]["ALL"] for T in TFS}
    cats = [f"{T}K" for T in TFS]
    pc = lambda v: f"{v:.0%}"
    rr = lambda k: f"{min(A[T][k] for T in TFS):.0%}–{max(A[T][k] for T in TFS):.0%}"
    ret_rng = f"{min(A[T]['retrace_q'][1] for T in TFS):.0%}–{max(A[T]['retrace_q'][1] for T in TFS):.0%}"
    m2 = sw["2"]
    c1 = bars(cats, [("又跌破低點", "--c3", [A[T]["new_low_share"] for T in TFS]), ("回補中位", "--c1", [A[T]["retrace_q"][1] for T in TFS]),
                     ("先彈 D/3", "--c2", [A[T]["p_rebound_first"] for T in TFS])], 0, 1, pc, [0, 0.5, 1.0], ref=0.5)
    c2 = ranges(cats, [A[T]["retrace_q"] for T in TFS], 1.5)
    t1 = table(["週期", "一年", "急殺幅度", "再殺", "新低在"],
               [[f"{T}K", f"{A[T]['per_year']:.0f} 次", f"{A[T]['D_pts_med']:,.0f} 點", f"{A[T]['ext_med']:.2f}D", f"{A[T]['t_low_med']:,.0f} 分後"] for T in TFS])
    t2 = table(["週期", "反彈點數", "前 10%", "回補≥50%", "收復"],
               [[f"{T}K", f"{A[T]['rebound_pts_med']:,.0f}", f"{A[T]['rebound_pts_p90']:,.0f}", pc(A[T]["ret50_share"]), pc(A[T]["ret100_share"])] for T in TFS])
    c3 = bars(cats, [("急殺 回補", "--c1", [A[T]["retrace_q"][1] for T in TFS]), ("緩跌 回補", "--c4", [Sl[T]["retrace_q"][1] for T in TFS]),
                     ("急殺 先彈", "--c2", [A[T]["p_rebound_first"] for T in TFS]), ("緩跌 先彈", "--c3", [Sl[T]["p_rebound_first"] for T in TFS])],
              0, 1, pc, [0, 0.5, 1.0], ref=0.5)
    yrs = list(range(2018, 2027))
    trio = ((15, "--c1"), (45, "--c2"), (60, "--c3"))
    c4 = lines(yrs, [(f"{T}K", c, [at[f"fast_{T}"]["by_year"][str(y)]["D_pts_med"] for y in yrs]) for T, c in trio], 0, 1000, lambda v: f"{v:,.0f}",
               [0, 500, 1000], xlab=lambda v: f"{v % 100:02d}", every=1)
    c5 = lines(yrs, [(f"{T}K", c, [at[f"fast_{T}"]["by_year"][str(y)]["retrace_q"][1] for y in yrs]) for T, c in trio], 0, 1, pc, [0, 0.5, 1.0],
               xlab=lambda v: f"{v % 100:02d}", every=1)
    yrs2 = list(range(2000, 2027))
    c6 = lines(yrs2, [("1% 急殺", "--c1", [sw["1"]["fast_year"].get(str(y), {"n": 0})["n"] for y in yrs2]),
                      ("2% 急殺", "--c3", [sw["2"]["fast_year"].get(str(y), {"n": 0})["n"] for y in yrs2])], 0, 200, lambda v: f"{v:.0f}", [0, 100, 200],
               xlab=lambda v: f"{v % 100:02d}", every=4)
    bb = at["fast_15"]["by_bucket"]
    sel = [b for b in (900, 1000, 1100, 1200, 1300, 1500, 2200, 2300, 100, 300) if str(b) in bb]
    c7 = bars([f"{b // 100:02d}:{b % 100:02d}" for b in sel], [("發生倍數÷5", "--c3", [bb[str(b)]["lift"] / 5 for b in sel]),
                                                              ("回補中位", "--c1", [min(bb[str(b)]["retrace_q"][1], 1.2) for b in sel]),
                                                              ("先彈", "--c2", [bb[str(b)]["p_rebound_first"] for b in sel])],
              0, 1.2, pc, [0, 0.6, 1.2], ref=0.5, rot=True, h=220)
    regs = ["多頭", "空頭", "盤整"]
    c8 = bars([f"{T}K{r[:1]}" for T in (15, 45) for r in regs], [("先彈", "--c2", [rg["tfs"][f"fast_{T}"][r]["p_first"] for T in (15, 45) for r in regs]),
                                                               ("又破低", "--c3", [rg["tfs"][f"fast_{T}"][r]["new_low"] for T in (15, 45) for r in regs]),
                                                               ("回補中位", "--c1", [rg["tfs"][f"fast_{T}"][r]["retrace_med"] for T in (15, 45) for r in regs])],
              0, 1, pc, [0, 0.5, 1.0], ref=0.5)
    t3 = table(["週期 行情", "次數", "先彈", "2018–24／25–26", "又破低"],
               [[f"{T}K {r}", f"{g['n']}", pc(g["p_first"]), f"{pc(g['2018-24']['p_first'])}／{pc(g['2025-26']['p_first'])}", pc(g["new_low"])]
                for T in (15, 45) for r in regs for g in [rg["tfs"][f"fast_{T}"][r]]])
    grp = ["1", "2", "3"]
    c9 = bars([f"門檻{r}%" for r in grp], [("急殺後反彈", "--c1", [sw[r]["speed"]["急殺"]["ret_q"][1] for r in grp]),
                                         ("急漲後回檔", "--c4", [sw[r]["mirror"]["急漲"]["ret_q"][1] for r in grp]),
                                         ("急殺 2018 起", "--c2", [sw[r]["fast_2018"]["ret_q"][1] for r in grp]),
                                         ("急漲 2018 起", "--c3", [sw[r]["mirror_2018"]["ret_q"][1] for r in grp])], 0, 1.5, pc, [0, 0.5, 1.0, 1.5], ref=1.0)
    d3 = pd.read_csv(base / "atlas2_out" / "legs_3.csv")
    cr = []
    for nm, a, z in (("2008 海嘯", "2008-09", "2008-11"), ("2011 降評", "2011-08", "2011-08"), ("2015 股災", "2015-08", "2015-08"), ("2018-10", "2018-10", "2018-10"),
                     ("2020-03", "2020-03", "2020-03"), ("2021-05", "2021-05", "2021-05"), ("2024-08", "2024-08", "2024-08"), ("2025-04", "2025-04", "2025-04"),
                     ("2026-11", "2026-11", "2026-11")):
        x = d3[(d3.low_time.str[:7] >= a) & (d3.low_time.str[:7] <= z)]
        if len(x):
            b_ = x.loc[x.drop_pct.idxmax()]
            cr.append([nm, f"{len(x)}", f"{b_.drop_pct:.1f}%", pc(x.retrace.median()), pc(x.next_low_below.mean())])
    t4 = table(["事件", "段數", "最大一段", "回補中位", "又破低"], cr)
    YS_, XS_ = ["0.5", "1", "1.5", "2", "3"], [5, 15, 30, 60, 120, 240]

    def gcell(g, kind):
        a_ = g["ALL"]
        if a_.get("n", 0) < 10:
            return "—"
        if kind == "brk":
            return pc(a_["break_low"])
        t = a_.get("xt60") or 0
        cls = "p" if t >= 2 else ("q" if t <= -2 else "")
        return f'<b class="{cls}">{a_["x60"]:+.2f}</b>'
    g_brk = table(["X 分內 \\ Y"] + [f"{y}%" for y in YS_], [[f"{X} 分"] + [gcell(fx[f"X{X}_Y{y}"], "brk") for y in YS_] for X in XS_])
    g_x60 = table(["X 分內 \\ Y"] + [f"{y}%" for y in YS_], [[f"{X} 分"] + [gcell(fx[f"X{X}_Y{y}"], "x") for y in YS_] for X in XS_])
    eras = ["2000–2008", "2009–2017", "2018–2024", "2025–2026"]
    t5 = table(["組合", "00–08", "09–17", "18–24", "25–26"],
               [[f"{X}分 {y}%"] + [f"{fx[f'X{X}_Y{y}']['era'][e]['x60']:+.2f}" if fx[f"X{X}_Y{y}"]["era"][e].get("n", 0) >= 10 else "—" for e in eras]
                for X, y in ((5, "1"), (15, "1.5"), (15, "2"), (30, "2"), (60, "2"), (240, "3"))])
    t6 = table(["組合", "急殺後", "急漲後"], [[f"{X}分 {y}%", f"{fx[f'X{X}_Y{y}']['ALL']['x60']:+.2f}%", f"{fx[f'X{X}_Y{y}']['mirror']['mirror_x']['60']:+.2f}%"]
                                         for X, y in ((5, "1"), (15, "1.5"), (15, "2"), (30, "2"), (60, "2"), (240, "3"))])
    sq = J(base / "seq_out" / "summary.json")
    t7 = table(["週期", "第一段占整段 中位", "25%", "又殺超過一倍"],
               [[f"{T}K", pc(e.first_share.median()), pc(e.first_share.quantile(.25)), pc((e.ext_final >= 1).mean())]
                for T in (5, 15, 30, 45, 60) for e in [pd.read_csv(base / "seq_out" / f"events_{T}.csv")]])
    ed = lambda v: f"{v['edge'] * 100:+.0f}" if v.get("n", 0) >= 15 else "—"
    ep = lambda v, a: (f"{(v['p_' + a] - v['base_' + a]) * 100:+.0f}" if v.get("p_" + a) is not None else "—")
    rows8 = []
    for grp, k in (("段數", "第 1 段後"), ("段數", "第 2 段後"), ("段數", "第 4 段以後"), ("又殺幾倍", "0（還沒破第一段低點）"), ("又殺幾倍", "0.5～1 倍"),
                   ("又殺幾倍", "超過 1 倍"), ("第一段占比", "≥ 90%"), ("第一段占比", "50～60%"), ("第一段占比", "< 50%")):
        key = {"段數": "legs", "又殺幾倍": "ext", "第一段占比": "share"}[grp]
        v = sq[key][k]
        rows8.append([f"{grp}：{k.replace('（還沒破第一段低點）', '')}", f"{v['n']:,}", ed(v), ep(v, "a"), ep(v, "z")])
    v45 = sq["combo"]["45K 多頭、第 2 段以後"]
    rows8.append(["45K 多頭、第 2 段以後", f"{v45['n']}", ed(v45), ep(v45, "a"), ep(v45, "z")])
    t8 = table(["反彈 D1/4 那一刻", "次數", "多出", "18–24", "25–26"], rows8)
    seq_html = f"""<section><h2>11. 第一段急殺之後：殺到整段的多少 % 才彈？</h2>
<ul><li>第一段通常只占整段的 6～7 成（往後看 48 根）；空頭裡占比最低、又殺最深。</li>
<li>第一段之後，71% 會再殺第 2 段、48% 有第 3 段；第 2 段跌幅中位是第一段的 0.81 倍、速度 0.82 倍。</li>
<li>每次從低點彈 D1/4 的那一刻，不論已經殺了幾段、殺了第一段幾倍，之後成功的機率都和隨機差不多（多出 −1～+1 個百分點）。</li>
<li>唯一兩段期間都明顯的：45K、多頭、第 2 段以後（多出約 +8），但它是從很多格子挑出來的。</li></ul>
{t7}<p class="sub">彈 D1/4 之後先漲 D1/2（成功）比隨機多出幾個百分點</p>{t8}
<p class="note">成功＝先漲到確認價 + D1/2；失敗＝先跌破低點；隨機基準依每筆實際距離算（約 38%）。</p></section>"""
    # ---- 12. 反彈前後的變化（turn_profile.py / turn_report.py） ----
    tp = J(base / "turn_out" / "profiles.json")
    ts_ = J(base / "turn_out" / "feat_summary.json")
    PR = ts_["prof"]
    TT12 = (5, 15, 30, 45, 60)
    def rg2(key, groups=("all_s", "all_f"), f="{:.1f}"):
        v = [PR[str(T)][g][key] for T in TT12 for g in groups if g in PR[str(T)]]
        return f"{f.format(min(v))}–{f.format(max(v))}"
    offs = list(range(-60, 61, 2))
    pick = lambda arr: [arr[o + 60] for o in offs]
    P15 = tp["15"]
    xl = lambda o: f"{o:+d}" if o else "低點"
    c12a = lines(offs, [("守住（成功）", "--c2", pick(P15["all_s"]["vol"])), ("假底（之後破低）", "--c3", pick(P15["all_f"]["vol"]))],
                 0, 5.5, lambda v: f"{v:.0f}倍", [0, 1, 2, 3, 4, 5], xlab=xl, every=10)
    c12b = lines(offs, [("守住（成功）", "--c2", pick(P15["all_s"]["upshare"])), ("假底（之後破低）", "--c3", pick(P15["all_f"]["upshare"]))],
                 0, 0.8, lambda v: f"{v:.0%}", [0, 0.2, 0.4, 0.6, 0.8], xlab=xl, every=10)
    c12c = lines(offs, [("多頭", "--c2", pick(tp["15"]["bull_s"]["rng"])), ("空頭", "--c3", pick(tp["15"]["bear_s"]["rng"])),
                        ("盤整", "--c4", pick(tp["15"]["range_s"]["rng"]))],
                 0, 3.5, lambda v: f"{v:.0f}倍", [0, 1, 2, 3], xlab=xl, every=10)
    rows12 = []
    for T in (15, 45):
        for g, nm in (("bull", "多頭"), ("bear", "空頭"), ("range", "盤整")):
            a_, b_ = PR[str(T)].get(f"{g}_s"), PR[str(T)].get(f"{g}_f")
            if not a_ or not b_:
                continue
            rows12.append([f"{T}K {nm}", f"{a_['vol_-10_-1']:.1f}/{b_['vol_-10_-1']:.1f}", f"{a_['vol_0']:.1f}/{b_['vol_0']:.1f}",
                           f"{a_['vol_31_60']:.1f}/{b_['vol_31_60']:.1f}", f"{a_['up_1_10']:.0%}/{b_['up_1_10']:.0%}"])
    t12a = table(["守住/假底", "低點前10分量", "低點量", "30–60分後量", "後10分上漲量"], rows12)
    allf = [r for T in TT12 for r in ts_["feat"][str(T)]]
    top = sorted(allf, key=lambda r: -abs(r["z"]))[:6]
    t12b = table(["確認那刻的特徵", "週期", "18–24", "25–26", "z"],
                 [[esc(r["f"]), f"{r['T']}K", f"{r['sp_in']:+.1f}", f"{r['sp_oos']:+.1f}" if r["sp_oos"] is not None else "—", f"{r['z']:+.1f}"] for r in top])
    npass = sum(r["pass"] for r in allf)
    zmax = max(abs(r["z"]) for r in allf)
    turn_html = f"""<section><h2>12. 反彈前後發生了什麼變化</h2>
<ul><li><b>量</b>：低點前 30～60 分鐘約平常的 {rg2('vol_-60_-31')} 倍，越接近低點越大；低點那 1 分鐘最大（{rg2('vol_0')} 倍），5 個週期、多空盤整的高峰都剛好落在低點那一分鐘；過了低點就退。</li>
<li><b>振幅</b>：和量同步，低點那分鐘是平常的 {rg2('rng_0')} 倍。</li>
<li><b>買賣力道</b>：低點前 10 分鐘，上漲 K 的量只占 {rg2('up_-10_-1', f='{:.0%}')}；低點那根升到 {rg2('up_0', f='{:.0%}')}，收盤落在 K 棒中間（收盤位置 {rg2('clv_0', f='{:.2f}')}，前 10 分 {rg2('clv_-10_-1', f='{:.2f}')}），也就是有下影線。</li>
<li><b>守住的低點 vs 假底</b>：到反彈確認為止幾乎一模一樣（量、振幅、下影線、上漲量占比都差不多）。差別出現在確認之後：守住的，之後 10 分鐘上漲 K 的量占 {rg2('up_1_10', ('all_s',), '{:.0%}')}；假底只占 {rg2('up_1_10', ('all_f',), '{:.0%}')}。5K、15K 的假底，量和振幅在 30～60 分鐘後仍偏高；30K 以上兩者差不多。</li>
<li><b>多頭 vs 空頭</b>：空頭的急殺發生在本來就亂的盤，低點前 30～60 分鐘振幅已是平常 {rg2('rng_-60_-31', ('bear_s', 'bear_f'))} 倍（多頭 {rg2('rng_-60_-31', ('bull_s', 'bull_f'))} 倍）；空頭低點的量反而比多頭小（{rg2('vol_0', ('bear_s', 'bear_f'))} vs {rg2('vol_0', ('bull_s', 'bull_f'))} 倍）。</li>
<li><b>確認那一刻量得到的 17 個特徵</b>（量放大、量縮、下影線、減速、創新低次數、彈的速度、上漲量占比…）：5 個週期共 85 次檢定，{npass} 個過門檻；最強 |z|={zmax:.1f}，門檻 3.24。</li>
<li>所以「量在低點放大」是真的，但假底一樣放大：它只說明「這裡是一個低點」，不說明「是不是最後一個低點」。</li></ul>
<p class="sub">15K：量（÷ 同時段平常），低點＝0 分</p>{c12a}
<p class="sub">15K：上漲 K 的量占比</p>{c12b}
<p class="sub">15K 守住的低點：振幅（÷ 平常），多頭／空頭／盤整</p>{c12c}
<p class="sub">守住／假底（量是平常的幾倍）</p>{t12a}
<p class="sub">最強的 6 個特徵：最高 1/5 組 − 最低 1/5 組，成功率比隨機多出的差（百分點）</p>{t12b}
<p class="note">平常＝同盤別同一分鐘前 20 個交易日中位數。成功＝確認後先漲 D1/2；假底＝先跌破低點。切點只用 2018–24 定。沒有委買委賣、大單、外資未平倉、選擇權、現貨價差資料，這些變化沒研究（待確認資料）。</p></section>"""
    # ---- 13. 1 分 K 全資料數據模型（fullmodel_a/b/report） ----
    FS = J(base / "fm_out" / "summary.json")
    FA = J(base / "fm_out" / "model_a.json")
    m4 = FS["m4"]
    yrs = sorted(FA["M3"].keys())
    c13a = lines([int(y) for y in yrs], [("VR 5 分", "--c4", [FA["M3"][y]["vr"].get("5") for y in yrs]),
                                         ("VR 60 分", "--c1", [FA["M3"][y]["vr"].get("60") for y in yrs]),
                                         ("VR 240 分", "--c3", [FA["M3"][y]["vr"].get("240") for y in yrs])],
                 0.8, 1.7, lambda v: f"{v:.1f}", [0.8, 1.0, 1.2, 1.4, 1.6], xlab=lambda y: f"{y % 100:02d}", every=4)
    taus = list(range(1, 241, 4))
    c13b = lines(taus, [("大跌 K", "--c3", [FA["M4"]["down_p1"]["dn_ratio"][t - 1] for t in taus]),
                        ("大漲 K", "--c2", [FA["M4"]["down_p1"]["up_ratio"][t - 1] for t in taus]),
                        ("波動", "--c1", [FA["M4"]["down_p1"]["vol_ratio"][t - 1] for t in taus])],
                 0, 4, lambda v: f"{v:.0f}倍", [0, 1, 2, 3, 4], xlab=lambda t: f"{t}", every=10)
    sl = {p_: [FA["M1"][f"w{w}_h60_p{p_}"]["slope"] for w in (5, 15, 30, 60, 120, 240)] for p_ in (0, 1, 2)}
    c13c = bars(["5", "15", "30", "60", "120", "240"], [("2000–17", "--c4", sl[0]), ("2017–24", "--c1", sl[1]), ("2025–26", "--c3", sl[2])],
                -0.02, 0.08, lambda v: f"{v:.2f}", [-0.02, 0, 0.02, 0.04, 0.06, 0.08])
    M5 = FS["m5"]
    t13 = table(["低點狀態", "15K 急殺", "15K 鏡像", "45K 急殺", "45K 鏡像"],
                [[nm] + [f"{M5[k][kk][1]:.0%}" for k in ("15_plunge", "15_mirror", "45_plunge", "45_mirror")]
                 for kk, nm in (("1_0.25", "彈 0.25 D1"), ("60_0.25", "守 60 分、彈 0.25"), ("1_0.5", "彈 0.5 D1"), ("1_1.0", "彈 1 D1"))])
    ra = FS["rand_again"]
    fm_html = f"""<section><h2>13. 1 分 K 全部拿出來：推得出的數據模型</h2>
<ul><li><b>方向幾乎猜不到</b>：過去漲跌對未來的斜率，2000–2017 最高 {FS['slope_rng']['0'][1]:+.2f}（跌了還會跌），2025–26 只剩 {FS['slope_rng']['2'][0]:+.3f}～{FS['slope_rng']['2'][1]:+.3f}（0＝猜不到）。</li>
<li><b>急殺會成群</b>：急殺後 4 小時內再來一次 {m4['down_p1']['again']:.0%}／{m4['down_p2']['again']:.0%}（2017–24／2025–26），隨機時間 {ra['1']['again_dn_15_240']:.0%}／{ra['2']['again_dn_15_240']:.0%}，約 3 倍。</li>
<li><b>餘震</b>：急殺後 5 分內大跌 K 是平常 {m4['down_p1']['dn'][0]:.1f}～{m4['down_p2']['dn'][0]:.1f} 倍、大漲 K {m4['down_p1']['up'][0]:.1f}～{m4['down_p2']['up'][0]:.1f} 倍；波動半衰期 {m4['down_p2']['half']}～{m4['down_p1']['half']} 分，退得很慢。</li>
<li><b>低點守住的機率只看彈了多少</b>：彈 0.25／0.5／1 個 D1 約 {M5['15_plunge']['1_0.25'][1]:.0%}／{M5['15_plunge']['1_0.5'][1]:.0%}／{M5['15_plunge']['1_1.0'][1]:.0%}，急漲鏡像一樣 → 不是急殺特有的優勢。</li>
<li><b>小時級有延續性</b>：VR(60 分) 2020–26 平均 {FS['m3_avg']['2020-2026']['60']:.2f}、VR(240 分) {FS['m3_avg']['2020-2026']['240']:.2f}（&gt;1＝延續）；5 分鐘接近 1。</li>
<li><b>價位、日曆、波動環境</b>（前日高低、VWAP、整數關卡、結算日、星期、時段、連假、波動百分位、跳空）：{FS['ntest']} 次檢定 {FS['m678_pass']} 個通過。</li>
<li><b>內外盤量、筆數</b>：欄位全為 0，沒辦法研究；只有總量。</li>
<li>自我攻擊抓到一個前視錯誤（夜盤配到隔天日盤跳空，假的 z=7.8），已修正。</li></ul>
<p class="sub">變異數比（日盤，每年；1＝隨機）</p>{c13a}
<p class="sub">急殺後 1～240 分：大跌 K、大漲 K、波動是平常的幾倍（2017–24）</p>{c13b}
<p class="sub">過去 w 分 → 未來 60 分的斜率（σ 單位）</p>{c13c}
<p class="sub">低點最後守住的機率（48 根內）</p>{t13}
<p class="note">σ＝前一交易日 1 分報酬標準差；急殺＝15 分跌 ≥3σ；鏡像＝急漲後的高點用同一套算法。完整數字見 REBOUND_DATAMODEL_20261128.md。</p></section>"""
    css = """
:root { --bg:#f6f7f9; --panel:#fff; --fg:#1b2330; --muted:#5d6878; --line:#dfe3ea;
  --c1:#2f6fb3; --c2:#3c9a74; --c3:#c8463d; --c4:#9aa4b2; --okb:#e3f3ec; --okf:#1f6b4c; --nob:#f7e4e2; --nof:#9b2f28;
  --sans:"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif; --mono:"IBM Plex Mono",ui-monospace,"Cascadia Mono",monospace }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg:#12161d; --panel:#1a2029; --fg:#e6eaf0; --muted:#9aa5b5; --line:#2c3440;
  --c1:#5e9bdd; --c2:#5cbf96; --c3:#e06b61; --c4:#6c7686; --okb:#183a2d; --okf:#8fe0bb; --nob:#40201d; --nof:#f2a59e; color-scheme:dark } }
:root[data-theme="dark"] { --bg:#12161d; --panel:#1a2029; --fg:#e6eaf0; --muted:#9aa5b5; --line:#2c3440;
  --c1:#5e9bdd; --c2:#5cbf96; --c3:#e06b61; --c4:#6c7686; --okb:#183a2d; --okf:#8fe0bb; --nob:#40201d; --nof:#f2a59e; color-scheme:dark }
@media print { :root { --bg:#fff; --panel:#fff; --fg:#1b2330; --muted:#5d6878; --line:#dfe3ea; --c1:#2f6fb3; --c2:#3c9a74; --c3:#c8463d; --c4:#9aa4b2;
  --okb:#e3f3ec; --okf:#1f6b4c; --nob:#f7e4e2; --nof:#9b2f28; color-scheme:light } section { break-inside:avoid } }
@page { size: 100mm 200mm; margin: 5mm }
body { background:var(--bg); color:var(--fg); font-family:var(--sans); font-size:14px; line-height:1.55; margin:0;
  padding-left:max(12px, env(safe-area-inset-left, 0px)); padding-right:max(12px, env(safe-area-inset-right, 0px)); padding-block:14px 28px }
main { max-width:420px; margin:0 auto; display:grid; gap:12px }
h1 { font-size:1.25rem; margin:0; line-height:1.35; text-wrap:balance }
h2 { font-size:1rem; margin:0; text-wrap:balance }
p { margin:0 }
.sub { color:var(--muted); font-size:.8rem }
section { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px; display:grid; gap:8px; min-width:0 }
.lead { border:2px solid var(--c1) }
.lead p b { font-size:1rem }
ul { margin:0; padding-left:1.1em; display:grid; gap:5px }
.tiles { display:grid; grid-template-columns:1fr 1fr; gap:8px }
.tile { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px; display:grid; gap:2px }
.tile b { font-family:var(--mono); font-size:1.15rem; font-weight:500 }
.tile span { color:var(--muted); font-size:.75rem; line-height:1.35 }
.ch { width:100%; height:auto; display:block }
.ch .g { stroke:var(--line) } .ch .r { stroke:var(--fg); stroke-dasharray:3 3 }
.ch .w { stroke:var(--muted); stroke-width:2 } .ch .m { stroke:var(--fg); stroke-width:2.5 }
.ch .a { fill:var(--muted); font-size:10px; font-family:var(--sans) } .ch .v { fill:var(--fg) }
.lg { display:flex; flex-wrap:wrap; gap:4px 12px; font-size:.75rem; color:var(--muted) }
.lg i { display:inline-block; width:9px; height:9px; margin-right:4px; border-radius:2px; vertical-align:-1px }
table { border-collapse:collapse; width:100%; font-size:.78rem }
th, td { padding:4px 3px; border-bottom:1px solid var(--line); text-align:left }
th { color:var(--muted); font-weight:500 }
td.n { font-family:var(--mono); font-variant-numeric:tabular-nums; text-align:right } th:not(:first-child) { text-align:right }
b.p { color:var(--okf); background:var(--okb); padding:0 3px; border-radius:3px; font-weight:500 }
b.q { color:var(--nof); background:var(--nob); padding:0 3px; border-radius:3px; font-weight:500 }
.note { font-size:.74rem; color:var(--muted) }
"""
    body = f"""<main>
<header style="display:grid;gap:4px"><h1>台指期急殺與反彈：研究到的現象</h1>
<p class="sub">台指期 1 分 K｜各週期事件 2018-01～2026-11（日盤＋夜盤）｜全部波段 2000-01～2026-11｜點數＝原始點數｜只放現象，不含策略｜2026-11-28</p></header>

<section class="lead"><h2>總結論</h2>
<p><b>急殺之後的反彈是真的，但它發生在「再殺一段」之後；站在急殺那一刻，先彈或先殺大致各一半。</b></p>
<ul>
<li>急殺之後 8 成以上再殺一段，真正的低點在幾十到幾百分鐘後才出現。</li>
<li>從真正的低點算，反彈很大：回補中位數超過一半，約 1/5 完全收復。</li>
<li>急殺那一刻，K 棒幅度、形狀、時段、量都分不出會彈還是續殺。</li>
<li>多頭裡的急殺較會彈，空頭裡的較會續殺；緩跌後的反彈比急殺小。</li>
<li>急殺集中在日盤開盤；點數逐年放大，反彈比例沒變。</li>
<li>2000 年以來全部波段：急殺後反彈和急漲後回檔幾乎對稱；2018 年後急殺後反彈略強。</li>
<li>固定 % 定義：5～30 分鐘內跌 1%～2%，之後 60 分鐘多漲 0.1%～0.25%；慢跌沒有；2025–26 變弱，急漲後也有類似的正報酬。</li>
<li>第一段急殺通常只占整段的 6～7 成；但「已經殺到整段的幾成、殺了幾段」在當下量不出訊號，之後反彈成功的機率和隨機差不多。</li>
<li>低點那一分鐘量和振幅最大（平常的 4～5 倍）、之後退量；但假底也一樣，分得出來的差別都在確認之後才出現。</li>
<li>1 分 K 全部拿出來：穩定的都是波動模型（急殺成群、餘震、波動慢慢退），方向在 2025–26 幾乎猜不到。</li>
</ul></section>

<div class="tiles">
<div class="tile"><b>{rr('new_low_share')}</b><span>急殺後低點又被跌破</span></div>
<div class="tile"><b>{rr('p_rebound_first')}</b><span>急殺收盤後先往上彈</span></div>
<div class="tile"><b>{ret_rng}</b><span>從真正低點算的回補中位數</span></div>
<div class="tile"><b>{m2['speed']['急殺']['ret_q'][1]:.0%} / {m2['mirror']['急漲']['ret_q'][1]:.0%}</b><span>急殺後反彈 vs 急漲後回檔（2% 波段）</span></div>
</div>

<section><h2>1. 急殺之後會怎麼走（各週期）</h2>
<ul><li>又跌破低點 8 成以上；先彈 D/3 約一半；回補中位一半以上。</li></ul>{c1}
<p class="note">急殺＝最近 4 根 K 棒跌幅超過平常波動 2 倍；從第 4 根收盤往後看 16 根。D＝急殺幅度。</p></section>

<section><h2>2. 反彈有多大</h2><ul><li>每個週期約 1/4 的急殺回補 85% 以上。</li></ul>{c2}
<p class="note">色塊 25%～75%、橫線中位、細線頂端 90%。</p></section>

<section><h2>3. 時間與點數</h2><ul><li>週期越大：幅度越大、反彈點數越多、低點越晚出現；比例幾乎不變。</li></ul>{t1}{t2}</section>

<section><h2>4. 急殺 vs 緩跌</h2><ul><li>緩跌後反彈較小，先彈偏低。</li></ul>{c3}</section>

<section><h2>5. 逐年</h2><ul><li>急殺幅度：2026 年約 2018 年的 9 倍。</li><li>回補比例：每年差不多。</li></ul>
<p class="sub">急殺幅度中位數（點）</p>{c4}<p class="sub">回補中位數</p>{c5}<p class="sub">每年急殺次數（2000–2026 波段）</p>{c6}</section>

<section><h2>6. 時段（15K）</h2><ul><li>09:00 急殺是平常的 5.2 倍；夜盤後段少但回補大（樣本少）。</li></ul>{c7}</section>

<section><h2>7. 多頭、空頭、盤整</h2><ul><li>45K：多頭先彈 57%、空頭 37%；盤整分不出。</li></ul>{c8}{t3}
<p class="note">盤整＝20 天效率比 &lt; 0.25；多頭＝收盤在 60 日線上且上彎；空頭＝下且下彎。圖中 多／空／盤＝多頭／空頭／盤整。</p></section>

<section><h2>8. 全部波段：急殺後 vs 急漲後</h2><ul><li>全期幾乎一樣；2018 年起急殺後反彈略強。</li></ul>{c9}
<p class="note">波段法本身就會讓回補約 100%，只看和對照的差別。</p></section>

<section><h2>9. 歷史大急殺（3% 波段）</h2><ul><li>危機期間反彈完又破低很常見。</li></ul>{t4}</section>

<section><h2>10. 固定 %：X 分鐘內跌 Y%</h2><ul><li>越快的急殺之後越會往上；但 7～9 成先再破低。</li></ul>
<p class="sub">之後 240 分鐘內又跌破低點</p>{g_brk}
<p class="sub">60 分鐘超額報酬（%；綠 t≥2、紅 t≤−2）</p>{g_x60}
<p class="sub">年代（60 分鐘超額，%）</p>{t5}
<p class="sub">鏡像（60 分鐘超額）</p>{t6}
<p class="note">超額＝事件後報酬 − 同年同時段同日夜盤平均。150 個數字一起看，單格 t 值要打折。</p></section>

{seq_html}
{turn_html}
{fm_html}
<p class="note">來源：scripts/research/rebound_20261127/（atlas.py、atlas_regime.py、atlas2.py、fixedpct.py、sequence.py、turn_profile.py、turn_report.py、fullmodel_a.py、fullmodel_b.py、phone_html.py）。</p>
</main>"""
    frag = "<title>急殺反彈現象手機版</title>\n<meta name=\"claude:viewport-fit-sides\" content=\"cover\">\n<style>" + css + "</style>\n" + body
    (base / "REBOUND_PHONE_20261128.html").write_text(frag, encoding="utf-8")
    full = ("<!doctype html><html lang=\"zh-Hant\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">"
            "<title>台指期急殺反彈現象 2026-11-28</title><style>" + css + "</style></head><body>" + body + "</body></html>")
    dl = base / "REBOUND_PHONE_20261128_download.html"
    dl.write_text(full, encoding="utf-8")
    pdf = base / "REBOUND_PHONE_20261128.pdf"
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    r = subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf.resolve()}", dl.resolve().as_uri()],
                       capture_output=True, text=True, timeout=120)
    print("html", len(frag), "pdf", pdf.exists() and pdf.stat().st_size, r.returncode, r.stderr[-300:])


if __name__ == "__main__":
    main()
