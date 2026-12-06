from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[3]
src=root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt"
out=root/"docs/research/rebound_20261127/taylor_default_gate"
out.mkdir(exist_ok=True)
raw=pd.read_csv(src,skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
years=pd.to_datetime(raw.Date,format="mixed").dt.year
annual=raw.Low.groupby(years).agg(bars="size",lowest_point="min")
annual["min_contract_ntd"]=(annual.lowest_point-2)*200
annual["author_capital_ntd"]=10000
assert len(raw)==3844381 and list(annual.index)==list(range(2000,2027))
assert annual.min_contract_ntd.gt(10000).all()
annual["original_fills"]=0
annual["two_minute_fills"]=0
annual["original_net_ntd"]=0
annual["two_minute_net_ntd"]=0
annual.to_csv(out/"annual_gate.csv")
ax=annual.min_contract_ntd.plot(figsize=(10,3.7),marker=".",title="TXF author-default funding gate (100% margin)")
ax.axhline(10000,color="red",label="Author initial capital")
ax.set_ylabel("NTD")
ax.legend(["Minimum one-contract funding bound","Author initial capital"])
ax.figure.tight_layout()
ax.figure.savefig(out/"annual_gate.png",dpi=150)
print(len(raw),len(annual),annual.min_contract_ntd.min(),annual.min_contract_ntd.idxmin())
