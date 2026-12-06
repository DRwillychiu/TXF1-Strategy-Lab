"""L7_ReboundLong v0.0.12 凍結的 MC 基準證據：MC 上新訊號 Hammer_Long_v0.0.12（預設輸入）匯出的報表，逐筆核對。
1. 把 Downloads 的原始匯出檔複製到 mc_reports（ASCII 檔名；原檔不動）。
2. 訊號名稱是 Hammer_Long_v0.0.12；策略參數和 12/5 13:43 保本開報表完全相同（含 BEOn＝true）。
3. 交易明細和 13:43 保本開報表逐列相同；72 組、淨利 2,034,400。
4. 72 組每組點數＝凍結基準逐筆 FREEZE_BASELINE_trades.csv（只差已知暖機單）。
執行（任何資料夾都可以，約 10 秒）：
  python -I -X utf8 "C:/Users/WILLY CHIU/Desktop/TXF1-Strategy-Lab/scripts/research/rebound_20261127/l7_v0012_mc_check.py"
預期最後一行：L7_V0012_MC 完成：…
"""
import hashlib
import shutil
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DOC = HERE.parents[2] / "docs/research/rebound_20261127"
SRC = Path(r"C:\Users\WILLY CHIU\Downloads\L7_v0012_freeze_20261205_1453.xls")
DST = DOC / "mc_reports/20261205_1453_v0.0.12_freeze_72trades.xls"
ON = DOC / "mc_reports/20261205_1343_BE60_BEon_1min_fixed.xls"
BASE = DOC / "l7_v0012_forward/FREEZE_BASELINE_trades.csv"
WARM = pd.Timestamp("2020-01-30 16:01")
OK = []


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


if DST.exists():
    check("mc_reports 副本已存在且和原始匯出檔相同（不覆蓋）", DST.read_bytes() == SRC.read_bytes())
else:
    shutil.copyfile(SRC, DST)
    check("原始匯出檔複製到 mc_reports、位元組相同", DST.read_bytes() == SRC.read_bytes(), sha(DST)[:8])


def setting_rows(f):
    d = pd.read_excel(f, sheet_name="設定", header=None)
    return [" ".join(str(c) for c in r if str(c) != "nan") for r in d.itertuples(index=False)]


def params(f):
    row = next(r for r in setting_rows(f) if r.startswith("策略參數"))
    return [p.strip() for p in row[row.index("(") + 1:row.rindex(")")].split(",")]


def trades(f):
    return pd.read_excel(f, sheet_name="交易明細", header=None).iloc[3:].reset_index(drop=True)


def net(f):
    s = pd.read_excel(f, sheet_name="策略分析", header=None)
    return float(s[s[0].astype(str).str.strip() == "淨利"].iloc[0, 1])


rows = setting_rows(DST)
check("報表的訊號是 Hammer_Long_v0.0.12", any("Hammer_Long_v0.0.12" in r for r in rows),
      next((r[:80] for r in rows if "Hammer_Long" in r), "找不到"))
p_new, p_on = params(DST), params(ON)
check("策略參數和 13:43 保本開報表完全相同（46 個，含 BEOn＝true）", p_new == p_on and len(p_new) == 46 and p_new[44] == "true",
      f"{len(p_new)} 個；第 45 個＝{p_new[44]}")
t_new, t_on = trades(DST), trades(ON)
check("交易明細和 13:43 保本開報表逐列相同", t_new.shape == t_on.shape and t_new.astype(str).equals(t_on.astype(str)), f"{len(t_new)} 列")
check("淨利 2,034,400", net(DST) == 2_034_400, f"{net(DST):,.0f}")

ent = [(pd.Timestamp(str(x[4])[:10] + " " + str(x[5])[:5]), float(x[8])) for x in t_new.itertuples(index=False)
       if isinstance(x[2], str) and x[2].startswith("進入")]
g = pd.DataFrame(ent, columns=["entry_time", "money"]).groupby("entry_time", as_index=False).money.sum()
g["mc_pts"] = g.money / 200
b = pd.read_csv(BASE, encoding="utf-8-sig", parse_dates=["entry_time"])
b = b[(b.entry_time >= "2020-01-01") & (b.entry_time != WARM)][["entry_time", "net_pts"]]
m = g.merge(b, on="entry_time", how="outer", indicator=True)
check("72 組、114 筆", len(g) == 72 and len(ent) == 114, f"{len(g)} 組、{len(ent)} 筆")
check("72 組每組點數＝凍結基準逐筆（兩邊都沒有多出來的組）",
      bool((m._merge == "both").all()) and float((m.mc_pts - m.net_pts).abs().max()) < 1e-9, f"{len(m)} 組")
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"MC 副本 {DST.name}｜SHA-256 {sha(DST)}")
print(f"L7_V0012_MC 完成：檢查 {len(OK)} 項全過")
