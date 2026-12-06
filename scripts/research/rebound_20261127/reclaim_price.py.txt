from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from entry_execution import exits, limit_entry

root = Path(__file__).resolve().parents[3]
docs = root / "docs/research/rebound_20261127"
out = docs / "reclaim_price"
out.mkdir(exist_ok=True)
raw = pd.read_csv(root / ".cache/quotes_merged/TXF1_1min_merged_20261125.txt", skipinitialspace=True)
raw.columns = raw.columns.str.strip(" <>")
times = pd.DatetimeIndex(pd.to_datetime(raw.Date + " " + raw.Time, format="mixed"))
o, h, l, c = (raw[col].to_numpy(float) for col in ["Open", "High", "Low", "Close"])
bars = np.arange(len(raw))
gap = np.r_[np.diff(times.values) > np.timedelta64(1, "m"), True]
last = np.minimum.accumulate(np.where(gap, bars, len(raw))[::-1])[::-1]
events = pd.read_csv(docs / "entry_execution/events.csv").query("method == 'limit'").sort_values("i")
i, year = events.i.to_numpy(), events.year.to_numpy()
assert len(i) == 273535 and np.all(i[1:] > i[:-1])
np.testing.assert_array_equal(times[i].year, year)
end = np.minimum(i + 60, last[i])
stop = np.floor(l[i]) - 1
drop = np.lib.stride_tricks.sliding_window_view(h, 14)[i - 14].max(axis=1) - l[i]
annual = []


def schedule(filled, enter, exit_bar):
    booked = np.zeros(len(i), dtype=bool)
    blocked = -1
    for k in np.flatnonzero(filled)[np.argsort(enter[filled], kind="stable")]:
        if enter[k] > blocked:
            booked[k] = True
            blocked = exit_bar[k]
    return booked


reference = pd.read_csv(docs / "confirm_price/annual.csv").query("method == 'original_limit'")
retest_ref = pd.read_csv(docs / "stop_retest/annual.csv")
reclaim_ref = pd.read_csv(docs / "reclaim_walk/annual.csv").query("method == 'reclaim_walk'")
diagnostic = []


def fills_for(trigger, can_order, limit, protective, market=False):
    fill = np.zeros(len(i), dtype=bool)
    touch = np.zeros(len(i), dtype=bool)
    stopped = np.zeros(len(i), dtype=bool)
    tp1 = np.zeros(len(i), dtype=bool)
    tp2 = np.zeros(len(i), dtype=bool)
    net = np.zeros(len(i))
    final = i.copy()
    price = np.full(len(i), np.nan)
    for k in np.flatnonzero(can_order):
        en = trigger[k]+1
        if market:
            entry = o[en]+5 if o[en] >= protective[k] else None
        else:
            status, entry = limit_entry(o[en], l[en], limit[k], protective[k])
            touch[k] = status == "touch_only"
        if entry is None:
            continue
        fill[k] = True
        price[k] = entry
        open_fill = market or o[en] < limit[k]
        value, final[k] = exits(o, h, l, c, en, end[k], protective[k], drop[k], entry,
                                open_fill, deadline=i[k]+60)
        net[k] = 200*value
        hit_stop = l[en:end[k]+1] <= protective[k]
        for divisor, target_hit in ((4, tp1), (2, tp2)):
            target = np.ceil(entry+drop[k]/divisor)
            hits = h[en:end[k]+1] > target
            if not open_fill:
                hits[0] = False
            first = np.flatnonzero(hit_stop | hits)
            if len(first):
                target_hit[k] = not hit_stop[first[0]]
                if divisor == 4:
                    stopped[k] = hit_stop[first[0]]
    assert np.isfinite(net).all()
    return dict(fill=fill, touch=touch, stopped=stopped, tp1=tp1, tp2=tp2, net=net,
                final=final, enter=trigger+1, order=can_order, price=price)


for minute in (2, 3, 5):
    ref = reference[reference.minute.eq(minute)].set_index("year")
    previous = reclaim_ref[reclaim_ref.minute.eq(minute)].set_index("year")
    earlier = retest_ref.query("minute == @minute and method == 'retest_walk'").set_index("year")
    confirm = i + minute
    safe = np.minimum(confirm, len(raw)-1)
    height = h[i]-l[i]
    recovery = np.divide(c[safe]-l[i], height, out=np.full(len(i), np.nan), where=height>0)
    allowed = confirm+1 <= end
    for step in range(1, minute+1):
        allowed &= l[np.minimum(i+step, len(raw)-1)] >= l[i]
    allowed &= recovery >= ref.cut.reindex(year).to_numpy()
    limit = stop + earlier.depth.reindex(year).to_numpy()
    protective = limit - (c[i]-stop)
    pullback_wait = earlier.wait.reindex(year).to_numpy()
    pullback = np.full(len(i), -1)
    for step in range(1, int(np.nanmax(pullback_wait))+1):
        observed = confirm+step
        hit = (pullback<0) & allowed & (step<=pullback_wait) & (observed+1<=end)
        hit &= l[np.minimum(observed, len(raw)-1)]<=limit
        pullback[hit] = observed[hit]
    offset = previous.reclaim_offset.reindex(year).to_numpy()
    wait = previous.reclaim_wait.reindex(year).to_numpy()
    reclaimed = np.full(len(i), -1)
    for step in range(1, int(np.nanmax(wait))+1):
        observed = pullback+step
        hit = (pullback>=0) & (reclaimed<0) & (step<=wait) & (observed+1<=end)
        hit &= c[np.minimum(observed, len(raw)-1)]>=stop+offset
        reclaimed[hit] = observed[hit]
    orders = reclaimed>=0
    close_price = c[np.maximum(reclaimed, 0)]
    baseline = fills_for(reclaimed, orders, limit, protective)
    base_booked = schedule(baseline["fill"], baseline["enter"], baseline["final"])
    for method, path in (("pullback_limit", baseline),
                         ("reclaim_close_limit", fills_for(reclaimed, orders, close_price, protective)),
                         ("market", fills_for(reclaimed, orders, close_price, protective, market=True))):
        booked = schedule(path["fill"], path["enter"], path["final"])
        new_fill = path["fill"] & ~baseline["fill"]
        retained = booked & base_booked
        for y, expected in previous.iterrows():
            g = year==y
            b = np.flatnonzero(g & booked)
            b = b[np.argsort(path["final"][b], kind="stable")]
            cash = path["net"][b]
            eq = np.r_[0., cash.cumsum()]
            dd = (np.maximum.accumulate(eq)-eq).max()
            n, confirms, signal = (g & path["fill"]).sum(), (g & allowed).sum(), (g & orders).sum()
            stops, tp1, tp2 = (path[k][b].sum() for k in ("stopped","tp1","tp2"))
            if method == "pullback_limit":
                np.testing.assert_allclose([n, confirms, signal, len(b), stops, tp1, tp2, cash.sum(), dd],
                                           [expected.fills, expected.confirmed, expected.orders, expected.booked,
                                            expected.first_stop, expected.tp1, expected.tp2, expected.net, expected.dd])
            added = g & new_fill
            dropped = g & base_booked & ~booked
            added_booked = g & booked & ~base_booked
            shared = g & retained
            net_added_booked = path["net"][added_booked].sum()
            net_dropped = baseline["net"][dropped].sum()
            shared_delta = (path["net"][shared]-baseline["net"][shared]).sum()
            np.testing.assert_allclose(cash.sum()-baseline["net"][g & base_booked].sum(),
                                      net_added_booked-net_dropped+shared_delta, atol=1e-7)
            annual.append(dict(year=y, minute=minute, method=method,
                eligible=expected.comparison_enabled, reclaim_offset=expected.reclaim_offset,
                reclaim_wait=expected.reclaim_wait, candidates=g.sum(), confirmed=confirms,
                reclaimed=signal, fills=n, unfilled=g.sum()-n, fill_rate=n/g.sum(),
                fill_rate_confirmed=n/confirms if confirms else np.nan,
                fill_rate_reclaimed=n/signal if signal else np.nan, booked=len(b),
                first_stop=stops, tp1=tp1, tp2=tp2, net=cash.sum(), dd=dd,
                added_fills=added.sum(), added_wins=(added & (path["net"]>0)).sum(),
                added_net=path["net"][added].sum(), added_fills_booked=(added&booked).sum(),
                added_fills_booked_net=path["net"][added&booked].sum(),
                replacement_booked_net=net_added_booked, removed_booked_net=net_dropped,
                shared_booked_net_change=shared_delta))
        for k in np.flatnonzero(path["fill"]):
            diagnostic.append((minute, method, year[k], i[k], pullback[k], reclaimed[k], path["enter"][k],
                path["price"][k], protective[k], path["final"][k], path["net"][k], booked[k], new_fill[k],
                path["stopped"][k], path["tp1"][k], path["tp2"][k]))

a = pd.DataFrame(annual)
assert len(a) == 243 and (a.fills <= a.reclaimed).all() and (a.fills+a.unfilled == a.candidates).all()
a.to_csv(out / "annual.csv", index=False)
pd.DataFrame(diagnostic, columns=["minute","method","year","i","pullback_i","reclaim_i","entry_i",
    "fill_price","stop_price","exit_i","net","booked","added_fill","first_stop","tp1","tp2"]
    ).to_csv(out / "fills.csv", index=False)
test = a.query("eligible")
fig, axes = plt.subplots(7, 3, figsize=(15, 14), sharex=True, layout="constrained")
for col, minute in enumerate((2,3,5)):
    for row, (metric,title,scale) in enumerate([
        ("fill_rate_reclaimed","Reclaimed fill rate (%)",100), ("first_stop","First lot stops",1),
        ("tp1","TP1 fills",1), ("tp2","TP2 fills",1), ("net","Net after costs (NTD thousands)",.001),
        ("dd","Closed drawdown (NTD thousands)",.001), ("added_net","Added-fill net (NTD thousands)",.001)]):
        ax = axes[row,col]
        for method, group in test[test.minute.eq(minute)].groupby("method"):
            ax.plot(group.year,group[metric]*scale,label=method.replace("_"," "))
        ax.set_title(f"Minute {minute} | {title}")
        ax.grid(alpha=.2)
axes[0,0].legend()
fig.savefig(out / "annual.png", dpi=150)
for label, frame in (("ALL",test),("EXCLUDING 2026",test.query("year < 2026"))):
    print(label)
    print(frame.groupby(["minute","method"]).agg(reclaimed=("reclaimed","sum"), fills=("fills","sum"),
        booked=("booked","sum"), stops=("first_stop","sum"), tp1=("tp1","sum"), tp2=("tp2","sum"),
        net=("net","sum"), dd=("dd","max"), added=("added_fills","sum"), win=("added_wins","sum"),
        added_net=("added_net","sum"), booked_added_net=("added_fills_booked_net","sum"),
        positive=("net",lambda x:(x>0).sum()), extra_positive=("added_net",lambda x:(x>0).sum())).round(2).to_string())



