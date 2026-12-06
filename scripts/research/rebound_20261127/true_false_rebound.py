"""Walk-forward comparison of true lows and false rebounds using entry-time features only."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oracle_full import execution

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "true_false_out"
OUT.mkdir(exist_ok=True)
SOURCE = next((ROOT / ".cache/quotes_merged").glob("*.txt"))
FEATURES = [
    "low_volume_ratio", "signal_volume_ratio", "low_range_ratio",
    "signal_range_ratio", "low_close_position", "signal_close_position",
    "rebound_fraction", "down_fraction_10", "new_low_count_10",
    "max_bar_share_10", "drop_straightness", "minutes_from_high",
    "break_prior_day_low", "break_20day_low", "support_distance_atr",
    "night",
]


def auc(values, labels):
    order = pd.Series(values).rank(method="average").to_numpy()
    pos = labels == 1
    n1, n0 = int(pos.sum()), int((~pos).sum())
    if not n1 or not n0:
        return np.nan
    return (order[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def main():
    raw = pd.read_csv(SOURCE, skipinitialspace=True)
    raw.columns = raw.columns.str.strip(" <>")
    ts = pd.DatetimeIndex(pd.to_datetime(raw.Date + " " + raw.Time, format="mixed"))
    o, h, l, c, v = (raw[name].to_numpy(float) for name in ("Open", "High", "Low", "Close", "TotalVolume"))
    n = len(raw)
    gaps = np.r_[0, np.diff(ts.values).astype("timedelta64[m]").astype(int)]
    segment = np.cumsum(gaps > 1)
    years = ts.year.to_numpy()
    minute = ts.hour * 60 + ts.minute
    night = ((minute >= 900) | (minute < 360)).astype(int)

    # Trading-day mapping. Night bars belong to the next observed day session.
    calendar = ts.values.astype("datetime64[D]")
    day_dates = np.unique(calendar[night == 0])
    shifted = (ts.values - np.timedelta64(6, "h")).astype("datetime64[D]")
    tday = np.searchsorted(day_dates, calendar)
    tday[night == 1] = np.searchsorted(day_dates, shifted[night == 1], side="right")
    valid_day = tday < len(day_dates)

    frame = pd.DataFrame({"h": h, "l": l, "c": c, "v": v, "seg": segment})
    prior_high_60 = frame.groupby("seg").h.transform(lambda x: x.rolling(60, min_periods=20).max().shift(1)).to_numpy()
    med_vol_20 = frame.groupby("seg").v.transform(lambda x: x.rolling(20, min_periods=10).median().shift(1)).to_numpy()
    bar_range = h - l
    med_range_20 = pd.Series(bar_range).groupby(segment).transform(
        lambda x: x.rolling(20, min_periods=10).median().shift(1)
    ).to_numpy()
    prev_close = np.r_[np.nan, c[:-1]]
    true_range = np.maximum(bar_range, np.maximum(np.abs(h - prev_close), np.abs(l - prev_close)))
    atr14 = pd.Series(true_range).groupby(segment).transform(
        lambda x: x.rolling(14, min_periods=14).mean().shift(1)
    ).to_numpy()

    day_table = pd.DataFrame({"td": tday[valid_day], "low": l[valid_day], "close": c[valid_day]}).groupby("td").agg(
        low=("low", "min"), close=("close", "last")
    )
    prior_day_low = day_table.low.shift(1).reindex(tday).to_numpy()
    prior_20day_low = day_table.low.shift(1).rolling(20, min_periods=10).min().reindex(tday).to_numpy()

    candidates = []
    last_signal = {}
    for i in range(21, n - 61):
        low_i = i - 1
        entry = i + 1
        if gaps[i] != 1 or gaps[entry] != 1 or segment[i - 20] != segment[entry]:
            continue
        if not valid_day[i] or not np.isfinite(prior_high_60[low_i]) or not np.isfinite(atr14[i]):
            continue
        # The candidate low is completed before the visible one-minute rebound bar.
        if l[low_i] > np.min(l[low_i - 4:low_i + 1]):
            continue
        if not (c[i] > c[low_i] and h[i] > h[low_i] and l[i] >= l[low_i]):
            continue
        drop = prior_high_60[low_i] - l[low_i]
        if drop / prior_high_60[low_i] < 0.005:
            continue
        seg = int(segment[i])
        if i - last_signal.get(seg, -10**9) < 15:
            continue
        last_signal[seg] = i
        finish = i + 60
        if segment[finish] != seg:
            continue

        entry_fill = o[entry] + 5
        stop = np.floor(l[low_i]) - 1
        target1 = np.ceil(entry_fill + drop / 4)
        target2 = np.ceil(entry_fill + drop / 2)
        label = "unresolved"
        for j in range(entry, finish + 1):
            if l[j] <= stop:
                label = "false"
                break
            if h[j] > target2:
                label = "true"
                break
            if h[j] > target1 and label == "unresolved":
                label = "partial"

        high_pos = low_i - 59 + int(np.argmax(h[low_i - 59:low_i + 1]))
        path = c[high_pos:low_i + 1]
        total_path = np.abs(np.diff(path)).sum()
        recent_lows = l[low_i - 9:low_i + 1]
        new_lows = sum(recent_lows[k] < np.min(recent_lows[:k]) for k in range(1, len(recent_lows)))
        result = execution(o, h, l, c, entry, finish, l[low_i], drop, 5, "B")
        candidate = {
            "year": int(years[entry]), "signal_time": str(ts[i]), "entry_time": str(ts[entry]),
            "signal_index": i, "entry_index": entry, "candidate_low": l[low_i],
            "drop_points": drop, "label": label, "b_net_points": result["net_pts"],
            "low_volume_ratio": v[low_i] / med_vol_20[low_i],
            "signal_volume_ratio": v[i] / med_vol_20[i],
            "low_range_ratio": bar_range[low_i] / med_range_20[low_i],
            "signal_range_ratio": bar_range[i] / med_range_20[i],
            "low_close_position": (c[low_i] - l[low_i]) / max(bar_range[low_i], 1e-9),
            "signal_close_position": (c[i] - l[i]) / max(bar_range[i], 1e-9),
            "rebound_fraction": (c[i] - l[low_i]) / drop,
            "down_fraction_10": np.mean(c[low_i - 9:low_i + 1] < o[low_i - 9:low_i + 1]),
            "new_low_count_10": new_lows,
            "max_bar_share_10": np.max(true_range[low_i - 9:low_i + 1]) / drop,
            "drop_straightness": drop / max(total_path, 1e-9),
            "minutes_from_high": low_i - high_pos,
            "break_prior_day_low": int(np.isfinite(prior_day_low[i]) and l[low_i] < prior_day_low[i]),
            "break_20day_low": int(np.isfinite(prior_20day_low[i]) and l[low_i] < prior_20day_low[i]),
            "support_distance_atr": (l[low_i] - prior_day_low[i]) / atr14[i] if np.isfinite(prior_day_low[i]) else np.nan,
            "night": night[i],
        }
        candidates.append(candidate)

    events = pd.DataFrame(candidates)
    events.to_csv(OUT / "events.csv", index=False, encoding="utf-8-sig")

    labeled = events[events.label.isin(["true", "false"])].copy()
    labeled["target"] = (labeled.label == "true").astype(int)
    feature_rows = []
    for year, group in labeled.groupby("year"):
        for feature in FEATURES:
            usable = group.dropna(subset=[feature])
            if usable.target.nunique() < 2:
                continue
            feature_rows.append({
                "year": year, "feature": feature, "n": len(usable),
                "true_mean": usable.loc[usable.target == 1, feature].mean(),
                "false_mean": usable.loc[usable.target == 0, feature].mean(),
                "auc": auc(usable[feature].to_numpy(), usable.target.to_numpy()),
            })
    pd.DataFrame(feature_rows).to_csv(OUT / "feature_by_year.csv", index=False, encoding="utf-8-sig")

    # Walk-forward score. Each test year uses only earlier years.
    scored = []
    weights = []
    for year in range(2005, 2027):
        train = labeled[labeled.year < year].copy()
        test = labeled[labeled.year == year].copy()
        if len(train) < 200 or len(test) == 0:
            continue
        med = train[FEATURES].median()
        fill_train = train[FEATURES].fillna(med)
        scale = fill_train.std().replace(0, np.nan)
        effect = (
            fill_train[train.target.to_numpy() == 1].mean()
            - fill_train[train.target.to_numpy() == 0].mean()
        ) / scale
        weight = effect.clip(-1, 1).fillna(0)
        z_train = ((fill_train - med) / scale).replace([np.inf, -np.inf], 0).fillna(0).clip(-3, 3)
        threshold = (z_train * weight).sum(axis=1).quantile(0.75)
        fill_test = test[FEATURES].fillna(med)
        z_test = ((fill_test - med) / scale).replace([np.inf, -np.inf], 0).fillna(0).clip(-3, 3)
        test["score"] = (z_test * weight).sum(axis=1)
        test["selected"] = test.score >= threshold
        test["test_year"] = year
        scored.append(test)
        for feature in FEATURES:
            weights.append({"test_year": year, "feature": feature, "weight": weight[feature], "threshold": threshold})
    scored = pd.concat(scored, ignore_index=True)
    scored.to_csv(OUT / "walkforward_events.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(weights).to_csv(OUT / "walkforward_weights.csv", index=False, encoding="utf-8-sig")

    annual_rows = []
    for year in range(2000, 2027):
        all_year = events[events.year == year]
        row = {
            "year": year, "candidates": len(all_year),
            "true": int((all_year.label == "true").sum()),
            "false": int((all_year.label == "false").sum()),
            "partial": int((all_year.label == "partial").sum()),
            "unresolved": int((all_year.label == "unresolved").sum()),
            "all_b_mean": all_year.b_net_points.mean() if len(all_year) else np.nan,
        }
        test = scored[scored.test_year == year] if year >= 2005 else pd.DataFrame()
        selected = test[test.selected] if len(test) else pd.DataFrame()
        row.update({
            "walkforward_scored": len(test), "selected": len(selected),
            "selected_true_rate": selected.target.mean() if len(selected) else np.nan,
            "all_labeled_true_rate": test.target.mean() if len(test) else np.nan,
            "selected_b_mean": selected.b_net_points.mean() if len(selected) else np.nan,
            "scored_b_mean": test.b_net_points.mean() if len(test) else np.nan,
        })
        annual_rows.append(row)
    annual = pd.DataFrame(annual_rows)
    annual.to_csv(OUT / "annual.csv", index=False, encoding="utf-8-sig")

    summary = {
        "raw_rows": n, "raw_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "candidate_count": len(events), "labeled_count": len(labeled),
        "features": FEATURES, "first_walkforward_year": 2005,
        "signal": "completed candidate low, then one visible up minute, entry next minute open",
        "true_label": "D/2 strict-cross target before low-1 stop within 60 minutes",
        "false_label": "low-1 stop before D/4 strict-cross target within 60 minutes",
        "selection": "top quartile of prior-years-only fixed-feature score",
    }
    (OUT / "manifest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    print(annual.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()

