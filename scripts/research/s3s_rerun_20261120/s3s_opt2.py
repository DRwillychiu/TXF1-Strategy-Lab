"""S3_S 第二輪優化（標準：docs/ops/S3S_rerun_20261120/S3S_opt2_criteria_20261121.md，看結果前寫死）。推論。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_opt2.py <TXF1 1 分鐘.txt> <S3_S v1.9.7 MC 報表.xls> <out.md>
基準＝v1.9.7（停損上限 1.5%）。先核對重播 vs MC v1.9.7，再跑 A（1 分鐘警報）、B（停利／移動停利）兩組參數格。
"""
import datetime as dt, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402
import s3s_exit_replay as R  # noqa: E402

f1, rep, out = sys.argv[1:4]
m = R.Market(f1)
T = trades(load(rep))
for t in T:
    t["e"] = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M"); t["x"] = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M")
BASE = dict(cap_pct=1.5)
def S(**kw):
    return R.summary(R.run(m, T, **{**BASE, **kw}))
b = S()
mc = sum(t["net_ntd"] for t in T) / 20
L = ["# S3_S 第二輪優化（Python 重播，推論）", "", f"- 基準 v1.9.7 重播淨利 {b['net']:,.0f} vs MC {mc:,.0f}（差 {(b['net'] - mc) / mc * 100:+.1f}%）", ""]
hdr = ["| 版本 | 筆數 | 淨利 | 最深回落 | 單筆最大虧 | 優化期 | 樣本外 | 2022 | 勝率 | 判定 |", "|---|---|---|---|---|---|---|---|---|---|"]
def ok(s):
    return [s["net"] >= 1.10 * b["net"], s["mdd"] <= b["mdd"], s["worst"] >= b["worst"], s["a"] >= b["a"], s["b"] >= 0.9 * b["b"], s["y22"] >= b["y22"] - 2000]
def line(name, s, extra=""):
    return f"| {name} | {s['n']} | {s['net']:,.0f} | {s['mdd']:,.0f} | {s['worst']:,.0f} | {s['a']:,.0f} | {s['b']:,.0f} | {s['y22']:,.0f} | {s['win']:.0f}% | {extra} |"
def grid(title, xs, ys, kx, ky):
    res = {(x, y): S(**{kx: x, ky: y}) for x in xs for y in ys}
    rows = [f"## {title}", ""] + hdr + [line("基準 v1.9.7", b)]
    passed = []
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            s = res[(x, y)]; c = ok(s)
            nb = [res[(xs[a], ys[bb])] for a, bb in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)) if 0 <= a < len(xs) and 0 <= bb < len(ys)]
            plat = all(n["net"] >= b["net"] for n in nb)
            flag = "".join("✓" if z else "✗" for z in c) + ("✓" if plat else "✗")
            if all(c) and plat: passed.append((x, y))
            rows.append(line(f"{kx}={x}, {ky}={y}", s, ("**通過**" if all(c) and plat else "—") + f" {flag}"))
    return rows, res, passed
La, ra, pa = grid("A 1 分鐘警報（啟動門檻 × 評分門檻）", (20, 30, 40, 50), (35, 40, 45, 50), "ml_act", "ml_thr")
off = S(ml_on=False)
La.append(line("1 分鐘警報整個關掉（對照）", off, "".join("✓" if z else "✗" for z in ok(off))))
Lb, rb, pb = grid("B 停利 × 移動停利啟動（ATR 倍數）", (2.0, 2.5, 3.0, 4.0, 6.0), (1.5, 2.0, 2.5), "tp_mult", "sp_trig")
L += La + ["", f"A 通過：{pa or '無'}", ""] + Lb + ["", f"B 通過：{pb or '無'}", "",
      "判定欄 7 個符號依序：1 淨利 ≥ 基準×1.10／2 回落 ≤ 基準／3 最大虧不比基準差／4a 優化期 ≥ 基準／4b 樣本外 ≥ 基準×0.9／5 2022 ≥ 基準−2,000／6 高原"]
if pa and pb:
    mid = lambda p: p[len(p) // 2]
    xa, xb = mid(pa), mid(pb)
    sc = S(ml_act=xa[0], ml_thr=xa[1], tp_mult=xb[0], sp_trig=xb[1])
    L += ["", "## 合併", ""] + hdr + [line(f"A{xa}+B{xb}", sc, "".join("✓" if z else "✗" for z in ok(sc)))]
Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
sys.stdout.buffer.write(("\n".join(L) + "\n").encode("utf-8"))
