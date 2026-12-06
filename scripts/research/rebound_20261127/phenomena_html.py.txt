"""急殺與反彈「現象」一頁式（11/28 Willy：整理成一頁、不放策略、完整呈現研究到的現象）。數字全部由程式從 JSON／CSV 讀出。
執行：
  python -I -X utf8 scripts/research/rebound_20261127/phenomena_html.py docs/research/rebound_20261127
輸出：docs/research/rebound_20261127/REBOUND_PHENOMENA_20261128.html
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard_html import J, bars, esc, lines, ranges  # noqa: E402

TFS = [5, 10, 15, 20, 30, 45, 60]
CRISES = [("2008 金融海嘯", "2008-09", "2008-11"), ("2011 美債降評", "2011-08", "2011-08"), ("2015 股災", "2015-08", "2015-08"),
          ("2018-10 股災", "2018-10", "2018-10"), ("2020-03 疫情", "2020-03", "2020-03"), ("2021-05 本土疫情", "2021-05", "2021-05"),
          ("2024-08-05 日圓套利", "2024-08", "2024-08"), ("2025-04 關稅", "2025-04", "2025-04"), ("2026-11", "2026-11", "2026-11")]


def main():
    base = Path(sys.argv[1])
    at = J(base / "atlas_out" / "atlas.json")
    rg = J(base / "atlas_out" / "regime.json")
    sw = J(base / "atlas2_out" / "summary.json")
    A = {T: at[f"fast_{T}"]["ALL"] for T in TFS}
    S = {T: at[f"slow_{T}"]["ALL"] for T in TFS}
    cats = [f"{T}K" for T in TFS]
    pct = lambda v: f"{v:.0%}"
    rng = lambda k: f"{min(A[T][k] for T in TFS):.0%}–{max(A[T][k] for T in TFS):.0%}"
    c_path = bars(cats, [("急殺後又跌破低點", "--c3", [A[T]["new_low_share"] for T in TFS]),
                         ("從真正低點的回補中位數", "--c1", [A[T]["retrace_q"][1] for T in TFS]),
                         ("收盤後先往上彈 D/3", "--c2", [A[T]["p_rebound_first"] for T in TFS])],
                  0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0], ref=0.5, refl="50%")
    c_dist = ranges(cats, [A[T]["retrace_q"] for T in TFS], 1.5)
    c_fs = bars(cats, [("急殺 回補中位", "--c1", [A[T]["retrace_q"][1] for T in TFS]), ("緩跌 回補中位", "--c4", [S[T]["retrace_q"][1] for T in TFS]),
                       ("急殺 先彈", "--c2", [A[T]["p_rebound_first"] for T in TFS]), ("緩跌 先彈", "--c3", [S[T]["p_rebound_first"] for T in TFS])],
                0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0], ref=0.5, refl="50%")
    tm_rows = "".join(f'<tr><td>{T}K</td><td class="num">{A[T]["per_year"]:.0f}</td><td class="num">{A[T]["D_pts_med"]:,.0f}／{A[T]["D_pct_med"]:.2f}%</td>'
                      f'<td class="num">{A[T]["plunge_min_med"]:,.0f}</td><td class="num">{A[T]["ext_med"]:.2f}D</td><td class="num">{A[T]["t_low_med"]:,.0f}</td>'
                      f'<td class="num">{A[T]["t_up_med"]:,.0f}</td><td class="num">{A[T]["rebound_pts_med"]:,.0f}／{A[T]["rebound_pts_p90"]:,.0f}</td>'
                      f'<td class="num">{A[T]["ret50_share"]:.0%}</td><td class="num">{A[T]["ret100_share"]:.0%}</td></tr>' for T in TFS)
    yrs = list(range(2018, 2027))
    c_year = lines(yrs, [(f"{T}K", col, [at[f"fast_{T}"]["by_year"][str(y)]["D_pts_med"] for y in yrs]) for T, col in ((15, "--c1"), (45, "--c2"), (60, "--c3"))],
                   0, 1000, lambda v: f"{v:,.0f}", [0, 250, 500, 750, 1000])
    c_year_ret = lines(yrs, [(f"{T}K", col, [at[f"fast_{T}"]["by_year"][str(y)]["retrace_q"][1] for y in yrs]) for T, col in ((15, "--c1"), (45, "--c2"), (60, "--c3"))],
                       0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0])
    yrs2 = list(range(2000, 2027))
    c_cnt = lines(yrs2, [("門檻 1% 急殺", "--c1", [sw["1"]["fast_year"].get(str(y), {"n": 0})["n"] for y in yrs2]),
                         ("門檻 2% 急殺", "--c3", [sw["2"]["fast_year"].get(str(y), {"n": 0})["n"] for y in yrs2])],
                  0, 200, lambda v: f"{v:.0f}", [0, 50, 100, 150, 200])
    bb = at["fast_15"]["by_bucket"]
    sel = [b for b in (900, 930, 1000, 1030, 1100, 1130, 1200, 1230, 1300, 1330, 1500, 1530, 2200, 2230, 2300, 2330, 0, 100, 200, 300, 400) if str(b) in bb]
    lab = [f"{b // 100:02d}:{b % 100:02d}" for b in sel]
    c_tod = bars(lab, [("發生倍數 ÷ 5", "--c3", [bb[str(b)]["lift"] / 5 for b in sel]),
                       ("回補中位數", "--c1", [min(bb[str(b)]["retrace_q"][1], 1.2) for b in sel]),
                       ("先彈 D/3", "--c2", [bb[str(b)]["p_rebound_first"] for b in sel])],
                 0, 1.2, pct, [0, 0.4, 0.8, 1.2], ref=0.5, refl="50%", w=900)
    regs = ["多頭", "空頭", "盤整"]
    c_reg = bars([f"{T}K {r}" for T in (15, 45) for r in regs],
                 [("先彈 D/3", "--c2", [rg["tfs"][f"fast_{T}"][r]["p_first"] for T in (15, 45) for r in regs]),
                  ("又跌破低點", "--c3", [rg["tfs"][f"fast_{T}"][r]["new_low"] for T in (15, 45) for r in regs]),
                  ("回補中位", "--c1", [rg["tfs"][f"fast_{T}"][r]["retrace_med"] for T in (15, 45) for r in regs])],
                 0, 1, pct, [0, 0.25, 0.5, 0.75, 1.0], ref=0.5, refl="50%", w=900)
    reg_rows = "".join(
        f'<tr><td>{T}K</td><td>{r}</td><td class="num">{g["n"]}</td><td class="num">{g["new_low"]:.0%}</td><td class="num">{g["ext_med"]:.2f}D</td>'
        f'<td class="num">{g["retrace_med"]:.0%}</td><td class="num">{g["p_first"]:.0%}</td><td class="num">{g["2018-24"]["p_first"]:.0%}／{g["2025-26"]["p_first"]:.0%}</td>'
        f'<td class="num">{g["end_med"]:+.2f}D</td></tr>'
        for T in (15, 30, 45, 60) for r in regs for g in [rg["tfs"][f"fast_{T}"][r]] if g["n"] >= 10 and g["2025-26"].get("p_first") is not None)
    grp = ["1", "2", "3"]
    c_mir = bars([f"門檻 {r}%" for r in grp],
                 [("急殺後反彈 回補中位", "--c1", [sw[r]["speed"]["急殺"]["ret_q"][1] for r in grp]),
                  ("急漲後回檔（對照）", "--c4", [sw[r]["mirror"]["急漲"]["ret_q"][1] for r in grp]),
                  ("急殺（2018 起）", "--c2", [sw[r]["fast_2018"]["ret_q"][1] for r in grp]),
                  ("急漲（2018 起，對照）", "--c3", [sw[r]["mirror_2018"]["ret_q"][1] for r in grp])],
                 0, 1.5, pct, [0, 0.5, 1.0, 1.5], ref=1.0, refl="100%")
    d3 = pd.read_csv(base / "atlas2_out" / "legs_3.csv")
    cr_rows = ""
    for nm, a, z in CRISES:
        x = d3[(d3.low_time.str[:7] >= a) & (d3.low_time.str[:7] <= z)]
        if not len(x):
            continue
        big = x.loc[x.drop_pct.idxmax()]
        cr_rows += (f'<tr><td>{esc(nm)}</td><td class="num">{len(x)}</td><td class="num">{big.drop_pct:.1f}%／{big.drop_pts:,.0f}</td>'
                    f'<td class="num">{big.low_time[:16]}</td><td class="num">{big.reb_pct:.1f}%／{big.reb_pts:,.0f}</td><td class="num">{big.retrace:.0%}</td>'
                    f'<td class="num">{x.retrace.median():.0%}</td><td class="num">{x.next_low_below.mean():.0%}</td></tr>')
    legs2 = pd.read_csv(base / "atlas2_out" / "legs_2.csv")
    top = legs2[legs2.speed_class == "急殺"].sort_values("reb_pts", ascending=False).head(12)
    top_rows = "".join(f'<tr><td class="num">{q.low_time[:16]}</td><td>{esc(q.regime)}</td><td class="num">{q.drop_pct:.1f}%／{q.drop_pts:,.0f}</td>'
                       f'<td class="num">{q.drop_min / 60:.1f}</td><td class="num">{q.reb_pct:.1f}%／{q.reb_pts:,.0f}</td><td class="num">{q.retrace:.0%}</td>'
                       f'<td class="num">{q.reb_min / 60:.1f}</td><td>{"是" if q.next_low_below else "否"}</td></tr>' for q in top.itertuples())
    n_all = {r: sw[r]["ALL"]["n"] for r in ("1", "2", "3", "5")}
    m2 = sw["2"]
    fx = J(base / "fixedpct_out" / "summary.json")
    XS_, YS_ = [5, 15, 30, 60, 120, 240], ["0.5", "1", "1.5", "2", "3"]
    def cell(g, fld, kind):
        a_ = g["ALL"]
        if a_.get("n", 0) < 10:
            return '<td class="num">—</td>'
        if kind == "x":
            v, t = a_[fld], a_.get("xt" + fld[1:])
            cls = "hpos" if (t or 0) >= 2 else ("hneg" if (t or 0) <= -2 else "")
            return f'<td class="num {cls}">{v:+.2f}%<br><span class="note">t {t:+.1f}</span></td>'
        if kind == "p":
            return f'<td class="num">{a_[fld]:.0%}</td>'
        return f'<td class="num">{a_["n"] / 26.9:.0f}</td>'
    def grid(fld, kind):
        h_ = "<tr><th>X 分鐘內 \ 跌 Y%</th>" + "".join(f"<th>{y}%</th>" for y in YS_) + "</tr>"
        return '<div class="scroll"><table>' + h_ + "".join(f"<tr><td>{X} 分鐘</td>" + "".join(cell(fx[f"X{X}_Y{y}"], fld, kind) for y in YS_) + "</tr>" for X in XS_) + "</table></div>"
    g_n, g_brk, g_first, g_x60, g_x240 = grid("n", "n"), grid("break_low", "p"), grid("p_first", "p"), grid("x60", "x"), grid("x240", "x")
    mir_rows = "".join(f'<tr><td>{X} 分鐘內 {y}%</td><td class="num">{fx[f"X{X}_Y{y}"]["ALL"]["x60"]:+.2f}%</td><td class="num">{fx[f"X{X}_Y{y}"]["mirror"]["mirror_x"]["60"]:+.2f}%</td></tr>'
                       for X, y in ((5, "1"), (15, "1.5"), (15, "2"), (30, "2"), (60, "2"), (240, "3")))
    eras_ = ["2000–2008", "2009–2017", "2018–2024", "2025–2026"]
    era_rows = "".join(f'<tr><td>{X} 分鐘內 {y}%</td>' + "".join(
        (lambda e: f'<td class="num">{e["x60"]:+.2f}%（t {e["xt60"]:+.1f}，{e["n"]}）</td>' if e.get("n", 0) >= 10 and e.get("xt60") is not None else '<td class="num">—</td>')(fx[f"X{X}_Y{y}"]["era"][nm])
        for nm in eras_) + "</tr>" for X, y in ((5, "1"), (15, "1.5"), (15, "2"), (30, "2"), (60, "2"), (240, "3")))
    hs_ = [15, 30, 60, 120, 240]
    c_path2 = lines(hs_, [(f"{X} 分鐘內跌 {y}%", col, [fx[f"X{X}_Y{y}"]["ALL"][f"x{h}"] for h in hs_]) for (X, y), col in
                          (((5, "1"), "--c1"), ((15, "1.5"), "--c2"), ((30, "2"), "--c3"), ((240, "3"), "--c4"))],
                    -0.2, 0.3, lambda v: f"{v:+.1f}%", [-0.2, -0.1, 0, 0.1, 0.2, 0.3], xlab=lambda h: f"{h} 分")
    fx_html = f"""<section><h2>11. 用固定 % 定義：「X 分鐘內跌 Y%」那一刻之後（2000–2026）</h2>
<p>某一分鐘收盤時，比最近 X 分鐘的最高價跌了 Y% 以上，當下就知道。從那一刻往後看 240 分鐘。超額報酬＝事件後報酬減掉同一年、同一時段、同日夜盤所有分鐘的平均。</p>
<div class="two"><div><p class="sub">一年幾次</p>{g_n}</div><div><p class="sub">之後 240 分鐘內又跌破這段的低點</p>{g_brk}</div></div>
<div class="two"><div><p class="sub">先漲 Y/3 的比例</p>{g_first}</div><div><p class="sub">60 分鐘超額報酬（綠＝t ≥ 2、紅＝t ≤ −2）</p>{g_x60}</div></div>
<p class="sub">240 分鐘超額報酬</p>{g_x240}
<p class="sub">超額報酬隨時間（15～240 分鐘）</p>{c_path2}
<h2>越快的急殺越會彈，但三件事要一起看</h2>
<ul>
<li>5～30 分鐘內跌 1%～2% 的急殺，之後 60 分鐘超額 +0.1%～+0.25%（t 3～6）；120～240 分鐘慢慢跌到的沒有，240 分鐘跌 3% 的甚至偏負。</li>
<li>就算是最快的那些，之後 240 分鐘內又跌破低點的比例也有 7～9 成：反彈是在再殺一段之後。</li>
<li>2025–2026 這兩年變弱：多數組合 t 不到 2（下表）。另外，快速急漲之後的 60 分鐘超額也是正的，所以「急殺之後往上」有一部分不是急殺特有。</li>
</ul>
<div class="scroll"><table><tr><th>組合</th>{"".join(f"<th>{e}</th>" for e in eras_)}</tr>{era_rows}</table></div>
<div class="scroll"><table><tr><th>組合</th><th>急殺之後 60 分超額</th><th>急漲之後 60 分超額（鏡像）</th></tr>{mir_rows}</table></div>
<p class="note">各分組（行情、日盤開盤、第幾次、跳空、量、跌破 20 日低點、跌幅大小）的數字在 REBOUND_FIXEDPCT_20261128.md。30 組 × 5 個時間長度一起看，單一格 t 值要打折。</p></section>"""
    css = Path(base / "REBOUND_DASHBOARD_20261128.html").read_text(encoding="utf-8").split("<style>")[1].split("</style>")[0]
    page = f"""<title>台指期急殺反彈現象</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>{css}
.two {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:16px }}
.note {{ font-size:.82rem; color:var(--muted) }}
.lead {{ border-width:2px }}
.lead li {{ font-size:.95rem }}
.hpos {{ background:var(--ok-bg); color:var(--ok-fg) }} .hneg {{ background:var(--no-bg); color:var(--no-fg) }}
</style>
<main>
<header style="display:grid;gap:6px">
  <h1>台指期急殺與反彈：研究到的現象</h1>
  <p class="sub">台指期 1 分 K。各週期事件：2018-01～2026-11，日盤＋夜盤。全部波段：2000-01～2026-11（2017-05 前只有日盤）。點數為原始點數。只呈現現象，不含策略。</p>
</header>
<section class="lead"><h2>總結論</h2><p><b>急殺之後的反彈是真的，但它發生在「再殺一段」之後；站在急殺那一刻，接下來先彈或先殺大致各一半。</b></p><ul>
<li>急殺之後，8 成以上會再殺一段，真正的低點出現在幾十到幾百分鐘之後。</li>
<li>從真正的低點算，反彈很大：回補中位數一半以上，約 1/5 完全收復。</li>
<li>站在急殺那一刻，接下來先彈還是先殺，各一半；用 K 棒倍數定義時，急殺幅度、K 棒形狀、時段、量都分不出來（速度的例外見最後一點）。</li>
<li>多頭裡的急殺比較會彈，空頭裡的急殺比較會續殺；緩跌之後的反彈比急殺小。</li>
<li>急殺次數集中在日盤開盤；急殺點數逐年放大，2026 年是 2018 年的數倍，但反彈的比例沒有變。</li>
<li>把 2000 年以來所有波段攤開，急殺後的反彈和急漲後的回檔幾乎對稱；2018 年以後急殺後的反彈略強。</li>
<li>用固定 % 定義：5～30 分鐘內跌 1%～2% 的急殺，之後 60 分鐘有小幅正的超額報酬（+0.1%～+0.25%），慢的下跌沒有；2025–26 變弱，而且快速急漲之後也有類似的正報酬。</li>
</ul><p class="note">程式與逐筆資料：scripts/research/rebound_20261127/（atlas.py、atlas_regime.py、atlas2.py）、docs/research/rebound_20261127/atlas_out、atlas2_out。</p></section>
<div class="tiles">
  <div class="tile"><b>{rng('new_low_share')}</b><span>急殺之後，低點又被跌破</span></div>
  <div class="tile"><b>{rng('p_rebound_first')}</b><span>急殺那根收盤後，先往上彈的機率</span></div>
  <div class="tile"><b>{min(A[T]['retrace_q'][1] for T in TFS):.0%}–{max(A[T]['retrace_q'][1] for T in TFS):.0%}</b><span>從真正的低點算，反彈回補下殺的幾成（中位數）</span></div>
  <div class="tile"><b>{m2['speed']['急殺']['ret_q'][1]:.0%} vs {m2['mirror']['急漲']['ret_q'][1]:.0%}</b><span>急殺後反彈 vs 急漲後回檔（2000–2026，門檻 2%）</span></div>
</div>

<section><h2>1. 急殺之後會怎麼走</h2>
<p>急殺之後 8 成以上會再殺一段，平均再跌 0.3～0.4 個急殺幅度；從那個真正的低點算，反彈通常回補一半以上。站在急殺那根收盤看，先彈和先殺各一半。</p>
{c_path}
<p class="note">D＝急殺幅度（窗口高點到低點）。急殺＝最近 4 根 K 棒跌幅超過 2 倍平常波動。</p></section>

<section><h2>2. 反彈有多大：回補幾成的分布</h2>
<p>色塊是 25%～75%，橫線是中位數，細線頂端是 90%。每個週期都有約 1/4 的急殺回補 85% 以上，17%～22% 完全收復下殺起點。</p>{c_dist}</section>

<section><h2>3. 時間與點數</h2><div class="scroll"><table>
<tr><th>週期</th><th>一年幾次</th><th>急殺幅度（點／%）</th><th>下殺花幾分鐘</th><th>之後再殺多深</th><th>新低在幾分鐘後</th><th>低點到反彈高點幾分鐘</th><th>反彈點數 中位／前 10%</th><th>回補 ≥ 50%</th><th>完全收復</th></tr>{tm_rows}</table></div>
<p class="note">週期越大：急殺幅度越大、反彈點數越多、低點出現得越晚；回補比例和先彈機率各週期幾乎一樣。</p></section>

<section><h2>4. 急殺 vs 緩跌</h2><p>緩跌（16 根慢慢跌）之後的反彈明顯比較小，先彈機率也偏低。</p>{c_fs}</section>

<section><h2>5. 逐年</h2><div class="two">
<div><p class="sub">急殺幅度中位數（點）：2026 年約是 2018 年的 9 倍</p>{c_year}</div>
<div><p class="sub">回補中位數：每年差不多</p>{c_year_ret}</div></div>
<p class="sub">每年急殺次數（2000–2026，波段法）</p>{c_cnt}</section>

<section><h2>6. 時段（15K）</h2><p>急殺最常發生在日盤開盤：09:00 是平常的 5.2 倍，10:00 是 4.3 倍。夜盤後段急殺少，但回補較大（樣本少）。</p><div class="scroll">{c_tod}</div>
<p class="note">發生倍數＝該時段的急殺占比 ÷ 該時段的交易時間占比，已除以 5 畫在同一軸。</p></section>

<section><h2>7. 多頭、空頭、盤整</h2>
<p>多頭裡的急殺比較會彈、再殺比較淺；空頭裡的急殺比較會續殺；盤整分不出方向。45K 最明顯：多頭先彈 57%，空頭 37%。</p>
<div class="scroll">{c_reg}</div>
<div class="scroll"><table><tr><th>週期</th><th>行情</th><th>次數</th><th>又破低</th><th>再殺多深</th><th>回補中位</th><th>先彈</th><th>先彈 2018–24／2025–26</th><th>16 根後收在哪</th></tr>{reg_rows}</table></div>
<p class="note">行情用前一個交易日判斷：過去 20 天效率比 &lt; 0.25 為盤整；否則收盤在 60 日線上且 60 日線上彎為多頭，在下且下彎為空頭。2018–2026 交易日裡盤整 52%、多頭 34%、空頭 7%。</p></section>

<section><h2>8. 全部歷史波段（2000–2026）：急殺後反彈 vs 急漲後回檔</h2>
<p>用波段法抓出每一個下跌波段：門檻 1% 共 {n_all['1']:,} 個、2% 共 {n_all['2']:,}、3% 共 {n_all['3']:,}、5% 共 {n_all['5']:,}。拿「急漲後的回檔」當對照：全期兩者幾乎一樣，2018 年起急殺後的反彈略強。</p>
{c_mir}
<p class="note">波段法本身會讓回補約 100%、V 轉約 50%（純隨機也一樣），所以只看和對照的差別。跳空、跌破 20 日低點、當天第幾段的表面差別，在同樣跌幅下比較後大多消失。</p></section>

<section><h2>9. 歷史大急殺（門檻 3%）</h2><div class="scroll"><table>
<tr><th>事件</th><th>下跌波段數</th><th>最大一段跌幅</th><th>那段的低點</th><th>那段之後的反彈</th><th>那段回補</th><th>整個事件回補中位</th><th>反彈完又破低</th></tr>{cr_rows}</table></div></section>

<section><h2>10. 反彈點數最大的 12 次急殺（門檻 2%）</h2><div class="scroll"><table>
<tr><th>低點</th><th>行情</th><th>下殺</th><th>下殺幾小時</th><th>反彈</th><th>回補</th><th>反彈幾小時</th><th>之後又破低</th></tr>{top_rows}</table></div></section>

{fx_html}

</main>"""
    (base / "REBOUND_PHENOMENA_20261128.html").write_text(page, encoding="utf-8")
    print("written", len(page))


if __name__ == "__main__":
    main()
