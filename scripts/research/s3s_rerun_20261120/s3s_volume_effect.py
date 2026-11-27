"""成交量欄位對 S3_S 1 分鐘警報的影響（資料的上漲量／下跌量 2025-11-03 起才有值）。推論。
Usage: python -I scripts/research/s3s_rerun_20261120/s3s_volume_effect.py <TXF1 1 分鐘.txt> <S3_S MC 報表.xls>
"""
import datetime as dt, importlib, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s16_v1260_port"))
from extract_mc_trades import load, trades  # noqa: E402
VOLDAY = dt.datetime(2025, 11, 3)
f1, rep = sys.argv[1:3]
T = trades(load(rep))
for t in T:
    t["e"] = dt.datetime.strptime(t["entry_dt"], "%Y-%m-%d %H:%M"); t["x"] = dt.datetime.strptime(t["exit_dt"], "%Y-%m-%d %H:%M")
print("| 成交量用法 | 全期淨利 | 2025-11-03 前 | 2025-11-03 起 | 1 分鐘警報筆數 | 警報平均（元） |")
print("|---|---|---|---|---|---|")
for mode, lab in (("updown", "同 MC（上漲＋下跌量；2025-11 前＝0）"), ("zero", "全部當 0（量的三項永遠不作用）"), ("total", "全部用總量（量的三項全期都作用）")):
    os.environ["S3S_VOL"] = mode
    import s3s_exit_replay as R; R = importlib.reload(R)
    m = R.Market(f1); res = R.run(m, T)
    a = sum(r["net"] for r in res if r["e"] < VOLDAY); b = sum(r["net"] for r in res if r["e"] >= VOLDAY)
    ml = [r for r in res if max(r["fills"], key=lambda z: z[0])[3] == "SX_VS_1M_Exit"]
    print(f"| {lab} | {a + b:,.0f} | {a:,.0f} | {b:,.0f} | {len(ml)} | {sum(r['net'] for r in ml) / max(1, len(ml)):,.0f} |")
