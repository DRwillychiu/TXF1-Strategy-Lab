"""高勝率設計檢查（11/28 Willy：要 70%～80% 勝率，進出場該怎麼做）：只描述，不判定。

問題：勝率可以靠「停利放近、停損放遠」做出來；做出來之後實際勝率有沒有高過打平勝率？
事件：verify_out/events_{15,30,60}.csv（2018–2026 急殺，4 根跌 ≥ 2σ）
進場：事件那根收盤後下一分鐘開盤 + 5 點
出場：停利＝進場 + a×D（限價，穿過才算，滑價 0）；停損＝進場 − b×D（觸價，−5 點）；16 根沒碰到 → 收盤 − 5 點；同一分鐘都碰算停損
      b＝∞ 代表不設停損，只用時間出場
數字：沒有優勢時的勝率＝b ÷ (a + b)；打平勝率＝(賠 + 成本) ÷ (賺 + 賠)；實際勝率（碰到停利的比例）；賺錢比例；每筆期望值（原始點數，已扣成本）
輸出：highwin_out/res.json
執行：
  python -I -X utf8 scripts/research/rebound_20261127/highwin_geometry.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import public_screen as PS  # noqa: E402

TFS = [15, 30, 60]
GEO = [(1 / 12, 1 / 3), (1 / 8, 1 / 3), (1 / 6, 1 / 3), (1 / 6, 1 / 2), (1 / 4, 1 / 2), (1 / 3, 1 / 3), (1 / 6, None), (1 / 4, None)]
H_BARS, SLIP = 16, 5.0


def name(a, b):
    f = lambda x: {1 / 12: "D/12", 1 / 8: "D/8", 1 / 6: "D/6", 1 / 4: "D/4", 1 / 3: "D/3", 1 / 2: "D/2"}[x]
    return f"停利 {f(a)}、" + ("不設停損" if b is None else f"停損 {f(b)}")


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None


def main():
    src, base = Path(sys.argv[1]), Path(sys.argv[2])
    out = base / "highwin_out"
    out.mkdir(exist_ok=True)
    m = PS.load(src)
    ts = m["ts"]
    ratio_all = m["C"] / m["Craw"]
    res = {}
    for T in TFS:
        e = pd.read_csv(base / "verify_out" / f"events_{T}.csv")
        t64 = pd.to_datetime(e.time).values.astype("datetime64[m]")
        k = np.searchsorted(ts, t64)
        ok = (k < len(ts) - H_BARS * T - 2) & (ts[np.minimum(k, len(ts) - 1)] == t64)
        e, k = e[ok].reset_index(drop=True), k[ok]
        rows = {name(a, b): [] for a, b in GEO}
        for i, kk in enumerate(k):
            r = ratio_all[kk]
            D = e.D_pct.iloc[i] / 100 * m["C"][kk]
            k_in = kk + 1
            k_end = k_in + H_BARS * T - 1
            g = np.flatnonzero(np.diff(ts[k_in:k_end + 1]).astype(np.int64) > 720)
            if len(g):
                k_end = k_in + int(g[0])
            E = m["O"][k_in] + SLIP * r
            Hs, Ls = m["H"][k_in:k_end + 1], m["L"][k_in:k_end + 1]
            fee = PS.fee(E / r, E / r)
            for a, b in GEO:
                TP = E + a * D
                ht = Hs > TP
                i_t = int(np.argmax(ht)) if ht.any() else 10 ** 9
                if b is None:
                    i_s = 10 ** 9
                else:
                    S = E - b * D
                    hs = Ls <= S
                    i_s = int(np.argmax(hs)) if hs.any() else 10 ** 9
                if i_s == 10 ** 9 and i_t == 10 ** 9:
                    pnl, why = (m["C"][k_end] - E) / r - SLIP - fee, "time"
                elif i_s <= i_t:
                    px = S if i_s == 0 else min(S, m["O"][k_in + i_s])
                    pnl, why = (px - E) / r - SLIP - fee, "stop"
                else:
                    pnl, why = (TP - E) / r - fee, "target"
                rows[name(a, b)].append((e.year.iloc[i], why, pnl, a * D / r, (b * D / r if b else np.nan), fee))
        res[str(T)] = {}
        for (a, b) in GEO:
            nm = name(a, b)
            d = pd.DataFrame(rows[nm], columns=["year", "why", "pnl", "win_pts", "loss_pts", "fee"])
            g = {"no_edge": None if b is None else b / (a + b)}
            for wn, s in (("2018-24", d[d.year <= 2024]), ("2025-26", d[d.year >= 2025])):
                win_net = (s.win_pts - s.fee).mean()
                loss_net = (s.loss_pts + SLIP + s.fee).mean() if b is not None else None
                g[wn] = {"n": int(len(s)), "hit": float((s.why == "target").mean()), "profit_share": float((s.pnl > 0).mean()),
                         "breakeven": None if b is None else float(loss_net / (win_net + loss_net)),
                         "ev": float(s.pnl.mean()), "t": tstat(s.pnl), "worst": float(s.pnl.min()),
                         "avg_win": float(s.pnl[s.pnl > 0].mean()), "avg_loss": float(s.pnl[s.pnl <= 0].mean())}
            res[str(T)][nm] = g
            print(T, nm, "no-edge", None if b is None else round(b / (a + b), 3),
                  {wn: (g[wn]["n"], round(g[wn]["hit"], 3), None if g[wn]["breakeven"] is None else round(g[wn]["breakeven"], 3),
                        round(g[wn]["ev"], 1), round(g[wn]["t"], 2), round(g[wn]["worst"])) for wn in ("2018-24", "2025-26")}, flush=True)
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
