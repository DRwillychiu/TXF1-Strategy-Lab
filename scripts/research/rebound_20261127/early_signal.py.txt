from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[3]
out=root/"docs/research/rebound_20261127/early_minutes"
raw=pd.read_csv(root/".cache/quotes_merged/TXF1_1min_merged_20261125.txt",skipinitialspace=True)
raw.columns=raw.columns.str.strip(" <>")
ts=pd.to_datetime(raw.Date+" "+raw.Time,format="mixed")
seg=ts.diff().ne(pd.Timedelta(minutes=1)).cumsum().to_numpy()
df=pd.read_csv(out/"events.csv")
i=df.i.to_numpy()
j=(df.i+df.minute-1).clip(upper=len(raw)-1).to_numpy()
h,l,c=(raw[k].to_numpy() for k in ("High","Low","Close"))
ok=(seg[i]==seg[j])&(j==df.i+df.minute-1)&(h[j]>l[j])&(2*c[j]>=h[j]+l[j])
df["upper_half"]=ok
df["upper_half_net"]=df.net.where(ok,0.)
df["upper_half_filled"]=ok & df.entered
df.to_csv(out/"events_with_signal.csv",index=False)
def summarize(g):
    return g.agg(n=("i","size"),direct=("label",lambda x:x.eq("direct").sum()),
        filled=("entered","sum"),signal_filled=("upper_half_filled","sum"),
        gross=("gross0","mean"),net=("net","mean"),signal_net=("upper_half_net","mean"),
        unknown=("net",lambda x:x.isna().sum()))
a=summarize(df.groupby(["year","minute"]))
s=summarize(df.groupby("minute"))
a.to_csv(out/"annual_final.csv")
s.to_csv(out/"summary_final.csv")
fig,ax=plt.subplots(2,1,figsize=(10,7))
a.signal_net.unstack().plot(ax=ax[0],title="Annual B net: upper-half close signal",marker=".")
s[["gross","net","signal_net"]].plot(ax=ax[1],title="Same candidates: gross and net",marker="o")
for p in ax:
    p.axhline(0,color="black",linewidth=.7)
    p.set_ylabel("Two-contract points per candidate")
fig.tight_layout()
fig.savefig(out/"comparison.png",dpi=150)
print(s.to_string())
print(a[["net","signal_net"]].gt(0).groupby("minute").sum().to_string())
