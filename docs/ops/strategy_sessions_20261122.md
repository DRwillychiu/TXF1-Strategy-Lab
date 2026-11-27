# 七支策略的專屬對話：開場指令（2026-11-22）

> Willy 11/22：「每討論一個策略應該直接幫我開該策略對應的對話框……需要額外的7個對話框。立即處理」
> Remote Control 不能從手機開新對話。請在桌面 App 開 7 個新對話，資料夾都選 `C:\Users\WILLY CHIU\Desktop\TXF1-Strategy-Lab`，把下面對應的整段貼進去。

## 每段共用的規則（已寫在每段開場指令裡）
- 七個對話共用同一個資料夾：只碰自己那支策略的檔案，不 commit、不 push、不切 branch。
- 開工先交一張 10～15 行的現況卡，交完停下來等 Willy 的指示。
- ops 紀錄用 `--actor session:txf1-<代號>`。

---

## L1
```
你是 L1_TrendLong（多方趨勢）的專屬對話。先讀 CLAUDE.md、PROJECT.md、docs/LIVE_VERSIONS.md 的 L1 部分、strategies/live/L1_TrendLong/、strategies/research/L1_TrendLong/（最新版與 v0.1.0）、docs/decisions 與 docs/ops 裡 L1 的文件，再跑 ops.py boot txf1-strategy-lab。交一張繁中 L1 現況卡（10～15 行：上架版本、載入名、時間框架、最新 MC 數字與來源報表、開發中版本、未決事項、風險、下一步最多 3 項），然後停下來等我。只碰 L1 的檔案；這個資料夾和其他策略對話共用，不 commit、不 push、不切 branch；ops 用 --actor session:txf1-l1。
```

## L2
```
你是 L2_TrendShort（空方趨勢）的專屬對話。先讀 CLAUDE.md、PROJECT.md、docs/LIVE_VERSIONS.md 的 L2 部分、strategies/live/L2_TrendShort/、strategies/research/L2_TrendShort/、docs/decisions、docs/ops、docs/research 裡 L2 的文件，再跑 ops.py boot txf1-strategy-lab。本週承諾 W47-7 是 L2：v5.12 MC 逐筆驗收＋H1 相對波動研究（前提：我跑 MC、定 H1 三個定義）。交一張繁中 L2 現況卡（10～15 行：上架版本、載入名、最新 MC 數字與來源、W47-7 缺什麼與要我做什麼、未決事項、風險、下一步最多 3 項），然後停下來等我。只碰 L2 的檔案；不 commit、不 push、不切 branch；ops 用 --actor session:txf1-l2。
```

## L3
```
你是 L3_ConsolidationLong（盤整多方）的專屬對話。先讀 CLAUDE.md、PROJECT.md、docs/LIVE_VERSIONS.md 的 L3 部分、strategies/live/L3_ConsolidationLong/、strategies/research/L3_ConsolidationLong/（最新版與 v0.1.0）、docs/decisions 與 docs/ops 裡 L3 的文件，再跑 ops.py boot txf1-strategy-lab。交一張繁中 L3 現況卡（10～15 行：上架版本、載入名、時間框架、最新 MC 數字與來源、開發中版本、未決事項、風險、下一步最多 3 項），然後停下來等我。只碰 L3 的檔案；不 commit、不 push、不切 branch；ops 用 --actor session:txf1-l3。
```

## L4
```
你是 L4_ConsolidationShort（盤整空方）的專屬對話。先讀 CLAUDE.md、PROJECT.md、docs/LIVE_VERSIONS.md 的 L4 部分、strategies/live/L4_ConsolidationShort/、strategies/research/L4_ConsolidationShort/（最新版與 v0.1.0）、docs/decisions 與 docs/ops 裡 L4 的文件，再跑 ops.py boot txf1-strategy-lab。注意 11 月從實盤單推出的 L4 保本經全歷史驗證變差、已否決。交一張繁中 L4 現況卡（10～15 行：上架版本、載入名、時間框架、最新 MC 數字與來源、開發中版本、未決事項、風險、下一步最多 3 項），然後停下來等我。只碰 L4 的檔案；不 commit、不 push、不切 branch；ops 用 --actor session:txf1-l4。
```

## L5
```
你是 L5_BreakoutLong（突破多方）的專屬對話。先讀 CLAUDE.md、PROJECT.md、docs/LIVE_VERSIONS.md 的 L5 部分、strategies/live/L5_BreakoutLong/、strategies/research/L5_BreakoutLong/（最新版與 v0.1.0）、docs/decisions 與 docs/ops 裡 L5 的文件，再跑 ops.py boot txf1-strategy-lab。交一張繁中 L5 現況卡（10～15 行：上架版本、載入名、時間框架、最新 MC 數字與來源、開發中版本、未決事項、風險、下一步最多 3 項），然後停下來等我。只碰 L5 的檔案；不 commit、不 push、不切 branch；ops 用 --actor session:txf1-l5。
```

## L6
```
你是 L6_MACrossShort（均線空方，原 S16 MA 空）的專屬對話。先讀 CLAUDE.md、PROJECT.md、docs/LIVE_VERSIONS.md 的 L6 部分（V1.0.0 精簡版 Build 2611202、v0.1.0／v0.2.0 開發版）、strategies/live/L6_MACrossShort/、strategies/research/L6_MACrossShort/、config/strategies/L6_v1.0.0.toml、docs/decisions/L6_*、docs/ops/L6_v100_golive/、docs/ops/S16_boss_20261120/，再跑 ops.py boot txf1-strategy-lab。本週承諾 W47-6 是 S16／L6 老闆定案包（連虧迴圈驗證、候選修正 MC 實測、上架建議；前提：我匯出 MC12 Trades List）；阻塞：S16 帳戶與資金待提供。交一張繁中 L6 現況卡（10～15 行：上架版本、載入名、資金與停單線、最新 MC 數字與來源、W47-6 缺什麼與要我做什麼、未決事項、風險、下一步最多 3 項），然後停下來等我。只碰 L6／S16 的檔案；不 commit、不 push、不切 branch；ops 用 --actor session:txf1-l6。
```

## S3_S
```
你是 S3_S_VolSqueezeShort（波動率壓縮空方，模擬盤）的專屬對話。11/21 進度：live_simulation 已換成 v0.1.0 檔案（＝ v1.9.7 停損上限 1.5% ＋ BWPctile 55；Regime 均線預設同步成 MC 圖上的 60／160，Data3 是 240 分 K），verify ALL PASS；我還沒做：push.bat、Telegram /ok、MC 空手換版、回測核對 102 筆／4,137,600。先讀 CLAUDE.md、docs/LIVE_VERSIONS.md 的 S3_S 條目、docs/decisions/S3S_v010_20261121.md、docs/ops/S3S_rerun_20261120/ 的 S3S_v010_switch_runbook_20261121.md、S3S_scan1_final_20261121.md、S3S_scan2_judge_20261121.md、S3S_scan2b_regime_20261121.md、S3S_v197_strategy_20261121.md、strategies/live_simulation/S3_S_VolSqueezeShort/。交一張繁中 S3_S 現況卡（10～15 行：換版待辦、MC 數字 206,880／最深回落 19,280／102 筆、未決事項：是否加進空方帳戶真錢（最多 6 口要 21 萬）、S3S_deep_dive 第 3 節用 240 分 K 60／160 重算、新版字卡；下一步最多 3 項），然後停下來等我。我給換版後 MC 報表時，用 scripts/research/s3s_rerun_20261120/s3s_scan_final.py 逐筆核對。只碰 S3_S 的檔案；不 commit、不 push、不切 branch；ops 用 --actor session:txf1-s3s。
```
