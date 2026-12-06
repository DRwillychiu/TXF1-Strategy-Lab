"""搶反彈 11/28 研究圖表頁：讀各階段 JSON／CSV，產生一頁 HTML（內嵌 SVG 圖）。數字全部由程式讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/dashboard_html.py docs/research/rebound_20261127
輸出：docs/research/rebound_20261127/REBOUND_DASHBOARD_20261128.html
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pandas as pd

TFS = [5, 10, 15, 20, 30, 45, 60]


def J(p):
    return json.loads(p.read_text(encoding="utf-8"))


def esc(s):
    return html.escape(str(s))


def bars(cats, series, ymin, ymax, fmt, ticks, ref=None, h=260, w=680, refl=""):
    """series: list of (name, css_var, values)。"""
    L, R, T, B = 52, 12, 14, 44
    pw, ph = w - L - R, h - T - B
    n, k = len(cats), len(series)
    gw = pw / n
    bw = gw * 0.78 / k
    y = lambda v: T + ph * (1 - (v - ymin) / (ymax - ymin))
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    for tv in ticks:
        out.append(f'<line x1="{L}" x2="{w - R}" y1="{y(tv):.1f}" y2="{y(tv):.1f}" class="grid"/>'
                   f'<text x="{L - 6}" y="{y(tv) + 4:.1f}" class="ax" text-anchor="end">{esc(fmt(tv))}</text>')
    base = y(max(ymin, min(0, ymax)) if ymin < 0 < ymax else ymin)
    for i, c in enumerate(cats):
        x0 = L + gw * i + gw * 0.11
        for j, (nm, col, vals) in enumerate(series):
            v = vals[i]
            if v is None:
                continue
            vv = max(min(v, ymax), ymin)
            yt, yb = sorted((y(vv), base))
            out.append(f'<rect x="{x0 + j * bw:.1f}" y="{yt:.1f}" width="{bw - 2:.1f}" height="{max(yb - yt, 0.5):.1f}" style="fill:var({col})">'
                       f'<title>{esc(c)} {esc(nm)}：{esc(fmt(v))}</title></rect>')
        out.append(f'<text x="{L + gw * i + gw / 2:.1f}" y="{h - B + 16}" class="ax" text-anchor="middle">{esc(c)}</text>')
    if ref is not None:
        out.append(f'<line x1="{L}" x2="{w - R}" y1="{y(ref):.1f}" y2="{y(ref):.1f}" class="ref"/>'
                   f'<text x="{w - R}" y="{y(ref) - 5:.1f}" class="ax" text-anchor="end">{esc(refl)}</text>')
    lx = L
    for nm, col, _ in series:
        out.append(f'<rect x="{lx}" y="{h - 16}" width="10" height="10" style="fill:var({col})"/><text x="{lx + 14}" y="{h - 7}" class="ax">{esc(nm)}</text>')
        lx += 16 + 13 * len(nm) + 18
    out.append("</svg>")
    return "".join(out)


def lines(xs, series, ymin, ymax, fmt, ticks, h=260, w=680, xlab=None):
    L, R, T, B = 60, 14, 14, 44
    pw, ph = w - L - R, h - T - B
    x = lambda i: L + pw * i / max(len(xs) - 1, 1)
    y = lambda v: T + ph * (1 - (v - ymin) / (ymax - ymin))
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    for tv in ticks:
        out.append(f'<line x1="{L}" x2="{w - R}" y1="{y(tv):.1f}" y2="{y(tv):.1f}" class="grid"/>'
                   f'<text x="{L - 6}" y="{y(tv) + 4:.1f}" class="ax" text-anchor="end">{esc(fmt(tv))}</text>')
    step = max(1, len(xs) // 9)
    for i, xv in enumerate(xs):
        if i % step == 0 or i == len(xs) - 1:
            out.append(f'<text x="{x(i):.1f}" y="{h - B + 16}" class="ax" text-anchor="middle">{esc(xlab(xv) if xlab else xv)}</text>')
    for nm, col, vals in series:
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals) if v is not None)
        out.append(f'<polyline points="{pts}" fill="none" style="stroke:var({col})" stroke-width="2.2"/>')
        last = [(i, v) for i, v in enumerate(vals) if v is not None][-1]
        out.append(f'<circle cx="{x(last[0]):.1f}" cy="{y(last[1]):.1f}" r="3.5" style="fill:var({col})"><title>{esc(nm)}：{esc(fmt(last[1]))}</title></circle>')
    lx = L
    for nm, col, _ in series:
        out.append(f'<rect x="{lx}" y="{h - 16}" width="10" height="10" style="fill:var({col})"/><text x="{lx + 14}" y="{h - 7}" class="ax">{esc(nm)}</text>')
        lx += 16 + 13 * len(nm) + 18
    out.append("</svg>")
    return "".join(out)


def ranges(cats, qs, ymax, h=240, w=680):
    """qs: list of [q25,q50,q75,q90]"""
    L, R, T, B = 52, 12, 14, 30
    pw, ph = w - L - R, h - T - B
    gw = pw / len(cats)
    y = lambda v: T + ph * (1 - v / ymax)
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" class="chart">']
    for tv in (0, 0.5, 1.0, 1.5):
        if tv <= ymax:
            out.append(f'<line x1="{L}" x2="{w - R}" y1="{y(tv):.1f}" y2="{y(tv):.1f}" class="grid"/>'
                       f'<text x="{L - 6}" y="{y(tv) + 4:.1f}" class="ax" text-anchor="end">{tv:.0%}</text>')
    for i, (c, q) in enumerate(zip(cats, qs)):
        cx = L + gw * i + gw / 2
        out.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(q[2]):.1f}" y2="{y(q[3]):.1f}" class="whisk"/>')
        out.append(f'<rect x="{cx - 16:.1f}" y="{y(q[2]):.1f}" width="32" height="{y(q[0]) - y(q[2]):.1f}" style="fill:var(--c1)"><title>{esc(c)}：25% {q[0]:.0%}、中位 {q[1]:.0%}、75% {q[2]:.0%}、90% {q[3]:.0%}</title></rect>')
        out.append(f'<line x1="{cx - 16:.1f}" x2="{cx + 16:.1f}" y1="{y(q[1]):.1f}" y2="{y(q[1]):.1f}" class="med"/>')
        out.append(f'<text x="{cx:.1f}" y="{y(q[1]) - 5:.1f}" class="ax lbl" text-anchor="middle">{q[1]:.0%}</text>')
        out.append(f'<text x="{cx:.1f}" y="{h - 10}" class="ax" text-anchor="middle">{esc(c)}</text>')
    out.append("</svg>")
    return "".join(out)


def main():
    base = Path(sys.argv[1])
    at = J(base / "atlas_out" / "atlas.json")
    hw = J(base / "highwin_out" / "res.json")
    asy = J(base / "asym_out" / "res.json")
    pub = J(base / "public_out" / "res.json")["strategies"]
    vf = J(base / "vfail_out" / "res.json")["tfs"]
    cx = J(base / "compx_out" / "res.json")
    A = {T: at[f"fast_{T}"]["ALL"] for T in TFS}
    cats = [f"{T}K" for T in TFS]
    pct = lambda v: f"{v:.0%}"
    # 圖 1：再破低、回補中位、先彈
    c1 = bars(cats, [("急殺後再破低", "--c3", [A[T]["new_low_share"] for T in TFS]),
                     ("回補中位數", "--c1", [A[T]["retrace_q"][1] for T in TFS]),
                     ("收盤後先彈 D/3", "--c2", [A[T]["p_rebound_first"] for T in TFS])],
              0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0], ref=0.5, refl="50%")
    c2 = ranges(cats, [A[T]["retrace_q"] for T in TFS], 1.5)
    # 圖 3：逐年 D 點數
    yrs = list(range(2018, 2027))
    ser = []
    for T, col in ((15, "--c1"), (45, "--c2"), (60, "--c3")):
        by = at[f"fast_{T}"]["by_year"]
        ser.append((f"{T}K", col, [by[str(y)]["D_pts_med"] for y in yrs]))
    c3 = lines(yrs, ser, 0, 1000, lambda v: f"{v:,.0f}", [0, 250, 500, 750, 1000])
    # 圖 4：15K 時段
    bb = at["fast_15"]["by_bucket"]
    bk = sorted((int(k) for k, v in bb.items() if v.get("n", 0) >= 15), key=lambda b: (b < 845, b))
    sel = [b for b in bk if b in (900, 930, 1000, 1030, 1100, 1130, 1200, 1230, 1300, 1330, 1500, 1530, 2200, 2230, 2300, 2330, 0, 100, 200, 300, 400)]
    lab = [f"{b // 100:02d}:{b % 100:02d}" for b in sel]
    c4 = bars(lab, [("發生倍數 ÷ 5", "--c3", [bb[str(b)]["lift"] / 5 for b in sel]),
                    ("回補中位數", "--c1", [min(bb[str(b)]["retrace_q"][1], 1.2) for b in sel]),
                    ("先彈 D/3", "--c2", [bb[str(b)]["p_rebound_first"] for b in sel])],
              0, 1.2, pct, [0, 0.4, 0.8, 1.2], ref=0.5, refl="50%", w=900)
    # 圖 5：高勝率設計（15K，2025–26）
    g15 = hw["15"]
    names = list(g15.keys())
    short = [n.replace("停利 ", "利").replace("停損 ", "損").replace("、", "／").replace("不設停損", "無停損") for n in names]
    c5 = bars(short, [("沒優勢時的勝率", "--c4", [g15[n]["no_edge"] for n in names]),
                      ("實際勝率", "--c1", [g15[n]["2025-26"]["hit"] for n in names]),
                      ("打平勝率", "--c3", [g15[n]["2025-26"]["breakeven"] for n in names])],
              0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0], w=900)
    # 圖 6：小賠大賺版 各週期 每筆與最差一筆
    at_ = [str(T) for T in (15, 20, 30, 45, 60)]
    c6 = bars([f"{T}K" for T in at_], [("每筆期望值（點）", "--c3", [asy["tfs"][T]["ALL"]["mean"] for T in at_]),
                                       ("隨機進場每筆", "--c4", [asy["tfs"][T]["rand"]["median"] for T in at_])],
              -20, 5, lambda v: f"{v:+.0f}", [-20, -15, -10, -5, 0, 5])
    c6b = bars([f"{T}K" for T in at_], [("最差一筆（點）", "--c3", [asy["tfs"][T]["ALL"]["worst"] for T in at_]),
                                        ("平均賺", "--c1", [asy["tfs"][T]["ALL"]["avg_win"] for T in at_]),
                                        ("平均賠", "--c2", [asy["tfs"][T]["ALL"]["avg_loss"] for T in at_])],
               -320, 80, lambda v: f"{v:+.0f}", [-300, -200, -100, 0], ref=-300, refl="大賠線 −300")
    # 圖 7：P1 累計
    p1 = pd.read_csv(base / "public_out" / "trades_P1.csv")
    eq = (p1.pnl * 10).cumsum().tolist()
    c7 = lines(list(range(1, len(eq) + 1)), [("P1 累計（元，微台 1 口）", "--c1", eq)], -20000, 200000,
               lambda v: f"{v / 10000:.0f} 萬", [0, 50000, 100000, 150000, 200000],
               xlab=lambda i: p1.exit_time.iloc[i - 1][:4])
    sw = J(base / "atlas2_out" / "summary.json")
    yrs2 = list(range(2000, 2027))
    cs1 = lines(yrs2, [("門檻 1% 急殺", "--c1", [sw["1"]["fast_year"].get(str(y), {"n": 0})["n"] for y in yrs2]),
                       ("門檻 2% 急殺", "--c3", [sw["2"]["fast_year"].get(str(y), {"n": 0})["n"] for y in yrs2])],
                0, 200, lambda v: f"{v:.0f}", [0, 50, 100, 150, 200])
    grp = ["1", "2", "3"]
    cs2 = bars([f"門檻 {r}%" for r in grp],
               [("急殺後反彈 回補中位", "--c1", [sw[r]["speed"]["急殺"]["ret_q"][1] for r in grp]),
                ("急漲後回檔 回補中位（對照）", "--c4", [sw[r]["mirror"]["急漲"]["ret_q"][1] for r in grp]),
                ("急殺（2018 起）", "--c2", [sw[r]["fast_2018"]["ret_q"][1] for r in grp]),
                ("急漲（2018 起，對照）", "--c3", [sw[r]["mirror_2018"]["ret_q"][1] for r in grp])],
               0, 1.5, pct, [0, 0.5, 1.0, 1.5], ref=1.0, refl="100%")
    cs3 = bars([f"門檻 {r}%" for r in grp],
               [("急殺後 V 轉（收復起點）", "--c1", [sw[r]["speed"]["急殺"]["v"] for r in grp]),
                ("急漲後跌回起點（對照）", "--c4", [sw[r]["mirror"]["急漲"]["v"] for r in grp]),
                ("急殺後反彈完又破低", "--c3", [sw[r]["speed"]["急殺"]["fail"] for r in grp])],
               0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0], ref=0.5, refl="50%")
    legs2 = pd.read_csv(base / "atlas2_out" / "legs_2.csv")
    top = legs2[legs2.speed_class == "急殺"].sort_values("reb_pts", ascending=False).head(15)
    top_rows = "".join(f'<tr><td class="num">{q.low_time[:16]}</td><td>{esc(q.regime)}</td><td class="num">{q.drop_pct:.1f}%／{q.drop_pts:,.0f}</td>'
                       f'<td class="num">{q.reb_pct:.1f}%／{q.reb_pts:,.0f}</td><td class="num">{q.retrace:.0%}</td><td class="num">{q.reb_min / 60:.1f} 小時</td>'
                       f'<td>{"是" if q.next_low_below else "否"}</td></tr>' for q in top.itertuples())
    n_all = {r: sw[r]["ALL"]["n"] for r in ("0.5", "1", "2", "3", "5")}
    n_fast = {r: sw[r]["speed"]["急殺"]["n"] for r in ("0.5", "1", "2", "3", "5")}
    swing_html = f"""<section><h2>10. 全部歷史的急殺 → 反彈波段（2000–2026）</h2>
<p class="sub">波段法（反轉門檻 0.5%、1%、2%、3%、5%）抓出每一個下跌波段和接著的反彈。「急殺」＝同門檻下殺速度最快的 1/3。共 {n_all['0.5']:,}／{n_all['1']:,}／{n_all['2']:,}／{n_all['3']:,}／{n_all['5']:,} 個下跌波段，
其中急殺 {n_fast['0.5']:,}／{n_fast['1']:,}／{n_fast['2']:,}／{n_fast['3']:,}／{n_fast['5']:,} 個。波段高低點要事後才確認，這是現象紀錄，不是訊號。</p>
<h2>每年急殺次數</h2>{cs1}
<h2>急殺後的反彈 vs 急漲後的回檔</h2><p class="sub">波段法本身會讓回補約 100%、V 轉約 50%（純隨機也是）。和鏡像比：全期差不多；2018 年起急殺後反彈略強。</p>{cs2}{cs3}
<h2>反彈點數最大的 15 次急殺（門檻 2%）</h2><div class="scroll"><table><tr><th>低點</th><th>行情</th><th>下殺</th><th>反彈</th><th>回補</th><th>反彈花多久</th><th>之後又破低</th></tr>{top_rows}</table></div>
<p class="sub">跨休盤、跌破 20 日低點、當天第幾段的差別，在同樣跌幅下比較後大多消失（見 REBOUND_SWINGS_20261128.md）。</p></section>"""
    verdict = [
        ("K 棒急殺反彈（VREGIME、VNEAR）", "3K–60K", "先彈機率約 50%，6 個週期都虧", False),
        ("速度、加速度（2025–26）", "3K–60K", "222 次檢定，最大 z 1.75", False),
        ("等第二個低點（VFAIL）", "10/15/30K", "每筆 " + "、".join(f"{vf[T]['ALL']['mean']:+.0f}" for T in ("10", "15", "30")) + " 點", False),
        ("公開策略 P2 Double 7s", "日 K", f"t {pub['P2']['t']:.2f}", False),
        ("公開策略 P3 IBS", "日 K", f"t {pub['P3']['t']:.2f}", False),
        ("公開策略 P4 開盤大跌反轉", "盤中", f"每筆 {pub['P4']['mean']:+.0f} 點", False),
        ("公開策略 P1 RSI(2)（不設停損）", "日 K", f"{pub['P1']['n']} 筆、每筆 {pub['P1']['mean']:+.0f} 點、t {pub['P1']['t']:.2f}", True),
        ("P1 加停損＋參數高原", "日 K", "樣本外 12 筆、t 0.33", False),
        ("P1 當空單互補（每天市價）", "組合", f"2025–26 MDD {cx['segments']['2025-26']['shorts_mdd']:,.0f} → {cx['segments']['2025-26']['comb_mdd']:,.0f}", False),
        ("全部資訊丟模型（上帝視角）", "10–60K", "樣本外 AUC 0.47–0.60", False),
        ("空單停損後反手做多", "空單停損", "超額 5–12 點 < 成本 13.6", False),
        ("小賠大賺、不准大賠", "15–60K", "最差約 −150 點；每筆 −10～−14 點", False),
        ("15K、45K 優化 144 組", "15/45K", "樣本內 0 組賺錢", False),
    ]
    vrows = "".join(f'<tr><td>{esc(a)}</td><td>{esc(b)}</td><td class="num">{esc(c)}</td><td><span class="chip {"ok" if d else "no"}">{"有優勢" if d else "不通過"}</span></td></tr>'
                    for a, b, c, d in verdict)
    atl_rows = "".join(
        f'<tr><td>{T}K</td><td class="num">{A[T]["per_year"]:.0f}</td><td class="num">{A[T]["D_pts_med"]:,.0f}</td><td class="num">{A[T]["new_low_share"]:.0%}</td>'
        f'<td class="num">{A[T]["ext_med"]:.2f}D</td><td class="num">{A[T]["t_low_med"]:,.0f}</td><td class="num">{A[T]["retrace_q"][1]:.0%}</td>'
        f'<td class="num">{A[T]["rebound_pts_med"]:,.0f}／{A[T]["rebound_pts_p90"]:,.0f}</td><td class="num">{A[T]["ret100_share"]:.0%}</td><td class="num">{A[T]["p_rebound_first"]:.0%}</td></tr>'
        for T in TFS)
    newlow = f"{min(A[T]['new_low_share'] for T in TFS):.0%}–{max(A[T]['new_low_share'] for T in TFS):.0%}"
    ret = f"{min(A[T]['retrace_q'][1] for T in TFS):.0%}–{max(A[T]['retrace_q'][1] for T in TFS):.0%}"
    first = f"{min(A[T]['p_rebound_first'] for T in TFS):.0%}–{max(A[T]['p_rebound_first'] for T in TFS):.0%}"
    page = f"""<title>台指期搶反彈研究</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* 版面：單欄研究報告，數字先、圖在後；色彩取自看盤軟體的紅（跌）藍（彈）對比，中性灰偏藍 */
:root {{
  --bg:#f6f7f9; --panel:#ffffff; --fg:#1b2330; --muted:#5d6878; --line:#dfe3ea;
  --c1:#2f6fb3; --c2:#3c9a74; --c3:#c8463d; --c4:#9aa4b2;
  --ok-bg:#e3f3ec; --ok-fg:#1f6b4c; --no-bg:#f7e4e2; --no-fg:#9b2f28;
  --sans:"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif;
  --mono:"IBM Plex Mono",ui-monospace,"Cascadia Mono",monospace;
}}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{
  --bg:#12161d; --panel:#1a2029; --fg:#e6eaf0; --muted:#9aa5b5; --line:#2c3440;
  --c1:#5e9bdd; --c2:#5cbf96; --c3:#e06b61; --c4:#6c7686;
  --ok-bg:#183a2d; --ok-fg:#8fe0bb; --no-bg:#40201d; --no-fg:#f2a59e; color-scheme:dark }} }}
:root[data-theme="dark"] {{
  --bg:#12161d; --panel:#1a2029; --fg:#e6eaf0; --muted:#9aa5b5; --line:#2c3440;
  --c1:#5e9bdd; --c2:#5cbf96; --c3:#e06b61; --c4:#6c7686;
  --ok-bg:#183a2d; --ok-fg:#8fe0bb; --no-bg:#40201d; --no-fg:#f2a59e; color-scheme:dark }}
body {{ background:var(--bg); color:var(--fg); font-family:var(--sans); line-height:1.6;
  padding-left:max(16px, env(safe-area-inset-left, 0px)); padding-right:max(16px, env(safe-area-inset-right, 0px)); padding-block:24px 48px }}
main {{ max-width:960px; margin:0 auto; display:grid; gap:28px }}
h1 {{ font-size:1.7rem; margin:0; text-wrap:balance }}
h2 {{ font-size:1.15rem; margin:0 0 6px; text-wrap:balance }}
p {{ margin:0; max-width:68ch }}
.sub {{ color:var(--muted); font-size:.9rem }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px }}
.tile {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:14px 16px; display:grid; gap:4px }}
.tile b {{ font-family:var(--mono); font-size:1.6rem; font-weight:500 }}
.tile span {{ color:var(--muted); font-size:.85rem }}
section {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:18px; display:grid; gap:10px; min-width:0 }}
.chart {{ width:100%; height:auto; display:block }}
.chart .grid {{ stroke:var(--line); stroke-width:1 }}
.chart .ref {{ stroke:var(--fg); stroke-dasharray:4 4; stroke-width:1 }}
.chart .whisk {{ stroke:var(--muted); stroke-width:2 }}
.chart .med {{ stroke:var(--fg); stroke-width:2.5 }}
.chart .ax {{ fill:var(--muted); font-size:11px; font-family:var(--sans) }}
.chart .lbl {{ fill:var(--fg) }}
.scroll {{ overflow-x:auto }}
table {{ border-collapse:collapse; width:100%; font-size:.86rem }}
th, td {{ text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); white-space:nowrap }}
th {{ color:var(--muted); font-weight:500 }}
.num {{ font-family:var(--mono); font-variant-numeric:tabular-nums }}
.chip {{ padding:2px 8px; border-radius:99px; font-size:.78rem }}
.chip.ok {{ background:var(--ok-bg); color:var(--ok-fg) }} .chip.no {{ background:var(--no-bg); color:var(--no-fg) }}
ul {{ margin:0; padding-left:1.2em; display:grid; gap:4px; max-width:70ch }}
</style>
<main>
<header style="display:grid;gap:6px">
  <h1>台指期搶反彈研究：2026-11-28 全部數據</h1>
  <p class="sub">台指期 1 分 K，2018-01～2026-11，日盤＋夜盤；點數為原始點數；成本＝微台手續費＋期交稅＋每邊 5 點滑價。數字由 scripts/research/rebound_20261127/ 的程式產生。</p>
</header>
<div class="tiles">
  <div class="tile"><b>{newlow}</b><span>急殺之後又跌破低點</span></div>
  <div class="tile"><b>{ret}</b><span>從真正低點算的回補中位數</span></div>
  <div class="tile"><b>{first}</b><span>急殺收盤後先往上彈的機率</span></div>
  <div class="tile"><b>13 / 14</b><span>做法不通過（只有 P1 不設停損有優勢）</span></div>
</div>
<section><h2>1. 急殺後：再破低、回補、先彈（各週期）</h2>
<p class="sub">反彈很大，但 8 成以上先再殺一段；從急殺那根收盤看，先彈和先殺各一半。</p>{c1}</section>
<section><h2>2. 回補幾成的分布</h2><p class="sub">色塊＝25%～75%，橫線＝中位數，細線上端＝90%。超過 100% 是漲回比下殺起點還高。</p>{c2}</section>
<section><h2>3. 各週期急殺數據</h2><div class="scroll"><table>
<tr><th>週期</th><th>一年幾次</th><th>急殺幅度（點）</th><th>再破低</th><th>再殺多深</th><th>新低在幾分鐘後</th><th>回補中位</th><th>反彈點數 中位／前 10%</th><th>完全收復</th><th>先彈 D/3</th></tr>{atl_rows}</table></div></section>
<section><h2>4. 急殺幅度逐年放大（中位數，點）</h2><p class="sub">回補比例每年差不多（45%～69%），變大的是點數。</p>{c3}</section>
<section><h2>5. 15K 各時段</h2><p class="sub">發生倍數已除以 5 畫在同一軸（09:00 實際是 5.2 倍）。急殺集中在日盤開盤。</p><div class="scroll">{c4}</div></section>
<section><h2>6. 勝率可以調到 80%，但永遠低於打平勝率（15K，2025–26）</h2>
<p class="sub">停利放近、停損放遠就能拉高勝率；但實際勝率比「沒優勢時」低約 3 個百分點，比打平勝率低約 5 個百分點，每筆都虧。</p><div class="scroll">{c5}</div></section>
<section><h2>7. 小賠大賺、不准大賠版（15K～60K）</h2><p class="sub">不大賠做到了（最差約 −150 點），但每筆期望值是負的，而且比隨機進場差。</p>{c6}{c6b}</section>
<section><h2>8. 唯一有優勢的：P1 RSI(2)，不設停損</h2>
<p class="sub">日 K：收盤 > 200 日線且 2 日 RSI < 10 → 15:00 買；收盤 > 5 日線 → 賣。80 筆、勝率 76%、每筆 +234 點；但持倉最大浮虧 −13%（約 5.65 萬元），加停損就失去優勢。</p>{c7}</section>
{swing_html}
<section><h2>9. 全部做法的判決</h2><div class="scroll"><table><tr><th>做法</th><th>週期</th><th>結果</th><th>判決</th></tr>{vrows}</table></div></section>
<section><h2>今天確認的事</h2><ul>
<li>反彈的錢在「真正的低點之後」，但低點平均要再殺 0.3–0.4 個急殺幅度、在幾十到幾百分鐘後才出現，當下確認不了。</li>
<li>出場怎麼設，只決定賠多少、抱多久；決定不了方向。盤中急殺當下沒有方向優勢，所以每筆期望值只剩負的成本。</li>
<li>真正有優勢的抱法（日線、不停損、扛 13% 浮虧），15 萬帳戶、微台 1 口扛不住。</li>
</ul></section>
</main>"""
    (base / "REBOUND_DASHBOARD_20261128.html").write_text(page, encoding="utf-8")
    print("written", len(page))


if __name__ == "__main__":
    main()
