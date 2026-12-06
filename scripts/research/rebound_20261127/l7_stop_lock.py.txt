"""L7_ReboundLong｜停損研究：開跑前寫死判定標準、鎖雜湊（只執行一次；鎖檔已存在就拒絕覆蓋）。
Willy 12/4 原話：「停損研究照跑」「改成砍半 17%」。協定：HAMMER_V012_STOP_PROTOCOL_DRAFT_20261204.md（防線①–④）。
執行（在專案根目錄，約 1 秒）：
  python -I -X utf8 scripts/research/rebound_20261127/l7_stop_lock.py
預期最後一行：LOCK 完成：標準雜湊 …
輸出：docs/research/rebound_20261127/L7_STOP_CRITERIA_20261204.md、docs/research/rebound_20261127/l7_stop/LOCK.json
"""
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DOC = ROOT / "docs/research/rebound_20261127"
OUT = DOC / "l7_stop"
OUT.mkdir(parents=True, exist_ok=True)
LOCK = OUT / "LOCK.json"
assert not LOCK.exists(), "標準已經鎖過，不准覆蓋（要改標準必須 Willy 裁決後另開新檔）"
FROZEN_HASH = {"Hammer_Long_v0.0.11_frozen.txt": "7352f15228c9e1a302f6a4d7e27bcfc6f0b4614aa3429c9dc91f6b40125d7d91",
               "hammer_v011_ref.py": "8a13da44c1924af19393dca3663e42f34fb053143b7756e774d909c954e1a15e"}
for f, h in FROZEN_HASH.items():
    assert hashlib.sha256((HERE / f).read_bytes()).hexdigest() == h, f"凍結檔案被改過：{f}"
ENGINE_SHA = hashlib.sha256((HERE / "l7_stop_ref.py").read_bytes()).hexdigest()

L = ["# L7_ReboundLong｜停損研究：判定標準（2026-12-04，開跑前寫死）", "",
     "**一句話：在 v0.0.11 的 60 分收盤停損外面，各自加一道防線，看能不能少賠又不砍到賺錢的單；照協定第三節判定，防線①的壓力上限照 Willy 12/4 改成砍半（17%）。**", "",
     "- Willy 12/4 原話：「停損研究照跑」「改成砍半 17%」。",
     "- 協定：`HAMMER_V012_STOP_PROTOCOL_DRAFT_20261204.md`（防線①–④）。對象：凍結 v0.0.11 的 78 組。",
     f"- 引擎：`scripts/research/rebound_20261127/l7_stop_ref.py`（SHA {ENGINE_SHA[:8]}；新輸入全關時和 v0.0.11 逐筆相同）。", "",
     "## 一、候選（共 7 組試驗）", "",
     "| 防線 | 做法 | 候選 |", "|---|---|---|",
     "| ① 盤中安全網 | 進場後掛停損單在 floor(進場價 − k × 訊號 ATR14)，全部口數 | k＝2（主）；1.5、2.5 只做高原檢查 |",
     "| ③ 破線後主動防線 | 每根 15 分 K（盤別開盤起算）收盤 ≤ 停損線 → 下一分鐘開盤市價全出 | 15 分（主）；30 分只列對照、不單獨採用 |",
     "| ④ 時間停損 | 進場後第 1 根 60 分 K 收盤 < 進場價 → 下一分鐘開盤市價全出 | 1 小時 |",
     "| 組合確認 | 2 層以上通過才跑 | 1 組 |", "",
     "- 防線②（60 分 K 收盤跌破停損線）照舊。不測賺錢中的保本、移動停損、回吐停利。", "",
     "## 二、判定", "",
     "- 口徑：每口名目 %＝淨點（2 口）÷ 2 ÷ 進場價 × 100，依進場年份分 2018–2025、2026 兩段；滑價每口每邊 5 點（限價單不扣）。原版＝新輸入全關（＝v0.0.11）。", "",
     "| 防線 | 必須全部符合才採用 |", "|---|---|",
     "| ① | (a) 壓力測試：2018 年以來開到收跌幅最大的 5 根 60 分 K，在該根開盤進場，以現在指數、現在 ATR14 計，安全網成交滑價 20 點，"
     "單筆最大虧損 ≤ 本金 17%（大台 2 口／200 萬；沒有安全網是 34%，至少砍半）。(b) 全期每口名目 % 合計 ≥ 原版 × 0.9。 |",
     "| ③ | (a) 收盤停損超跌點數 ≤ 原版 × 0.7（HM_CloseStop＋HM_TFStop 出場腿：Σ(停損線 − 成交價) × 口數）。(b) 兩段每口名目 % 合計都 ≥ 原版。 |",
     "| ④ | 兩段每口名目 % 合計都 > 原版。 |",
     "| 共同 | (c1) 原版最賺 5 組（淨點）每組保留 ≥ 90%（同進場時間；不見了算沒保留）。"
     "(c2) 防線①：安全網成交滑價改 20 點重跑，(b)(c1) 仍成立。(c3) 防線①：k＝1.5、2、2.5 都符合 (a)(b)(c1)(c2) 才採用 k＝2。 |", "",
     "- 組合確認（2 層以上通過才跑；①用 k＝2、③用 15 分、④用 1 小時）：兩段每口名目 % 合計都 ≥ 原版，而且 (c1) 成立；含①時，滑價 20 點版也要成立。"
     "成立就採用組合；不成立就只採用全期合計最高的單一層（同分選簡單的：① → ④ → ③）。",
     "- 只有一層通過就直接採用那一層；都不通過＝v0.0.11 不動。", "",
     "## 三、實作口徑", "",
     "1. ATR＝訊號 K 在內的 14 根 60 分 K 平均真實區間（和 ATR 盲測、12/4 問答同算法）。",
     "2. 安全網、③、④ 都從進場後下一分鐘起作用；市價出場都在下一分鐘開盤成交（每口每邊 5 點）。",
     "3. ③「破線後才啟動」：15 分 K 收在線下本身就代表已經破線，所以等於每根 15 分 K 收盤檢查一次；最後一分鐘缺時，下一分鐘才看到（同 60 分 K 的做法）。",
     "4. ④「1 小時後」＝進場後第 1 根 60 分 K 收盤（進場在 60 分 K 的第一分鐘）；「成本下」＝收盤 < 進場價。",
     "5. 壓力測試：只用已收盤的 60 分 K（切法同引擎，盤別開盤起算），2018-01-01 以後開盤的才算；跌幅＝(開 − 收) ÷ 開。"
     "在該根開盤進場（進場滑價 5 點），安全網＝floor(進場價 × (1 − k × 現在 ATR%))，從開盤後下一分鐘起，"
     "第一次最低價 ≤ 安全網的那分鐘成交，成交價＝min(該分鐘開盤, 安全網) − 20 點；碰不到安全網就算到該根收盤再加 5 點。"
     "每口虧損 ÷ 進場價 × 現在指數 × 2 口 × 200 元 ÷ 200 萬。現在 ATR%＝資料最後一根已收盤 60 分 K 的 ATR14 ÷ 該根收盤；現在指數＝最後一分鐘收盤。",
     "6. 資料：1 分 K 到 2026-12-03 17:56。",
     "7. 執行次數：原版 1、① 6（k＝1.5／2／2.5 × 安全網滑價 5／20 點）、③ 2、④ 1、組合最多 2（含①時加滑價 20 點版）。試驗數照第一節算 7 組，組合沒跑也照算。",
     "8. ①的 (b) 只在原版全期合計 > 0 時有意義；原版 ≤ 0 時程式停下來回報，不判定。", "",
     "## 四、紀律", "",
     "- 看到結果後不改標準、不加候選。",
     "- 多重檢定試驗數 1,062 → 1,069。",
     "- Python＝推論。採用的版本要寫 MC 程式（pl_lint、PLEditor 編譯），由 Willy 跑 MC 報表逐筆核對；凍結新版本要 Willy 裁決。v0.0.11 照樣凍結、前瞻照跑。"]
crit = DOC / "L7_STOP_CRITERIA_20261204.md"
crit.write_bytes(("\n".join(L) + "\n").encode("utf-8"))
sha = hashlib.sha256(crit.read_bytes()).hexdigest()
LOCK.write_text(json.dumps(dict(criteria_file=crit.name, criteria_sha256=sha, engine_sha256=ENGINE_SHA,
                                locked_at=datetime.now().isoformat(timespec="seconds"), trials_before=1062, trials_after=1069,
                                stress_cap_pct=17.0, cost_keep=0.9, overshoot_keep=0.7, top5_keep=0.9, stress_slip=20.0,
                                ks=[1.5, 2.0, 2.5], tf_main=15, tf_contrast=30, time_bars=1, frozen_hashes=FROZEN_HASH),
                           ensure_ascii=False, indent=1), encoding="utf-8")
shutil.copyfile(__file__, str(__file__) + ".txt")
print("\n".join(L))
print(f"LOCK 完成：標準雜湊 {sha}")
