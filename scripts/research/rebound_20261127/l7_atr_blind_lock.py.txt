"""L7_ReboundLong｜門檻 ATR 化盲測：開跑前寫死判定標準、算出 k、鎖雜湊（只執行一次；鎖檔已存在就拒絕覆蓋）。
Willy 12/4 原話：「那就做實際測試看看」（回應 ATR 盲測的目標與判定草稿）。
k＝凍結 v0.0.11 的 2026 年 28 組，進場當下「0.3% × 訊號 K 收盤 ÷ ATR14」的中位數，四捨五入到小數 2 位（不搜尋）。
執行（在專案根目錄，約 1 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_atr_blind_lock.py
預期最後一行：LOCK 完成：k＝…，標準雜湊 …
輸出：docs/research/rebound_20261127/L7_ATR_BLIND_CRITERIA_20261204.md、docs/research/rebound_20261127/l7_atr_blind/LOCK.json
"""
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "l7_atr_blind"
OUT.mkdir(parents=True, exist_ok=True)
LOCK = OUT / "LOCK.json"
assert not LOCK.exists(), "標準已經鎖過，不准覆蓋（要改標準必須 Willy 裁決後另開新檔）"

FROZEN_HASH = {"Hammer_Long_v0.0.11_frozen.txt": "7352f15228c9e1a302f6a4d7e27bcfc6f0b4614aa3429c9dc91f6b40125d7d91",
               "hammer_v011_ref.py": "8a13da44c1924af19393dca3663e42f34fb053143b7756e774d909c954e1a15e"}
for f, h in FROZEN_HASH.items():
    assert hashlib.sha256((HERE / f).read_bytes()).hexdigest() == h, f"凍結檔案被改過：{f}"

S = pd.read_csv(DOC / "inst_review/L7_QA_trades.csv", parse_dates=["entry_time"])
s26 = S[S.年 == 2026]
assert len(S) == 78 and len(s26) == 28, "凍結逐筆不是 78 組／2026 年 28 組"
k_raw = float(s26.門檻ATR.median())
k = round(k_raw, 2)
k_old = float(S[S.年 <= 2025].門檻ATR.median())

FROZEN = "KeyMode=0, VolMode=3, VolLen=10, VolMult=1.25, WickMult=1.0, UpperMaxRatio=1.0, WaveLen=5, TrendLen=40, TrendShift=7, TrendMode=4, MoveBar=9999"
L = ["# L7_ReboundLong｜門檻 ATR 化盲測：判定標準（2026-12-04，開跑前寫死）", "",
     "**一句話：把兩個 0.3% 門檻換成 ATR 單位（數值照 2026 年進場當下的等效值），其他規則一條都不動，看 2018–2025 年是不是也有優勢。**", "",
     "- Willy 12/4 原話：「那就做實際測試看看」（回應 ATR 盲測的目標與判定草稿）。",
     "- 要回答：2026 年賺錢的那種錘子，用波動單位定義之後，在 2018–2025 年、每個 1 萬點位階是不是也賺錢。", "",
     "## 一、改什麼", "",
     "| 項目 | v0.0.11（凍結） | ATR 版 |", "|---|---|---|",
     "| 下跌幅度 | 前 5 根到前 1 根收盤跌 > 0.3% | 跌幅點數 > k × ATR |",
     "| 下引線 | ≥ 收盤價的 0.3% | ≥ k × ATR |", "",
     f"- k＝{k}：凍結的 2026 年 28 組，進場當下「0.3% × 訊號 K 收盤 ÷ ATR」的中位數（{k_raw:.4f}），四捨五入到小數 2 位。程式算，不搜尋。",
     f"- 對照：2018–2025 年 50 組進場當下，0.3% 的中位數是 {k_old:.2f} ATR；所以 ATR 版在 2018–2025 年門檻比原本鬆，預期會多出新交易。",
     "- ATR＝訊號 K 在內的 14 根 60 分 K 平均真實區間（和 12/4 問答同一個算法）。",
     f"- 其他設定照凍結值：{FROZEN}；停損、目標、均線出場、收盤前平倉全部照 v0.0.11。",
     "- 回歸檢查：新輸入關閉時，逐筆要和 v0.0.11 的 78 組完全相同，引擎算出的 ATR 也要和 12/4 問答相同，才准跑 ATR 版。", "",
     "## 二、判定（只看 2018-01-01～2025-12-31 進場的 ATR 版交易）", "",
     "- R＝每口淨點 ÷（進場價 − 停損價）；扣滑價每口每邊 5 點（限價單不扣），和 v0.0.11 同口徑。",
     "- C1：全部交易平均 R > 0，而且 t ≥ 2（t＝平均 ÷ 標準差 × √組數）。",
     "- C2：新交易（v0.0.11 沒有的進場時間）平均 R > 0。",
     "- C3：每個 1 萬點位階段（該段 ≥ 10 組）平均 R > 0。",
     "- C4：贏過同期隨機進場。同年份、任意一分鐘進場，每一腿同持有分鐘數與口數、同成本、只做多，抽 10,000 次（種子 20261204）；"
     "以每口淨利 % 合計比較，p < 0.05。",
     "- 通過＝C1～C4 全部成立；不通過＝全部交易平均 R ≤ 0；其餘＝灰色。",
     "- 只列、不判定：毛利 R、每口淨利 %、逐年、2026 年（k 的來源，只當健全性檢查）、去掉最賺 5 組、中位數、下跌波後隨機進場對照。", "",
     "## 三、結果代表什麼", "",
     "| 結果 | 代表 | 下一步 |", "|---|---|---|",
     "| 通過 | 優勢跨年代、跨位階都在 | 用新交易做停損研究 → MC 核對 → 重訂前瞻（新版本要 Willy 裁決） |",
     "| 不通過 | 2026 年的獲利來自那一年的行情 | L7 只留 v0.0.11 前瞻追蹤，不做停損研究、不進真錢 |",
     "| 灰色 | 方向對、證據不夠 | 等前瞻資料 |", "",
     "## 四、紀律", "",
     "- 看到結果後不改標準、不改 k、不再試別的 k。",
     "- 多重檢定試驗數 +1（1,061 → 1,062）。",
     "- v0.0.11 照樣凍結、前瞻照跑；開跑前後各檢查一次凍結檔雜湊。",
     "- Python＝推論；通過也要 MC 報表核對才算實證。"]
crit = DOC / "L7_ATR_BLIND_CRITERIA_20261204.md"
crit.write_bytes(("\n".join(L) + "\n").encode("utf-8"))
sha = hashlib.sha256(crit.read_bytes()).hexdigest()
LOCK.write_text(json.dumps(dict(k=k, k_raw=k_raw, k_old_median_2018_2025=k_old, criteria_file=crit.name, criteria_sha256=sha,
                                locked_at=datetime.now().isoformat(timespec="seconds"), trials_after=1062,
                                placebo_draws=10000, seed=20261204, frozen_hashes=FROZEN_HASH), ensure_ascii=False, indent=1),
                encoding="utf-8")
shutil.copyfile(__file__, str(__file__) + ".txt")
print("\n".join(L))
print(f"LOCK 完成：k＝{k}，標準雜湊 {sha}")
