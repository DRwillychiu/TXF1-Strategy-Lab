"""L7 15 分 MinHold60：Willy MC 最佳化 324 組 vs Python 逐組對帳（含 2020/1 月 MC 暖機的解釋）。
規則：MC 淨利＝Python 淨點×200 且 MC 筆數＝Python 出場筆數 → 相同；
否則檢查「Python 2020/2 起全部交易 ＋ 2020/1 月交易的某個子集合」能否剛好等於 MC 淨利與筆數 → 差異只在 MC 暖機。
執行（約 10 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_wfo15_h60_mc_match.py"
預期最後一行：L7_WFO15_H60_MC_MATCH 完成：324 組 = 相同 N ＋ 只差暖機 M，無法解釋 0
輸出：docs/research/rebound_20261127/l7_tf/wfo15_h60/MC_MATCH.csv
"""
import itertools
import shutil
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
MC = DOC / "mc_reports/20261205_1649_wfo15_grid324_optimization.csv"
OUT = DOC / "l7_tf/wfo15_h60"
K = ["MinWickPct", "FadeDropPct", "VolMult", "MALen", "TargetLen"]

mc = pd.read_csv(MC)
mc.columns = [c.replace(" (Hammer_Long_v0.0.12)", "") for c in mc.columns]
land = pd.read_csv(OUT / "WFO15_landscape.csv", encoding="utf-8-sig")
for k in K:
    mc[k] = mc[k].round(4)
    land[k] = land[k].astype(float).round(4)
m = mc.merge(land[K + ["combo"]], on=K)
assert len(m) == 324, len(m)
A = pd.read_csv(OUT / "WFO15_all_trades.csv.gz", parse_dates=["entry_time"])
A["legs"] = A.exits.str.count(r"\+") + 1
rows = []
for r in m.itertuples(index=False):
    mc_net, mc_n = float(getattr(r, "_0")), int(getattr(r, "_3"))
    t = A[(A.combo == r.combo) & (A.entry_time >= "2020-01-01")]
    jan, feb = t[t.entry_time < "2020-02-01"], t[t.entry_time >= "2020-02-01"]
    if mc_net == float(t.net_pts.sum()) * 200 and mc_n == int(t.legs.sum()):
        status = "相同"
    else:
        d_net, d_legs = mc_net / 200 - float(feb.net_pts.sum()), mc_n - int(feb.legs.sum())
        ok = any(abs(sum(x.net_pts for x in sub) - d_net) < 1e-6 and sum(x.legs for x in sub) == d_legs
                 for n in range(len(jan) + 1) for sub in itertools.combinations(list(jan.itertuples()), n))
        status = "只差 2020/1 月暖機" if ok else "無法解釋"
    rows.append(dict(combo=r.combo, mc_net=mc_net, py_net=float(t.net_pts.sum()) * 200, mc_trades=mc_n,
                     py_legs=int(t.legs.sum()), jan_trades=len(jan), status=status))
R = pd.DataFrame(rows)
R.to_csv(OUT / "MC_MATCH.csv", index=False, encoding="utf-8-sig")
vc = R.status.value_counts()
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"L7_WFO15_H60_MC_MATCH 完成：324 組 = 相同 {vc.get('相同', 0)} ＋ 只差暖機 {vc.get('只差 2020/1 月暖機', 0)}，無法解釋 {vc.get('無法解釋', 0)}")
assert vc.get("無法解釋", 0) == 0
