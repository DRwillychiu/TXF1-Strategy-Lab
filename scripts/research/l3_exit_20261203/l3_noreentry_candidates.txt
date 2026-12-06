"""L3 反轉 K 出場後同一箱子不再進場（標準寫死：docs/ops/l3_exit_20261203/L3_NOREENTRY_criteria_20261203.md）。

  E0   V1.1.0（參考；必須和 MC 524 筆逐筆相同）
  W70  V1.2.0 現行上架（判定基準；必須重現 536 筆、2,701,600、t 1.61、回撤 -566,400）
  NB   W70 ＋ CL_ArmRev 出場後封鎖 CL_Entry，直到箱體失效（box_active=false）至少一根 15 分 K
  K16／K32／K64  W70 ＋ CL_ArmRev 出場後 N 根 15 分 K 內不送 CL_Entry（高原檢查用）
只有 CL_ArmRev 出場會觸發封鎖。不改 txfcore/ tests/ strategies/ config/ 任何檔案。

Usage: python -I scripts/research/l3_exit_20261203/l3_noreentry_candidates.py [--selftest]
輸出：out/l3_noreentry_candidates.json、out/l3_noreentry_candidates_output.txt
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import l3_armrev_candidates as A  # noqa: E402
import l3_exit_candidates as X  # noqa: E402
from l3_exit_candidates import E, TXF, mc_compat, diff_rows, mc_trades  # noqa: E402
from txfcore.types.orders import MarketPosition  # noqa: E402

CANDS = {"E0": None, "W70": None, "NB": "box", "K16": 16, "K32": 32, "K64": 64}
NEIGH = {"K16": ["K32"], "K32": ["K16", "K64"], "K64": ["K32", "NB"], "NB": ["K64"]}


class Block:
    """封鎖狀態（純邏輯，方便假資料測試）。mode = 'box' 或整數 N。"""

    def __init__(self, mode):
        self.mode, self.on, self.left = mode, False, 0

    def start(self):
        if self.mode is None:
            return
        self.on = True
        self.left = self.mode if isinstance(self.mode, int) else 0

    def blocks(self, box_active):
        """這一根是否擋掉進場；呼叫一次 ＝ 過一根 15 分 K。"""
        if not self.on:
            return False
        if self.mode == "box":
            if not box_active:
                self.on = False
                return False
            return True
        blocked = self.left > 0
        self.left -= 1
        if self.left <= 0:
            self.on = False
        return blocked


class L3NoRe(A.L3Arm):
    def __init__(self, name):
        super().__init__("E0" if name == "E0" else "W70")
        self.blk = Block(CANDS[name])
        self.fired_prev = False
        self.blocked_n = 0

    def on_bar(self, view, state):
        flat_now = view.position.market_position is MarketPosition.FLAT
        if self.fired_prev and flat_now:
            self.blk.start()
        state, d = super().on_bar(view, state)
        self.fired_prev = any(o.label == "CL_ArmRev" for o in d.orders)
        if flat_now:
            box_active = state.per_session.box.valid
            if self.blk.blocks(box_active):
                before = len(d.orders)
                d.orders[:] = [o for o in d.orders if o.label != "CL_Entry"]
                self.blocked_n += before - len(d.orders)
        return state, d


def evaluate(name):
    s = L3NoRe(name)
    res = mc_compat.multi_runner(s).run(*X.feed.args)
    rows = [(E._ts(t.entry_date, t.entry_time), t.entry_label, t.entry_price, E._ts(t.exit_date, t.exit_time), t.exit_label,
             t.exit_price, t.quantity, t.net_ntd(TXF)) for t in res.trades if t.exit_date]
    tr_ = X.trades(rows)
    years = sorted({x["y"] for x in tr_})
    yu = {y: round(sum(x["u"] for x in tr_ if x["y"] == y), 2) for y in years}
    yn = {y: round(sum(x["ntd"] for x in tr_ if x["y"] == y)) for y in years}
    combo = sorted(X.L1 + [(x["exit"], x["ntd"]) for x in tr_])
    return rows, {"all": X.summ(tr_), "h1": X.summ([x for x in tr_ if x["y"] <= 2021]),
                  "h2": X.summ([x for x in tr_ if x["y"] >= 2022]), "mdd": X.mdd([x["ntd"] for x in tr_]),
                  "neg_years": sum(1 for v in yu.values() if v < 0), "year_u": yu, "year_ntd": yn,
                  "combo_mdd": X.mdd([x[1] for x in combo]), "exits": dict(collections.Counter(r[4] for r in rows)),
                  "blocked_orders": s.blocked_n}


def selftest():
    b = Block("box"); b.start()
    assert b.blocks(True) and b.blocks(True) and not b.blocks(False) and not b.blocks(True)
    k = Block(2); k.start()
    assert k.blocks(True) and k.blocks(False) and not k.blocks(True)
    n = Block(None); n.start()
    assert not n.blocks(True)
    print("[PASS] 假資料：封鎖與解除")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    log = []

    def P(s=""):
        print(s)
        log.append(s)

    selftest()
    if "--selftest" in sys.argv:
        return 0
    res, rows_by = {}, {}
    for name in CANDS:
        rows, r = evaluate(name)
        res[name], rows_by[name] = r, rows
        a = r["all"]
        if name == "E0":
            bad = diff_rows([x for x in rows if x[3] <= E.MC_END], mc_trades("L3_v110"), {"ENGINE_STOP": "Stop Loss"})
            ok = not bad and a["u_sum"] == 25.04 and r["mdd"] == -612000
            P(f"[{'PASS' if ok else 'FAIL'}] E0 對 MC 524 筆逐筆：{'相同' if not bad else bad[:3]}")
            if not ok:
                return 1
        if name == "W70":
            ok = a["n"] == 536 and a["ntd"] == 2701600 and a["t"] == 1.61 and r["mdd"] == -566400
            P(f"[{'PASS' if ok else 'FAIL'}] W70 重現：筆 {a['n']} 淨 {a['ntd']:,} t {a['t']} 回撤 {r['mdd']:,}")
            if not ok:
                return 1
        P(f"{name:4s} 筆 {a['n']:3d} 勝 {a['win']:.1%} 盈虧比 {a['payoff']:.2f} u {a['u_sum']:6.2f} t {a['t']:5.2f} | "
          f"兩段 {r['h1']['u_sum']:6.2f}／{r['h2']['u_sum']:6.2f} | 回撤 {r['mdd']:>10,} | 負年 {r['neg_years']} | "
          f"L1+L3 回撤 {r['combo_mdd']:>10,} | 淨 {a['ntd']:>11,} | 擋掉進場單 {r['blocked_orders']}")
    b = res["W70"]
    gate = {}
    for name in NEIGH:
        r = res[name]
        gate[name] = [r["all"]["t"] >= b["all"]["t"],
                      r["h1"]["u_sum"] > b["h1"]["u_sum"] and r["h2"]["u_sum"] > b["h2"]["u_sum"],
                      r["mdd"] >= b["mdd"], r["neg_years"] <= b["neg_years"], None, r["combo_mdd"] >= b["combo_mdd"]]
    for name in gate:
        gate[name][4] = all(gate[n][0] and gate[n][1] for n in NEIGH[name])
    P("\n判定（跟 W70 比：1 t／2 兩段／3 回撤／4 負年／5 高原／6 組合）")
    for name, g in gate.items():
        P(f"{name:4s} {''.join('過' if x else '✗' for x in g)}  {'全過' if all(g) else ''}")
    P("\n逐年淨利（大台 2 口）")
    years = sorted(res["E0"]["year_ntd"])
    P("年    " + "".join(f"{n:>11s}" for n in CANDS))
    for y in years:
        P(f"{y}  " + "".join(f"{res[n]['year_ntd'].get(y, 0):>11,}" for n in CANDS))
    w_set, nb_set = set(rows_by["W70"]), set(rows_by["NB"])
    gone, new = sorted(w_set - nb_set), sorted(nb_set - w_set)
    P(f"\nNB 對 W70：少掉 {len(gone)} 筆（合計 {sum(r[7] for r in gone):+,.0f}）、多出 {len(new)} 筆（合計 {sum(r[7] for r in new):+,.0f}）")
    for r in gone:
        P(f"  少 {r[0]} {r[2]:.0f} → {r[4]} {r[3]} {r[5]:.0f} {r[7]:+,.0f}")
    for r in new:
        P(f"  多 {r[0]} {r[2]:.0f} → {r[4]} {r[3]} {r[5]:.0f} {r[7]:+,.0f}")
    json.dump({"results": res, "gates": gate}, (HERE / "out/l3_noreentry_candidates.json").open("w", encoding="utf-8"),
              ensure_ascii=False, indent=1, default=str)
    (HERE / "out/l3_noreentry_candidates_output.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
