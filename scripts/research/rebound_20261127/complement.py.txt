"""搶反彈當空單的互補：先量化 L2、L4、L6 被反彈打到的虧損，再描述現有候選在那些時段的表現與組合回撤（11/28 Willy）。
只描述，不判定（候選都已看過資料）。

空單資料：tests/fixtures/mc_L2_v110_20261122_trades.csv、mc_L4_v110_20261122_trades.csv、mc_L6_v100_20261122_trades.csv（MC 報表，唯讀）
  MC 口徑：大台、滑價每口每邊 1,000 元（＝5 點）、手續費 0 → 換成點數：net_ntd ÷ 200；再扣微台手續費＋稅；
  實盤是微台，各策略 2 口：元＝點數（已乘口數）× 10
急殺事件：verify_out/events_15.csv（15 分 K，4 根跌 ≥ 2σ，2018–2026）
「被反彈打到」：空單虧損，而且持倉期間（進場前 1 天到出場）有 15K 急殺事件 → 急殺後反彈造成的虧損
候選：VFAIL 10K、15K、30K（2025–26，vfail_out/trades_*.csv，微台 1 口點數已扣成本）；P1 原版（2018–26，public_out/trades_P1.csv）
組合：按出場日加總每日損益（元），算淨利與最大回撤；候選只比它有資料的期間
輸出：comp_out/res.json；報告 REBOUND_COMPLEMENT_20261128.md
執行：
  python -I -X utf8 scripts/research/rebound_20261127/complement.py docs/research/rebound_20261127
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step4_backtest import cost_pts  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / "tests" / "fixtures"
SHORTS = {"L2": "mc_L2_v110_20261122_trades.csv", "L4": "mc_L4_v110_20261122_trades.csv", "L6": "mc_L6_v100_20261122_trades.csv"}


def load_shorts():
    rows = []
    for k, fn in SHORTS.items():
        d = pd.read_csv(FIX / fn)
        d["strategy"] = k
        d["entry_dt"] = pd.to_datetime(d.entry_dt)
        d["exit_dt"] = pd.to_datetime(d.exit_dt)
        fee = [(cost_pts("TMF", a, b) - 10) * q for a, b, q in zip(d.entry_px, d.exit_px, d.qty)]
        d["pts"] = d.net_ntd / 200 - fee
        d["ntd"] = d.pts * 10
        rows.append(d)
    return pd.concat(rows, ignore_index=True)


def mdd(daily):
    eq = daily.cumsum()
    return float((eq.cummax() - eq).max()) if len(eq) else 0.0


def main():
    base = Path(sys.argv[1])
    out = base / "comp_out"
    out.mkdir(exist_ok=True)
    s = load_shorts()
    ev = pd.read_csv(base / "verify_out" / "events_15.csv", usecols=["time"])
    evt = np.sort(pd.to_datetime(ev.time).values)
    tag = []
    for a, z in zip(s.entry_dt - pd.Timedelta(days=1), s.exit_dt):
        i = np.searchsorted(evt, np.datetime64(a))
        tag.append(bool(i < len(evt) and evt[i] <= np.datetime64(z)))
    s["after_plunge"] = tag
    s["loss"] = s.ntd < 0
    s["year"] = s.exit_dt.dt.year
    s["hold_h"] = (s.exit_dt - s.entry_dt).dt.total_seconds() / 3600
    L = s[s.loss]
    res = {"shorts": {"n": int(len(s)), "net_ntd": float(s.ntd.sum()), "loss_n": int(len(L)), "loss_ntd": float(L.ntd.sum()),
                      "rebound_loss_n": int(L.after_plunge.sum()), "rebound_loss_ntd": float(L[L.after_plunge].ntd.sum()),
                      "by_strategy": {k: {"n": int(len(g)), "net": float(g.ntd.sum()), "loss": float(g[g.loss].ntd.sum()),
                                          "rebound_loss": float(g[g.loss & g.after_plunge].ntd.sum())} for k, g in s.groupby("strategy")},
                      "by_year": {int(y): {"net": float(g.ntd.sum()), "loss": float(g[g.loss].ntd.sum()),
                                           "rebound_loss": float(g[g.loss & g.after_plunge].ntd.sum())} for y, g in s.groupby("year")}}}
    top = L.sort_values("ntd").head(10)
    res["top_losses"] = [{"strategy": r.strategy, "entry": str(r.entry_dt), "exit": str(r.exit_dt), "label": r.exit_label,
                          "pts": float(r.pts), "ntd": float(r.ntd), "after_plunge": bool(r.after_plunge), "hold_h": float(r.hold_h)} for _, r in top.iterrows()]
    sd = s.groupby(s.exit_dt.dt.date).ntd.sum()
    cands = {}
    for nm, fn, col in (("VFAIL_10K", "vfail_out/trades_10.csv", "pnl"), ("VFAIL_15K", "vfail_out/trades_15.csv", "pnl"),
                        ("VFAIL_30K", "vfail_out/trades_30.csv", "pnl"), ("P1", "public_out/trades_P1.csv", "pnl")):
        c = pd.read_csv(base / fn)
        c["entry_dt"] = pd.to_datetime(c.entry_time)
        c["exit_dt"] = pd.to_datetime(c.exit_time)
        c["ntd"] = c[col] * 10
        t0, t1 = c.entry_dt.min().normalize(), pd.Timestamp("2026-11-25")
        Lw = L[(L.exit_dt >= t0)]
        ov = np.zeros(len(c), bool)
        for a, z in zip(Lw.entry_dt, Lw.exit_dt):
            ov |= (c.entry_dt.values <= np.datetime64(z)) & (c.exit_dt.values >= np.datetime64(a))
        s_per = s[(s.exit_dt >= t0) & (s.exit_dt <= t1)]
        d_s = s_per.groupby(s_per.exit_dt.dt.date).ntd.sum()
        d_c = c.groupby(c.exit_dt.dt.date).ntd.sum()
        comb = d_s.add(d_c, fill_value=0).sort_index()
        d_s = d_s.sort_index()
        cands[nm] = {"period": [str(t0.date()), str(t1.date())], "n": int(len(c)), "net": float(c.ntd.sum()),
                     "overlap_n": int(ov.sum()), "overlap_net": float(c.ntd[ov].sum()), "other_net": float(c.ntd[~ov].sum()),
                     "short_loss_in_period": float(Lw.ntd.sum()), "short_rebound_loss_in_period": float(Lw[Lw.after_plunge].ntd.sum()),
                     "shorts_net": float(d_s.sum()), "shorts_mdd": mdd(d_s), "combined_net": float(comb.sum()), "combined_mdd": mdd(comb)}
    res["candidates"] = cands
    (out / "res.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    r, c = res["shorts"], res["candidates"]
    M = lambda x: f"{x:+,.0f}"
    rep = ["# 搶反彈當空單的互補：空單被反彈打到多少、現有候選補不補得到（2026-11-28）", "",
           "> Willy 11/28：搶反彈是「為了彌補做空時遇到的快速反彈」的互補策略，做到互補就好。程式 `complement.py`，數字來自 `comp_out/res.json`。"
           "空單用 MC 報表（L2、L4 v1.1.0、L6 v1.0.0），換成實盤微台各 2 口、扣手續費與稅。只描述，不判定。", "",
           "## 1. 空單被反彈打到的虧損（2018–2026，元）", "",
           f"- 空單合計 {r['n']} 筆，淨利 {M(r['net_ntd'])}；虧損的 {r['loss_n']} 筆合計 {M(r['loss_ntd'])}。",
           f"- 其中持倉期間有 15K 急殺事件（＝急殺後反彈打到）的：{r['rebound_loss_n']} 筆、{M(r['rebound_loss_ntd'])}，占虧損的 {r['rebound_loss_ntd'] / r['loss_ntd']:.0%}。", "",
           "| 策略 | 筆數 | 淨利 | 虧損合計 | 急殺後反彈造成的虧損 |", "|---|---|---|---|---|"]
    rep += [f"| {k} | {v['n']} | {M(v['net'])} | {M(v['loss'])} | {M(v['rebound_loss'])} |" for k, v in r["by_strategy"].items()]
    rep += ["", "| 年 | 空單淨利 | 虧損 | 急殺後反彈虧損 |", "|---|---|---|---|"]
    rep += [f"| {y} | {M(v['net'])} | {M(v['loss'])} | {M(v['rebound_loss'])} |" for y, v in r["by_year"].items()]
    rep += ["", "### 最大的 10 筆空單虧損", "", "| 策略 | 進場 | 出場 | 出場原因 | 元 | 急殺後反彈 | 持倉小時 |", "|---|---|---|---|---|---|---|"]
    rep += [f"| {t['strategy']} | {t['entry'][:16]} | {t['exit'][:16]} | {t['label']} | {M(t['ntd'])} | {'是' if t['after_plunge'] else '否'} | {t['hold_h']:.1f} |" for t in res["top_losses"]]
    rep += ["", "## 2. 現有候選在空單虧損時段補到多少（微台 1 口，元）", "",
            "| 候選 | 期間 | 筆數 | 單獨淨利 | 和空單虧損重疊的筆數／淨利 | 其他時段淨利 | 同期空單虧損 | 空單淨利／MDD | 合併淨利／MDD |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in c.items():
        rep.append(f"| {k} | {v['period'][0]}～{v['period'][1]} | {v['n']} | {M(v['net'])} | {v['overlap_n']}／{M(v['overlap_net'])} | {M(v['other_net'])} | "
                   f"{M(v['short_loss_in_period'])} | {M(v['shorts_net'])}／{v['shorts_mdd']:,.0f} | {M(v['combined_net'])}／{v['combined_mdd']:,.0f} |")
    (base / "REBOUND_COMPLEMENT_20261128.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print(json.dumps({"shorts": {k: r[k] for k in ("n", "net_ntd", "loss_n", "loss_ntd", "rebound_loss_n", "rebound_loss_ntd")},
                      "by_strategy": r["by_strategy"], "cands": c}, ensure_ascii=False, indent=1, default=float))
    for t in res["top_losses"]:
        print(t)


if __name__ == "__main__":
    main()
