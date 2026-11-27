"""S3_S 空方波動率壓縮策略 一頁式（版型同 scripts/research/s16_streak_20261118/boss_onepage.py 與 portfolio_onepage.py）。
新版 v1.9.7（在場停損加 1.5% 上限）vs 現行 v1.9.6，數字全部由 MC 報表交易重算（大台 2 口 ÷20 → 微台 2 口）。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_onepage.py <新版 MC.xls> <現行 MC.xls> <out.png> [資金=150000（空方帳戶，Willy 11/21）]
"""
import datetime as dt
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402

plt.rcParams.update({"font.family": "Microsoft JhengHei", "axes.unicode_minus": False})
BG, PANEL, GRID = "#141517", "#1d1e21", "#2c2d31"
NEWBG, OLDBG = "#2a2214", "#15202e"
INK, INK2, INK3 = "#f2f2f0", "#b9bab6", "#85867f"
NEW, OLD, HL = "#c98500", "#3987e5", "#f0b429"


def stats(path, cap, A, END):
    T = []
    for t in trades(load(path)):
        T.append((dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M"), t["net_ntd"] / 20))
    T.sort()
    yrs = (END - A).total_seconds() / 86400 / 365.25
    eq = pk = mdd = 0.0
    for _, v in T:
        eq += v; pk = max(pk, eq); mdd = max(mdd, pk - eq)
    n = len(T)
    x = dict(n=n, net=eq, mdd=mdd, mddp=mdd / cap * 100, ann=eq / cap / yrs * 100, win=sum(v > 0 for _, v in T) / n,
             exp=eq / n, worst=min(v for _, v in T), curve=T, yr={})
    for y in range(A.year, END.year + 1):
        v = [p for d, p in T if d.year == y]
        x["yr"][y] = dict(n=len(v), net=sum(v), win=(sum(p > 0 for p in v) / len(v)) if v else None)
    return x


def main():
    newp, oldp, out = sys.argv[1:4]
    cap = float(sys.argv[4]) if len(sys.argv) > 4 else 150_000
    A, END = dt.datetime(2019, 5, 23), dt.datetime(2026, 11, 20, 23, 59)
    b, o = stats(newp, cap, A, END), stats(oldp, cap, A, END)
    years = list(range(A.year, END.year + 1))
    W = 9.0
    H = 18.2 + 0.37 * (len(years) - 4)
    L0, R0 = 0.5, 8.5
    fig = plt.figure(figsize=(W, H), dpi=150, facecolor=BG)
    tr = fig.dpi_scale_trans
    rend = fig.canvas.get_renderer()

    def T(x, y, s, size=11, color=INK, weight="normal", ha="left", va="top"):
        return fig.text(x, H - y, s, transform=tr, fontsize=size, color=color, fontweight=weight, ha=ha, va=va)

    def rich(x, y, parts, size, weight="bold"):
        for s, c in parts:
            t = T(x, y, s, size, c, weight)
            x += t.get_window_extent(rend).width / fig.dpi

    def hline(y, x0=L0, x1=R0, color=GRID, lw=0.8):
        fig.add_artist(plt.Line2D([x0, x1], [H - y, H - y], transform=tr, color=color, lw=lw))

    def box(x, y, w, h, fc):
        fig.add_artist(FancyBboxPatch((x, H - y - h), w, h, boxstyle="round,pad=0,rounding_size=0.06",
                                      transform=tr, facecolor=fc, edgecolor="none"))

    no_worse = all(b["yr"][y]["net"] >= o["yr"][y]["net"] for y in years)
    # 1. 標題與結論
    y = 0.45
    T(L0, y, "空方波動率壓縮策略", 21, INK, "bold"); y += 0.62
    rich(L0, y, [("只多一條停損上限：最深回落 ", INK), (f"{o['mddp']:.0f}% → {b['mddp']:.0f}%", HL), ("，", INK)], 15.5)
    y += 0.40
    rich(L0, y, [("年化報酬 ", INK), (f"{o['ann']:.0f}% → {b['ann']:.0f}%", HL),
                 (f"，{A.year}–{END.year} {'每一年都不比現行版差' if no_worse else ''}。", INK)], 15.5)
    y += 0.62

    # 2. 賺什麼／憑什麼／最不適合
    bh = 1.95
    cw = (R0 - L0 - 0.2) / 2
    box(L0, y, cw, bh, PANEL); box(L0 + cw + 0.2, y, cw, bh, PANEL)
    xl, xr = L0 + 0.2, L0 + cw + 0.4
    T(xl, y + 0.16, "賺什麼錢", 10, INK3)
    T(xl, y + 0.40, "盤整壓縮之後，往下跌破的那一段急跌", 12, INK, "bold")
    T(xl, y + 0.78, "憑什麼賺錢", 10, INK3)
    for k, s in enumerate(("跌破後走得遠：停利那幾筆平均賺 448 點", "錯了砍得快：虧損擴大前，看到反彈訊號就出場", "盤整、弱多頭不進場，不硬做")):
        T(xl, y + 1.02 + k * 0.28, f"・{s}", 11, INK)
    T(xr, y + 0.16, "最不適合哪些行情", 10, INK3)
    for k, s in enumerate(("沒有先盤整就直接崩", "慢慢陰跌、通道不會縮窄", "跌破後馬上拉回的假跌破", "熊市裡上下來回震盪")):
        T(xr, y + 0.44 + k * 0.32, f"・{s}", 11, INK)
    y += bh + 0.2

    # 3. 新版四個數字
    kp = [("每口每筆期望值", f"{b['exp'] / 2:,.0f} 元"), ("年化報酬", f"{b['ann']:.1f}%"),
          ("勝率", f"{b['win'] * 100:.1f}%"), ("最深回落（MDD）", f"{b['mddp']:.1f}%")]
    tw = (R0 - L0 - 0.15 * 3) / 4
    for k, (lab, v) in enumerate(kp):
        x = L0 + k * (tw + 0.15)
        box(x, y, tw, 0.95, PANEL)
        T(x + 0.15, y + 0.13, f"新版　{lab}", 9.5, INK2)
        T(x + 0.15, y + 0.42, v, 19, HL, "bold")
    y += 0.95 + 0.5

    # 4. 這次優化了什麼
    T(L0, y, "這次優化了什麼", 13, INK, "bold"); y += 0.38
    for s in ("停損加上限：最多虧到進場價往上 1.5%（週末、連假跳空除外）",
              f"單筆最大虧損：{o['worst']:,.0f} → {b['worst']:,.0f} 元",
              f"最深回落（MDD）：{o['mdd']:,.0f} → {b['mdd']:,.0f} 元（少 {(1 - b['mdd'] / o['mdd']) * 100:.0f}%）"):
        T(L0, y, f"・{s}", 11.5, INK); y += 0.30
    y += 0.3

    # 5. 前後差異
    T(L0, y, "前後差異", 13, INK, "bold"); y += 0.40
    cx = [L0, 3.0, 4.6, 6.2]
    t0 = y - 0.08
    for x, s in zip(cx, ["項目", "現行", "新版", "變化"]):
        T(x, y, s, 9.5, HL if s == "新版" else INK3, "bold")
    y += 0.30; hline(y)
    rows = [("年化報酬", f"{o['ann']:.1f}%", f"{b['ann']:.1f}%", f"+{b['ann'] - o['ann']:.1f} 個百分點"),
            ("最深回落（佔資金）", f"{o['mddp']:.1f}%", f"{b['mddp']:.1f}%", f"少 {(1 - b['mdd'] / o['mdd']) * 100:.0f}%"),
            ("單筆最大虧損", f"{o['worst']:,.0f} 元", f"{b['worst']:,.0f} 元", f"少虧 {b['worst'] - o['worst']:,.0f} 元"),
            ("勝率", f"{o['win'] * 100:.1f}%", f"{b['win'] * 100:.1f}%", "不變" if abs(b['win'] - o['win']) < 1e-9 else f"{(b['win'] - o['win']) * 100:+.1f} 個百分點"),
            ("每口每筆平均賺", f"{o['exp'] / 2:,.0f} 元", f"{b['exp'] / 2:,.0f} 元", f"多 {(b['exp'] / o['exp'] - 1) * 100:.0f}%")]
    for r in rows:
        y += 0.10
        for x, s in zip(cx, r):
            T(x, y, s, 11.5 if x == 4.6 else 10.5, HL if x == 4.6 else INK, "bold" if x == 4.6 else "normal")
        y += 0.27; hline(y)
    fig.add_artist(FancyBboxPatch((4.5, H - y - 0.06), 1.45, y + 0.06 - t0, boxstyle="round,pad=0,rounding_size=0.05",
                                  transform=tr, facecolor="none", edgecolor=HL, lw=1.6))
    y += 0.5

    # 6. 累積獲利
    T(L0, y, "累積獲利：新版較高，而且中途回落較小", 13, INK, "bold"); y += 0.32
    rich(L0, y, [("━ ", NEW), ("新版", INK2), ("    ━ ", OLD), ("現行版", INK2), ("    ● ", "#e66767"), ("新版創新高", INK2), ("    單位：萬元", INK3)], 9.5, "normal")
    y += 0.30
    ch_h = 2.7
    ax = fig.add_axes([(L0 + 0.55) / W, (H - y - ch_h) / H, (R0 - L0 - 1.75) / W, ch_h / H], facecolor=BG)
    for name, x_, col in (("現行版", o, OLD), ("新版", b, NEW)):
        d, cum, s = [A], [0.0], 0.0
        for dt_, v in x_["curve"]:
            s += v; d.append(dt_); cum.append(s / 10000)
        d.append(END); cum.append(cum[-1])
        ax.plot(d, cum, color=col, lw=2, drawstyle="steps-post")
        if name == "新版":
            pk = 0.0; hx, hy = [], []
            for dd_, cc in zip(d[1:-1], cum[1:-1]):
                if cc > pk:
                    pk = cc; hx.append(dd_); hy.append(cc)
            ax.scatter(hx, hy, s=22, color="#e66767", edgecolors=BG, linewidths=0.8, zorder=5)
        off = 0.6 if name == "新版" else -0.6
        ax.text(END, cum[-1] + off, f"  {name} {cum[-1]:.1f} 萬", color=INK, fontsize=10, va="center",
                fontweight="bold" if name == "新版" else "normal")
    ax.axhline(0, color=INK3, lw=0.8, ls=(0, (3, 3)))
    ax.grid(axis="y", color=GRID, lw=0.6)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(colors=INK3, labelsize=9, length=0)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(A, END)
    y += ch_h + 0.5

    # 7. 逐年表
    T(L0, y, f"逐年績效：{len(years)} 年裡每一年，新版都不比現行版差" if no_worse else "逐年績效", 13, INK, "bold"); y += 0.42
    gx = [(L0, 1.95), (1.95, 5.75), (5.75, 7.35), (7.35, R0)]
    tbl_top = y
    tbl_h = 0.32 + 0.30 + (len(years) + 1) * 0.37 + 0.05
    for (x0, x1), fc in zip(gx[1:3], (NEWBG, OLDBG)):
        fig.add_artist(Rectangle((x0, H - tbl_top - tbl_h), x1 - x0 - 0.04, tbl_h, transform=tr, facecolor=fc, edgecolor="none"))
    T((gx[1][0] + gx[1][1]) / 2, y + 0.05, "新版", 10, HL, "bold", ha="center")
    T((gx[2][0] + gx[2][1]) / 2, y + 0.05, "現行版", 10, OLD, "bold", ha="center")
    T((gx[3][0] + gx[3][1]) / 2, y + 0.05, "差異", 10, INK2, "bold", ha="center")
    y += 0.32
    cols = [(L0 + 0.05, "年", "left"), (2.55, "筆數", "right"), (3.65, "淨利", "right"), (4.75, "報酬率", "right"),
            (5.6, "勝率", "right"), (6.65, "報酬率", "right"), (7.25, "勝率", "right"), (R0 - 0.05, "新版多賺", "right")]
    for x, s, ha in cols:
        T(x, y, s, 9.5, INK3, ha=ha)
    y += 0.30; hline(y)
    pct = lambda w: "—" if w is None else f"{w * 100:.0f}%"
    rws = []
    for yr in years:
        nb, no = b["yr"][yr], o["yr"][yr]
        lab = f"{yr}（至 {END:%m/%d}）" if yr == END.year else (f"{yr}（{A:%m/%d} 起）" if yr == A.year else str(yr))
        rws.append([lab, f"{nb['n']}", f"{nb['net']:,.0f}", f"{nb['net'] / cap * 100:.1f}%", pct(nb["win"]),
                    f"{no['net'] / cap * 100:.1f}%", pct(no["win"]), f"{nb['net'] - no['net']:+,.0f}"])
    rws.append(["全期合計", f"{b['n']}", f"{b['net']:,.0f}", f"年化 {b['ann']:.1f}%", f"{b['win'] * 100:.0f}%",
                f"年化 {o['ann']:.1f}%", f"{o['win'] * 100:.0f}%", f"{b['net'] - o['net']:+,.0f}"])
    for i, r in enumerate(rws):
        last = i == len(rws) - 1
        y += 0.10
        for (x, _, ha), s in zip(cols, r):
            T(x, y, s, 10.5, HL if (last and x == 4.75) else INK, "bold" if last else "normal", ha=ha)
        y += 0.27; hline(y)
    y += 0.4

    # 8. 註腳
    T(L0, y, f"數字來源：下單軟體 MultiCharts 回測，和電腦模擬逐筆一致。每筆 2 口微台；報酬率以資金 {cap:,.0f} 計（{'空方帳戶' if cap == 150000 else '2 口保證金'}）。", 8.8, INK3); y += 0.24
    T(L0, y, f"回測時間：{A:%Y/%m/%d}～{END:%Y/%m/%d}。獲利集中在 2025–2026 年大波動期間；2023 年全年沒有交易。", 8.8, INK3); y += 0.24
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=BG)
    print(f"{out} 用到 {y:.2f}/{H:.2f} 吋")
    print("KPI:", kp); print("rows:", rows); print("yr:", rws)


if __name__ == "__main__":
    main()
