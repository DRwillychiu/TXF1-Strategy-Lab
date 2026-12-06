import io
import sys
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
import openpyxl
import pandas as pd

book = openpyxl.load_workbook(io.BytesIO(Path(sys.argv[1]).read_bytes()), read_only=True, data_only=True)
orders = [r for r in list(book.worksheets[1].values)[3:] if r[2]]
rows = []
for a, b in zip(orders[::2], orders[1::2]):
    fee_tax = a[7] * (70 + .004 * (a[6] + b[6]))
    rows.append((pd.Timestamp.combine(a[4], a[5]), pd.Timestamp.combine(b[4], b[5]),
                 a[7], a[8] - fee_tax))
fills = pd.DataFrame(rows, columns=["entry", "exit", "qty", "adjusted"])
assert (fills.entry.dt.year == fills.exit.dt.year).all()
d = fills.groupby("entry")[["qty", "adjusted"]].sum()
settings = list(book.worksheets[4].values)
capital = 2_000_000
end_date = settings[17][1].date()
root = Path(__file__).resolve().parents[3] / "docs/research/rebound_20261127"
start_date = date(2025, 1, 1)
end_date = min(end_date, date(2026, 12, 31))
days = (end_date - start_date).days + 1
g = d[d.index.to_series().dt.date.between(start_date, end_date)]
net = g.adjusted.sum()
risk = pd.read_csv(root/"hammer_mc_equity_mdd.csv")
mdd_row = risk.query("path == 'high_first' and ranking == 'cash'").iloc[0]
mdd, mdd_cash = mdd_row.percent, mdd_row.cash
loss = -g.adjusted.clip(upper=0).sum()
pf = g.adjusted.clip(lower=0).sum() / loss
per_contract = net / g.qty.sum()
annual = (1 + net / capital)**(365 / days) - 1
win = (g.adjusted > 0).mean()
metrics = [f"{annual:+.2%}", f"{mdd:.2%} / {mdd_cash:,.0f}", f"{win:.2%}",
           f"{per_contract/10000:+.4f} / {per_contract/(capital/2):+.4%}",
           f"{pf:.2f}", f"{net:+,.0f}"]
print(days, len(g), int(g.qty.sum()), metrics)
plt.rcParams["font.family"] = ["Microsoft JhengHei", "DejaVu Sans"]
fig, ax = plt.subplots(figsize=(10,4.6), layout="constrained")
ax.axis("off")
ax.set_title("\u53f0\u6307\u671f\u6436\u53cd\u5f48\uff5cMultiCharts \u91cd\u8dd1\u7e3e\u6548",
             color="#163b39", fontsize=20, pad=18)
labels = ["\u5e74\u5316", "MDD (\u76e4\u4e2d\u4e0a\u754c % / \u5143)", "\u52dd\u7387", "\u6bcf\u53e3\u671f\u671b\u503c (\u842c / %)",
          "\u7372\u5229\u56e0\u5b50", "\u6263\u6210\u672c\u6de8\u5229 (\u5143)"]
table = ax.table(cellText=list(zip(labels, metrics)),
                 colLabels=["", f"{start_date:%Y/%m/%d} - {end_date:%Y/%m/%d}"],
                 bbox=[.06,.12,.88,.80], loc="center", cellLoc="left")
table.auto_set_font_size(False)
table.set_fontsize(13)
for (row, col), cell in table.get_celld().items():
    cell.set_facecolor("#eaf2f0" if row % 2 == 0 else "white")
    cell.set_edgecolor("white")
    if col:
        cell.set_text_props(color="#176655", weight="bold")
ax.text(.06,.03, "\u5c08\u7528\u672c\u91d1 200 \u842c\u5143\uff0c\u5df2\u6263\u624b\u7e8c\u8cbb\u3001\u4ea4\u6613\u7a05\u53ca\u6ed1\u50f9\u3002MDD " + mdd_row.time + "\uff08\u53f0\u5317\uff09",
        transform=ax.transAxes, fontsize=10, color="#495a59")
fig.savefig(root/"hammer_mc_snapshot.png", dpi=155, facecolor="white")
