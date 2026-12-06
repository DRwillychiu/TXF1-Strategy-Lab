"""L3 持倉核對（2026-12-03）：用上架版 Python 移植（對 MC 524 筆逐筆相同）重跑到最新一根，
印出這筆持倉的進場價、箱頂箱底、鎖定的停利／停損，以及進場後的最高、最低價。

用法：python scripts/research/l3_pos_check_20261203/l3_pos_check.py <TXF1 1 分 K.txt> [起始日 MC 格式，預設 1170103]
"""
import sys

from txfcore.profiles import mc_compat
from txfcore.quotes import fast
from txfcore.strategies.l3_consollong_v110 import L3ConsolLongV110

LOG_FROM = 1261202  # 2026-12-02 起逐根印


class Probe(L3ConsolLongV110):
    rows = []

    def on_bar(self, view, state):
        state, d = super().on_bar(view, state)
        if view.mc_date >= LOG_FROM:
            ps, pos = state.per_session, view.position
            orders = [(o.label, o.price) for o in (d.orders or [])] if hasattr(d, "orders") else []
            self.rows.append((view.mc_date, view.mc_time, view.data1.close[0], ps.box.valid, ps.box.btm, ps.box.top,
                              pos.market_position.name, pos.entry_price, ps.bracket.sl, ps.bracket.tp, orders))
        return state, d


def main(path, start=1170103):
    mins = fast.load_minutes(path).between(int(start), (1991231, 2359))
    s = Probe()
    res = mc_compat.multi_runner(s).run(mins.bars(15).to_list(), mins.bars(60).to_list(),
                                        mins.daily("last").to_list())
    print(f"closed trades {len(res.trades)}; last closed: {res.trades[-1].exit_date} {res.trades[-1].exit_time} "
          f"{res.trades[-1].exit_label}")
    print("date     time  close   box   btm     top     pos    entry    SL       TP       orders")
    for r in s.rows:
        print(f"{r[0]} {r[1]:04d} {r[2]:7.0f} {str(r[3]):5s} {r[4]:7.0f} {r[5]:7.0f} {r[6]:6s} {r[7]:7.0f} "
              f"{r[8]:8.1f} {r[9]:8.1f} {r[10]}")


if __name__ == "__main__":
    main(*sys.argv[1:])
