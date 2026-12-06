"""L3 反轉三根 K 的預測力盲測（標準寫死：docs/ops/l3_exit_20261203/L3_ARMREV_INFO_criteria_20261204.md）。

沿 V1.1.0（E0）實際持倉路徑，記下每一根「可出場 K 棒」（停利停損已鎖、已進監控 70%、箱體還在、沒有強制出場、
持倉 ≥ 3 根、原單還沒出場），以及第一根出現反轉三根 K 的「訊號 K 棒」。
續抱值 R ＝ 原單最後出場價 − 下一根開盤價（點）。
主檢驗：同一筆單內隨機抽一根可出場 K 棒，10,000 次，p ＝ 隨機平均 R ≤ 訊號平均 R 的比例。
不改 txfcore/ tests/ strategies/ config/ 任何檔案。

Usage: python -I scripts/research/l3_exit_20261203/l3_armrev_info.py [--selftest]
輸出：out/l3_armrev_info_output.txt、out/l3_armrev_info_bars.csv
"""
from __future__ import annotations

import bisect
import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import l3_armrev_candidates as A  # noqa: E402
import l3_exit_candidates as X  # noqa: E402
from l3_exit_candidates import E, mc_compat, diff_rows, mc_trades  # noqa: E402
from l3_tp_candidates import rev_signal  # noqa: E402
from txfcore.types.orders import MarketPosition  # noqa: E402

K = 0.70
SEED, REPS = 20261204, 10_000
NORMAL = {"CL_TP", "CL_SL", "CL_BreakExit", "CL_Entry"}


class Rec(A.L3Arm):
    """E0 行為完全不變（k=None），只在旁邊記錄。"""

    def __init__(self):
        super().__init__("E0")
        self.seq = []            # 全部 K 棒 (ts, open)
        self.cand = []           # (bar_index, entry_price, is_signal)
        self.h, self.n, self.armed_ = 0.0, 0, False

    def on_bar(self, view, state):
        long_ = view.position.market_position is MarketPosition.LONG
        prev_long = state.prev_market_position is MarketPosition.LONG
        d1 = view.data1
        state, d = super().on_bar(view, state)
        self.seq.append((E._ts(view.mc_date, view.mc_time), d1.open[0]))
        if not long_:
            self.h, self.n, self.armed_ = 0.0, 0, False
            return state, d
        if not prev_long:
            self.h, self.n, self.armed_ = d1.high[0], 1, False
        else:
            self.h, self.n = max(self.h, d1.high[0]), self.n + 1
        ps, ep = state.per_session, view.position.entry_price
        if not ps.bracket.locked:
            return state, d
        if not self.armed_ and A.armed(self.h, ep, ps.bracket.tp, K):
            self.armed_ = True
        forced = any(o.label not in NORMAL for o in d.orders)
        if self.armed_ and ps.box.valid and not forced and self.n >= 3:
            sig = rev_signal(d1.open[2], d1.close[2], d1.open[1], d1.close[1], d1.close[0], ep, False, self.n)
            self.cand.append((len(self.seq) - 1, ep, bool(sig)))
        return state, d


def build(cand, seq, rows):
    """把可出場 K 棒對到原單，算 R；只留原單還沒出場、且有下一根 K 棒的。回傳 {trade_idx: [(ts, R, is_signal)]}。"""
    starts = [r[0] for r in rows]
    out = {}
    for i, ep, sig in cand:
        ts = seq[i][0]
        if i + 1 >= len(seq):
            continue
        j = bisect.bisect_right(starts, ts) - 1
        if j < 0:
            continue
        r = rows[j]
        if not (r[0] <= ts < r[3]) or abs(r[2] - ep) > 1e-9:
            continue
        out.setdefault(j, []).append((ts, r[5] - seq[i + 1][1], sig))
    return out


def test(by_trade, rng):
    """回傳 (訊號筆數, 訊號平均 R, 隨機平均 R 的平均, p)。每筆單只取第一根訊號。"""
    obs, pools = [], []
    for bars in by_trade.values():
        s = [b for b in bars if b[2]]
        if s:
            obs.append(s[0][1])
            pools.append(np.array([b[1] for b in bars]))
    if not obs:
        return 0, float("nan"), float("nan"), float("nan")
    m = float(np.mean(obs))
    draws = np.array([[p[rng.integers(len(p))] for p in pools] for _ in range(REPS)]).mean(axis=1)
    return len(obs), m, float(draws.mean()), float((draws <= m).mean())


def selftest():
    seq = [("2020-01-01 09:00", 100), ("2020-01-01 09:15", 105), ("2020-01-01 09:30", 110), ("2020-01-01 09:45", 90)]
    rows = [("2020-01-01 08:45", "CL_Entry", 99.0, "2020-01-01 09:45", "CL_TP", 120.0, 2, 0)]
    bt = build([(0, 99.0, False), (1, 99.0, True), (3, 99.0, True)], seq, rows)
    assert bt == {0: [("2020-01-01 09:00", 15, False), ("2020-01-01 09:15", 10, True)]}, bt
    n, m, pm, p = test({0: [("a", 1.0, False), ("b", 1.0, True)]}, np.random.default_rng(1))
    assert n == 1 and m == 1.0 and p == 1.0
    print("[PASS] 假資料：對單、R、隨機檢驗")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    selftest()
    if "--selftest" in sys.argv:
        return 0
    s = Rec()
    res = mc_compat.multi_runner(s).run(*X.feed.args)
    rows = [(E._ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, E._ts(t.exit_date, t.exit_time), t.exit_label,
             t.exit_price, t.quantity, t.net_ntd(A.TXF)) for t in res.trades if t.exit_date]
    bad = diff_rows([x for x in rows if x[3] <= E.MC_END], mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
    P(f"[{'PASS' if not bad else 'FAIL'}] E0 對 MC 524 筆逐筆：{'相同' if not bad else bad[:3]}")
    if bad:
        return 1
    bt = build(s.cand, s.seq, rows)
    # 一致性：訊號 K 棒的下一根開盤 ＝ 3 號 W70 逐筆檔的反轉 K 出場價（同一進場時間的單）
    w = {r["entry"]: float(r["armrev_px"]) for r in csv.DictReader((HERE / "out/l3_armrev_trades_W70.csv").open(encoding="utf-8"))
         if r["e0_exit_label"]}
    chk = ok = 0
    for j, bars in bt.items():
        sb = [b for b in bars if b[2]]
        if sb and rows[j][0] in w:
            chk += 1
            ok += abs((rows[j][5] - sb[0][1]) - w[rows[j][0]]) < 1e-6
    P(f"[{'PASS' if chk and ok == chk else 'FAIL'}] 訊號出場價和 W70 逐筆檔一致：{ok}/{chk}")
    if not chk or ok != chk:
        return 1
    rng = np.random.default_rng(SEED)
    n, m, pm, p = test(bt, rng)
    P(f"\n進入監控（有可出場 K 棒）的單：{len(bt)} 筆；其中出現反轉 K：{n} 筆")
    P(f"主檢驗：訊號平均續抱值 R {m:+.1f} 點｜同一筆單隨機時間 R 平均 {pm:+.1f} 點｜p {p:.4f}")
    for lab, lo, hi in (("2017–21", "2017", "2022"), ("2022–26", "2022", "2027")):
        sub = {j: b for j, b in bt.items() if lo <= rows[j][0][:4] < hi}
        n2, m2, pm2, p2 = test(sub, np.random.default_rng(SEED))
        P(f"  {lab}：訊號 {n2} 筆，R {m2:+.1f}｜隨機 {pm2:+.1f}｜p {p2:.4f}")
    first = [b[0][1] for b in bt.values()]
    P(f"參考：剛進入監控那一根就出場，平均 R {np.mean(first):+.1f} 點（{len(first)} 筆）")
    if p >= 0.05:
        verdict = "底層邏輯不成立：反轉 K 和隨機時間出場沒有差別"
    elif m > 0:
        verdict = "邏輯部分成立：反轉 K 抓到較弱時間點，但平均續抱仍較好"
    else:
        verdict = "邏輯成立：反轉 K 出現時出場平均比續抱好"
    P(f"\n判定（照寫死的表）：{verdict}")
    with (HERE / "out/l3_armrev_info_bars.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["trade_entry", "bar", "R_pts", "is_signal"])
        for j, bars in sorted(bt.items()):
            for ts, r, sig in bars:
                wr.writerow([rows[j][0], ts, round(r, 2), int(sig)])
    (HERE / "out/l3_armrev_info_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
