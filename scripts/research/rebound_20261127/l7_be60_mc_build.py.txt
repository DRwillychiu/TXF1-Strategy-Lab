"""L7_ReboundLong｜保本 MC 研究版：由凍結檔加一個輸入 BEOn 產生，並檢查只改了該改的地方（Willy 12/4「照建議」）。
保本＝第一口（均線出場 HM_MAHalf）出場價高於進場價之後，60 分 K 收盤 ≤ 進場價，下一分鐘開盤市價全出（HM_BE60）。
來源：Hammer_Long_v0.0.11_frozen.txt（雜湊 7352f152，不動）。輸出：Hammer_Long_v0.0.11_BE60.txt（純 ASCII、LF）。
BEOn 預設 false＝和凍結版相同；true＝Python 引擎 l7_exit_ref.py 的 BEMode=1、BECheck=3、BEProfit=1（l7_exit/be1_60）。
另外印出「MC 對帳預期」：BEOn 開、關兩份 MC 報表應該只有哪幾組不同（Python 推論）。
執行（在專案根目錄，幾秒）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_be60_mc_build.py
預期最後一行：L7_BE60_MC 完成：…
"""
import difflib
import hashlib
import shutil
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = HERE / "Hammer_Long_v0.0.11_frozen.txt"
OUT = HERE / "Hammer_Long_v0.0.11_BE60.txt"
E = ROOT / "docs/research/rebound_20261127/l7_exit"
FROZEN_SHA = "7352f15228c9e1a302f6a4d7e27bcfc6f0b4614aa3429c9dc91f6b40125d7d91"
OK = []


def check(name, ok, detail=""):
    OK.append(bool(ok))
    print(("OK  " if ok else "NG  ") + name + (f"：{detail}" if detail != "" else ""), flush=True)
    assert ok, f"檢查不符，停止：{name} {detail}"


def f0(x):
    return f"{x:,.0f}".replace("-", "−")


raw = SRC.read_bytes()
check("開始：凍結檔雜湊不變", hashlib.sha256(raw).hexdigest() == FROZEN_SHA, FROZEN_SHA[:8])
check("凍結檔是 LF 換行", b"\r\n" not in raw)
old_txt = raw.decode("ascii")

EDITS = [
    # 1. 檔頭說明
    ("    Hammer_Long v0.0.11 frozen (2026-12-03). Research only, not live.\n"
     "    Same logic as v0.0.11. Input defaults = the 10 frozen values.\n",
     "    Hammer_Long v0.0.11 frozen + research input BEOn (2026-12-04). Research only, not live.\n"
     "    BEOn = false (default): same as v0.0.11 frozen. Other input defaults = the 10 frozen values.\n"
     "    BEOn = true: after the MA half exit (HM_MAHalf) fills above the entry price, the rest\n"
     "    exits next bar at market (HM_BE60) when a 60 min close is at or below the entry price.\n"),
    # 2. 輸入（預設關閉）
    ("    DayEnd(1345), NightEnd(500),\n    PrintAudit(true);\n",
     "    DayEnd(1345), NightEnd(500),\n"
     + "    BEOn(false),".ljust(48) + "{ true = breakeven of the rest, 60 min close check }\n"
     "    PrintAudit(true);\n"),
    # 3. 變數
    ("    SlotKey(0), SlotIdx(0), SlotN(0), SlotTo(0);\n",
     "    SlotKey(0), SlotIdx(0), SlotN(0), SlotTo(0),\n"
     "    BEEntry(0), P1Price(0), BEArmed(false), BEExit(false), HalfPending(false);\n"),
    # 4. 每根 K 重設
    ("ExitCode = 0;\nHalfOut = false;\n",
     "ExitCode = 0;\nHalfOut = false;\nBEExit = false;\n"),
    # 5. 新部位：記下進場價（進場那一分鐘的開盤價＝市價單成交價，和 Python 的 entry 相同）
    ("        HighSince = High;\n        if PrintAudit then\n            Print(\"HM_FILL date=\"",
     "        HighSince = High;\n        BEEntry = Open;\n        BEArmed = false;\n        P1Price = 0;\n"
     "        if PrintAudit then\n            Print(\"HM_FILL date=\""),
    # 6. 均線出場那口成交的那一分鐘：記下出場價（開盤價），出場價 > 進場價才啟動保本
    ("    if InOrderZone or IsCheckBar or (FlatOn and SessionBreak) then\n        ExitFlat = true;\nend;\n",
     "    if InOrderZone or IsCheckBar or (FlatOn and SessionBreak) then\n        ExitFlat = true;\nend;\n"
     "\n"
     "{ ---------- breakeven research: the MA half exit filled at the open of this bar ---------- }\n"
     "if HalfPending then begin\n"
     "    HalfPending = false;\n"
     "    if MarketPosition = 1 then begin\n"
     "        P1Price = Open;\n"
     "        BEArmed = BEOn and P1Price > BEEntry;\n"
     "        if PrintAudit and BEOn then\n"
     "            Print(\"HM_HALFFILL date=\", Date:7:0, \" time=\", Time:4:0,\n"
     "                \" p1=\", P1Price:8:0, \" entry=\", BEEntry:8:0,\n"
     "                \" qty=\", CurrentContracts:2:0, \" armed=\", BEArmed);\n"
     "    end;\n"
     "end;\n"),
    # 7. 60 分 K 收盤 ≤ 進場價：保本出場（只在沒有清倉、失效、收盤停損、跌破前低的時候，和 Python 的 code == 0 相同）
    ("                    if not TailArmed and FinClose > MeanShort then begin\n"
     "                        TailArmed = true;\n"
     "                        if CurrentContracts > HalfQty then\n"
     "                            HalfOut = true;\n"
     "                    end;\n",
     "                    if not TailArmed and FinClose > MeanShort then begin\n"
     "                        TailArmed = true;\n"
     "                        if CurrentContracts > HalfQty then\n"
     "                            HalfOut = true;\n"
     "                    end;\n"
     "                    if BEArmed and FinClose <= BEEntry then begin\n"
     "                        BEExit = true;\n"
     "                        if PrintAudit then\n"
     "                            Print(\"HM_BE60 date=\", Date:7:0, \" time=\", Time:4:0,\n"
     "                                \" close=\", FinClose:8:0, \" entry=\", BEEntry:8:0);\n"
     "                    end;\n"),
    # 8. 市價全出後，下一分鐘檢查空手
    ("    if ExitFlat or ExitCode > 0 then\n        ExitSent = true;\n",
     "    if ExitFlat or ExitCode > 0 or BEExit then\n        ExitSent = true;\n"),
    # 9. 保本出場委託：排在跌破前低之後、其他委託之前（和 Python 引擎同順序；這根不掛目標單）
    ("    else if ExitCode = 3 then\n        Sell (\"HM_LowBreak\") next bar at market\n",
     "    else if ExitCode = 3 then\n        Sell (\"HM_LowBreak\") next bar at market\n"
     "    else if BEExit then\n        Sell (\"HM_BE60\") next bar at market\n"),
    # 10. 送出均線出場那口時，記下「下一分鐘確認成交價」
    ("        if HalfOut then\n            Sell (\"HM_MAHalf\") HalfQty contracts next bar at market;\n",
     "        if HalfOut then begin\n            Sell (\"HM_MAHalf\") HalfQty contracts next bar at market;\n"
     "            HalfPending = true;\n        end;\n"),
]
txt = old_txt
for n, (a, b) in enumerate(EDITS, 1):
    check(f"改動 {n}：原文剛好出現一次", txt.count(a) == 1, txt.count(a))
    txt = txt.replace(a, b)
new_raw = txt.encode("ascii")
OUT.write_bytes(new_raw)
check("輸出純 ASCII、LF 換行", all(c < 128 for c in new_raw) and b"\r\n" not in new_raw, f"{len(new_raw):,} 位元組")

# 和凍結版逐行比：被改掉的只能是這 5 行，其餘全是新增
ol, nl = old_txt.splitlines(), txt.splitlines()
ud = list(difflib.unified_diff(ol, nl, "Hammer_Long_v0.0.11_frozen.txt", OUT.name, n=0, lineterm=""))
removed = [x[1:] for x in ud if x.startswith("-") and not x.startswith("---")]
added = [x[1:] for x in ud if x.startswith("+") and not x.startswith("+++")]
EXP_REMOVED = ["    Hammer_Long v0.0.11 frozen (2026-12-03). Research only, not live.",
               "    Same logic as v0.0.11. Input defaults = the 10 frozen values.",
               "    SlotKey(0), SlotIdx(0), SlotN(0), SlotTo(0);",
               "    if ExitFlat or ExitCode > 0 then",
               "        if HalfOut then"]
check("和凍結版比：只改這 5 行，其餘是新增", sorted(removed) == sorted(EXP_REMOVED), f"改 {len(removed)} 行、加 {len(added)} 行")
check("BEOn 預設 false", "    BEOn(false)," in txt)
print("\n### 和凍結版的差異（- 凍結版、+ 研究版）")
for x in ud:
    print(x)

# MC 對帳預期：BEOn=true 時，MC 報表應該只有這幾組和 BEOn=false 不同（Python 推論：l7_exit 的 be1_60 對 regress）
r = pd.read_csv(E / "regress/trades.csv", encoding="utf-8-sig").set_index("entry_time")
b = pd.read_csv(E / "be1_60/trades.csv", encoding="utf-8-sig").set_index("entry_time")
lr = pd.read_csv(E / "regress/exit_legs.csv", encoding="utf-8-sig")
lb = pd.read_csv(E / "be1_60/exit_legs.csv", encoding="utf-8-sig")
check("保本開、關的進場組完全相同", list(r.index) == list(b.index), f"{len(r)} 組")
diff = [k for k in r.index if r.exits[k] != b.exits[k] or r.exit_time[k] != b.exit_time[k] or abs(r.net_pts[k] - b.net_pts[k]) > 1e-9]
print(f"\n### MC 對帳預期：BEOn=true 只有 {len(diff)} 組和 BEOn=false 不同（Python 推論；大台 1 點 200 元，扣滑價每口每邊 5 點）")
for k in diff:
    for lab, t, lg in (("BEOn=false", r, lr), ("BEOn=true", b, lb)):
        legs = lg[lg.entry_time == k]
        print(f"- 進場 {k[:16]} @ {t.entry[k]:,.0f}｜{lab}：" + "；".join(
            f"{x.name} {x.time[5:16]} @ {x.price:,.0f}×{x.qty}" for x in legs.itertuples())
            + f"｜淨 {f0(t.net_pts[k])} 點（{f0(t.net_pts[k] * 200)} 元）")
tot_r, tot_b = r.net_pts.sum(), b.net_pts.sum()
print(f"- 全部 {len(r)} 組合計：BEOn=false {f0(tot_r)} 點（{f0(tot_r * 200)} 元）；BEOn=true {f0(tot_b)} 點（{f0(tot_b * 200)} 元）")

check("結束：凍結檔雜湊不變", hashlib.sha256(SRC.read_bytes()).hexdigest() == FROZEN_SHA, FROZEN_SHA[:8])
shutil.copyfile(__file__, str(__file__) + ".txt")
print(f"研究版 SHA {hashlib.sha256(new_raw).hexdigest()[:8]}｜檢查 {len(OK)} 項全過")
print("L7_BE60_MC 完成：輸出", OUT)
