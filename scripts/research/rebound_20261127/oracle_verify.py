"""Final deterministic checks of full-minute accounting and corrected outputs."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/"docs/research/rebound_20261127/oracle_full"
checks={}
raw=pd.read_csv(OUT/"raw_coverage.csv")
checks["all_raw_rows_accounted"]=int(raw.raw_rows.sum())==3844381 and (raw.raw_rows==raw.rows_processed).all()
checks["all_27_years"]=len(raw)==27
annual=pd.read_csv(OUT/"annual_plans.csv")
checks["all_plan_years_including_zero"]=bool((annual.groupby(["gap_limit","scale","delay","slip","plan"]).year.nunique()==27).all())
checks["zero_rows_have_zero_totals"]=bool((annual.loc[annual.n==0,"total_ntd"]==0).all())
events=pd.read_csv(OUT/"events.csv")
tr=pd.read_csv(OUT/"trades.csv")
checks["net_fee_tax_identity"]=bool(np.allclose(tr.net_pts,tr.gross_fill_pts-tr.fee_pts-tr.tax_pts))
checks["ntd_points_identity"]=bool(np.allclose(tr.net_ntd,tr.net_pts*200))
checks["two_contract_exits"]=bool((tr.limits+tr.stops+tr.times==2).all())
segments=pd.read_csv(OUT/"segments.csv")
checks["tail_direction_recorded"]=set(segments.terminal_kind)=={"initial_unclassified","unconfirmed_low","unconfirmed_high"}
source=next((ROOT/".cache/quotes_merged").glob("*.txt"))
quotes=pd.read_csv(source,skipinitialspace=True,usecols=[2])
opens=quotes.iloc[:,0].to_numpy()
support=pd.read_csv(OUT/"support_events.csv")
entered=support[support.status=="entered"]
checks["support_raw_open_guard"]=bool((opens[entered.entry_index.astype(int)]>=entered.stop.to_numpy()).all())
days=pd.read_csv(OUT/"support_all_days.csv")
checks["support_all_days_ledger"]=int(days.has_candidate.sum())==support.day.nunique()
sc=ROOT/"scripts/research/rebound_20261127"
names=["oracle_full","oracle_summary","oracle_sensitivity","oracle_report","support_replication"]
checks["code_txt_match"]=all((sc/(n+".py")).read_bytes()==(sc/(n+".py.txt")).read_bytes() for n in names)
hashes={n:hashlib.sha256((sc/(n+".py")).read_bytes()).hexdigest() for n in names}
output={"checks":{k:bool(v) for k,v in checks.items()},"passed":int(sum(checks.values())),"total":len(checks),"code_sha256":hashes,
        "raw_sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
(OUT/"verification.json").write_text(json.dumps(output,indent=2),encoding="utf-8")
print(json.dumps(output,indent=2))
if not all(checks.values()):
    raise SystemExit(1)

