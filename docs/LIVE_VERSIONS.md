# 現行版本總表 —— 單一真相來源

**最後校對：2026-11-19**（§1 五支換成 2027 假日表版：五支 V1.1.0（第二次上架測試）；舊上架檔在 `strategies/research/archive/live_until_20261119/`）；前一次 2026-10-31 21:00（§1 改為 10/5 換版後的實際上架版；四支新版複製進 `strategies/live/`，舊上架檔移到 `strategies/research/archive/live_until_20261005/`）；前一次 2026-10-04 11:30**（§1.1 改為 10/5 五支換版）；前一次 **2026-10-03 17:13**（L2 v5.10 定案）；前一次 **2026-10-02 23:10**（L4 v14.9 研究版；L4 T8 ＝ SL 0.8＋分批 20 驗證完成，10/5 上架；L5 v19.18 定案 10/5 上架；L5 v19.19 研究版；L3 v18.2 驗證完成；前一次 2026-10-02 20:20）
**校對方式：直接讀每一支 `.pla` 的 `Version:` 與 `MC Load Name` 標頭，非引用二手文件。**

> **這份檔案存在的理由**：在 2026-09-06 之前，要知道「L1 現在是哪一版」
> 唯一的方法是打開 `.pla` 讀標頭。`REPO_STRUCTURE.md` 不記版本號，
> 而各處文件的說法會過期。**這裡是唯一該被引用的地方。**
>
> **改動 `strategies/live/` 或新增 research 版本時，必須同步更新本檔。**（完整清單見 `CLAUDE.md` 的 project_rules「文件同步」）

---

## 1. LIVE —— 正在上架的五支（L6 2026-11-20 加入；L5 2026-11-26 降為模擬）

**路徑一律 `strategies/live/<名稱>/<名稱>.pla`，檔名不帶版號（一支就是一支）。**

| 策略 | 版本 | MC Load Name | 時間框架 | IOG | 行數 |
|---|---|---|---|---|---|
| **L1_TrendLong** | **V1.1.0**（2026-11-19 起；＝ V3.8 ＋ 2027 假日表） | `WILLY_ATR_LONG_60M` | Data1 45M / Data2 Daily / Data3 Weekly | **true** | 478 |
| **L2_TrendShort** | **V1.1.0**（2026-11-19 起；＝ v5.12 ＋ 2027 假日表） | `Trendbearish_V1` | 60M 單一資料流 | false | 689 |
| **L3_ConsolidationLong** | **V1.2.0**（2026-12-03 起；＝ V1.1.0 ＋ 浮盈 70% 後反轉三根 K 出場） | `STRATEGY_WILLY_LONG_C` | Data1 15M / Data2 60M / Data3 Daily | false | 382 |
| **L4_ConsolidationShort** | **V1.1.0**（2026-11-19 起；＝ v14.10 ＋ 2027 假日表） | `STRATEGY_WILLY_SHORT_CTEST2` | Data1 15M / Data2 60M / Data3 Daily | **false（明示）** | 437 |
| **L6_MACrossShort** | **v1.0.0**（2026-11-20 起；精簡版，Build 2611202；邏輯＝S16 v1.28.1 B） | `L6_MACrossShort_v1.0.0` | 5M 單一資料流（日＋夜盤） | false | 1680 |

> **2026-11-26 L5 降為模擬**（Willy「L5 先降成模擬」「L5確認直接丟回去模擬策略庫」；`docs/decisions/l5_demote_20261126.md`，ev_20261126224258_3a65）：`strategies/live_simulation/L5_BreakoutLong/L5_BreakoutLong.pla` ＝ 原上架檔 ＝ 研究版 `strategies/research/L5_BreakoutLong/L5_v1.1.0/` 原檔（逐位元組相同）；原上架資料夾備份在 `strategies/research/archive/live_until_20261126/L5_BreakoutLong/`；參數檔 `config/strategies/L5_v1.1.0.toml` 改指模擬檔。實盤機 MC 關 L5 自動交易由 Willy 操作。

- **L3 V1.2.0 上架（2026-12-03，實戰期內改邏輯）**（Willy 12/3「必須要立即上線今天優化的內容」「現在給我定案版本」）：＝ V1.1.0 ＋ 出場 `CL_ArmRev`（持倉最高價浮盈 ≥ 停利距離 70% 後，15 分 K 三根反轉 → 下一根開盤市價全出），`ArmRev_On`=false 即回到 V1.1.0。Python 全歷史回測未過寫死的六條門檻（淨利 −16%、回撤 −612,000 → −566,400，`docs/ops/l3_exit_20261203/L3_ARMREV_report_20261203.md`）；MC 報表尚未跑（待 Willy）。檔案 `strategies/research/L3_ConsolidationLong/L3_v1.2.0/`；舊上架檔 `strategies/research/archive/live_until_20261203/L3_ConsolidationLong/`（回退用）；Python 移植與 `config/strategies/L3_v1.1.0.toml` 仍是 V1.1.0。決定：`docs/decisions/l3_v120_20261203.md`
- L1 版本（2026-11-19 更正）：Willy 11/19 確認實盤是 V3.8，2026-11-19 換成 V1.1.0，`strategies/live/L1_TrendLong/` 已是 V1.1.0 原檔（原寫：L1 版本待確認，上架資料夾是 V3.1 檔）
- 10/5 換版的四支：`strategies/live/` 已換成新版；舊上架檔（L2 v5.3、L3 v18.2、L4 v14.6、L5 v19.9）在 `strategies/research/archive/live_until_20261005/`，回退用。

- **2027 假日表換版（2026-11-19）**：Willy 在 MC 換完五支（五支 V1.1.0（第二次上架測試）；交易邏輯 ＝ L1 V3.8、L2 v5.12、L3 v18.4、L4 v14.10、L5 v19.20，只加 2027 假日 11 筆、`Registry_Valid_Until` 1271231）。`strategies/live/` 換成這五個研究版原檔；舊上架檔在 `strategies/research/archive/live_until_20261119/`，回退用。決定：`docs/decisions/registry_2027_20261119.md`

- **L6_MACrossShort_v1.0.0 上架**（Willy 11/20「L6 放上架」）：`strategies/live/L6_MACrossShort/L6_MACrossShort.pla` ＝ 研究版原檔；MC 報表 145 筆和 Python 逐筆一致（`docs/ops/L6_v100_golive/L6_mc_check_20261120.md`）
  - 邏輯：S16 v1.28.1 候選 B，Build_ID 2611193。
  - 檔案：`strategies/research/L6_MACrossShort/L6_v1.0.0/`
  - 參數檔：`config/strategies/L6_v1.0.0.toml`
  - 換版步驟：`docs/ops/L6_v100_golive/L6_switch_runbook_20261119.md`
  - 決定：`docs/decisions/L6_v100_20261119.md`
- **11/20 換版：V1.0.0 改用精簡版（＝開發版 v0.2.0，Build 2611202）**（Willy「把v0.2.0 改成V1.0.0上正式機，做上架換版」）：只留定案參數與程式碼、含 2027-09-16 結算日遞延表；MC 報表 145 筆和第一版逐筆相同。第一版（b2611193，未上正式機）移到 `strategies/research/archive/live_until_20261120/`。決定：`docs/decisions/L6_v100_clean_20261120.md`
- **L6_MACrossShort_v0.1.0（開發版，未上架）**：＝ v1.0.0＋結算日遞延表（2027-09-15 中秋休市 → 結算順延 2027-09-16 平倉），Build 2611201；檔案 `strategies/research/L6_MACrossShort/L6_v0.1.0/`、產生器 `scripts/research/s16_streak_20261118/build_l6_v010.py`、考題 `tests/test_l6_v010_settle.py`；等 Willy 審查，實戰期（到 2027-01-05）後才換版
- **L6_MACrossShort_v0.2.0（開發版，未上架）**：＝ v0.1.0 只保留定案參數與程式碼（Willy 11/20），刪 32 個關閉／固定模式 input，Build 2611202；檔案 `strategies/research/L6_MACrossShort/L6_v0.2.0/`、考題 `tests/test_l6_v020_clean.py`；MC 報表 145 筆與 v1.0.0 逐筆相同（`docs/ops/L6_v100_golive/L6_v020_mc_check_20261120.md`）
- **L1–L5 V0.1.0（開發版，未上架，2026-11-20）**：＝ 各自 V1.1.0 ＋ 和 L6 v0.1.0 相同的兩行結算日遞延表（2027-09-16 擋進場、12:30 平倉；2027 年以前交易不變）。資料夾 `L1_v0.1.0`、`L2_v0.1.0`、`L3_v0.1.0`、`L4_v0.1.0`、`L5_v0.1.0`（`strategies/research/<策略>/` 下）；產生器 `scripts/research/settle_table_20261120/build_v010_l1_l5.py`；考題 `tests/test_settle_table_l1_l5.py`；決定 `docs/decisions/settle_table_20261120.md`；換版步驟 `docs/ops/settle_table_switch_20261120.md`。上架時才給 V1.x.y 編號
- **S3_S_VolSqueezeShort v0.1.0（live_simulation 2026-11-21 → 2026-12-04，已換成 v0.2.1）**（Willy 11/21「換，給換版文件」）：`strategies/live_simulation/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort.pla` ＝ 研究版 `strategies/research/S03_VolSqueezeShort/S3_S_v0.1.0/` 原檔；＝ v1.9.7 SLcap（在場停損套 1.5% 上限）＋ `BWPctile` 40 → 55；`Regime_FastMA`／`SlowMA` 預設同步成 MC 圖上的 60／160。載入名 `STRATEGY_GEN_S3_VolSqueezeShort` 不變。MC 102 筆／4,137,600（大台口徑）。舊版 v1.9.6-OPT-PROD 在 `strategies/research/archive/live_sim_until_20261121/`。中間研究版 `strategies/research/S03_VolSqueezeShort/S3_S_v1.9.7_SLcap/`（只加停損上限、`BWPctile` 40；MC 86 筆／3,338,400，`docs/ops/S3S_rerun_20261120/S3S_v197_mc_judge_20261121.md`）。決定 `docs/decisions/S3S_v010_20261121.md`、換版步驟 `docs/ops/S3S_rerun_20261120/S3S_v010_switch_runbook_20261121.md`。不是真錢上架：加進空方帳戶另外決定。12/4 換下後備份在 `strategies/research/archive/live_sim_until_20261204/S3_S_VolSqueezeShort/`
- **S3_S_VolSqueezeShort v0.2.0（研究，精簡定案候選，2026-11-23；11/26 由 V1.0.0 改名）**（Willy 11/26「沒經過真錢的定案版叫 V0.x.x」，ev_20261126175143_d420）：`strategies/research/S03_VolSqueezeShort/S3_S_v0.2.0/S3_S_VolSqueezeShort_v0.2.0.pla`；邏輯＝ v0.1.0，只留定案參數；載入名沿用模擬盤 `STRATEGY_GEN_S3_VolSqueezeShort`。12/4 起改由 v0.2.1 送 MC（見下一條），v0.2.0 不再單獨跑。
- **S3_S_VolSqueezeShort v0.2.1（live_simulation，模擬盤，2026-12-04 起）**（Willy 12/4「換，給換版文件」）：＝ v0.2.0 ＋ L1–L6 已上的同一份 2027 行事曆（`Holiday_Tail[64]`–`[74]` 11 筆、`Registry_Valid_Until` 1270101 → 1271231、2027-09-15 → 09-16 結算順延兩行；2027 年以前交易不變）。`strategies/research/S03_VolSqueezeShort/S3_S_v0.2.1/S3_S_VolSqueezeShort_v0.2.1.pla`；產生器與檢查 `scripts/research/s3s_rerun_20261120/s3s_v021_build.py`、`s3s_v021_check.py`。MC 已驗證（Willy 12/4 報表，到 2026-11-20 為止 102 筆／4,137,600 逐筆相同，`docs/ops/S3S_rerun_20261120/S3S_v021_mc_check_20261204.md`）。`strategies/live_simulation/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort.pla` ＝ 這份原檔。決定 `docs/decisions/S3S_v021_20261204.md`；換版步驟 `docs/ops/S3S_rerun_20261120/S3S_v021_switch_runbook_20261204.md`（MC 上由 Willy 在圖上與帳戶都空手時換）；驗證步驟 `docs/ops/S3S_rerun_20261120/S3S_v021_runbook_20261204.md`。不是真錢上架。

**⚠ L1 的 MC Load Name 寫 `60M`，實際壓縮是 45M。**
標頭已註明：名稱保留是為了 live 連續性，改名會斷掉既有訊號。**不要「順手修正」。**

**⚠ L1 是五支裡唯一 `IntrabarOrderGeneration = true`。**
且 P7 停利保護區塊沒有 `BarStatus(1) = 2` 護欄 —— 它逐 tick 執行，
那裡的 `Close` 是當下成交價，不是 K 棒收盤價。
**任何離線重放 L1 都必須做到 tick 級；bar 級不夠。**

**L3 已於 2026-09-30 15:00 夜盤起由 v15.0 換成 v18.2（Willy 10/1 08:58 確認），10/5 再換成 v18.4（交易相同）。回退版 ＝ v18.2（`strategies/research/archive/live_until_20261005/`）。**

### 1.1 換版紀錄與排定換版

| 策略 | 舊版 | 新版 | 檔案 | MC Load Name | 基準報表 | 狀態 | 回退 |
|---|---|---|---|---|---|---|---|
| **L3_ConsolidationLong** | v15.0 | **v18.2**（`L3_v18.2`） | `strategies/research/L3_ConsolidationLong/L3_v18.2/L3_ConsolidationLong_v18.2.pla` | `STRATEGY_WILLY_LONG_C` | `L3_182`（MC，全預設值，522 筆，2017-06-07 ～ 2026-09-24） | **已上線**（9/30 15:00 夜盤起） | v15.0（`research/L3_v15.0`，程式與舊上架檔相同） |
| **L1_TrendLong** | V3.2 | **V3.8**（`L1_v3.8`） | `strategies/research/L1_TrendLong/L1_v3.8/L1_TrendLong_v3.8.pla` | `WILLY_ATR_LONG_60M`（空手時才用此名編譯） | V3.7 G4（461 筆／4,634,400，細部資料關） | **10/5 不換**：A4 三次都是 5,522,000／455 ≠ G4（10/4 17:44），維持 V3.2；待同圖 V3.6 結果判別環境或程式 | V3.2（`research/L1_v3.2`） |
| **L2_TrendShort** | v5.3 | **v5.11**（`L2_v5.11`） | `strategies/research/L2_TrendShort/L2_v5.11/L2_TrendShort_v5.11.pla` | `Trendbearish_V1` | v5.10（96 筆／3,398,000）；組合報表 96／96 相同 | **10/5 換版** | v5.3（`strategies/research/archive/live_until_20261005/L2_TrendShort_v5.3.pla`） |
| **L3_ConsolidationLong** | v18.2 | **v18.4**（`L3_v18.4`） | `strategies/research/L3_ConsolidationLong/L3_v18.4/L3_ConsolidationLong_v18.4.pla` | `STRATEGY_WILLY_LONG_C` | L3_182（522 筆／3,352,800）；組合報表 469／469 相同 | **10/5 換版**（交易與 v18.2 相同） | v18.2（`research/L3_v18.2`） |
| **L4_ConsolidationShort** | v14.6 | **v14.10**（`L4_v14.10`，預設 ＝ T8） | `strategies/research/L4_ConsolidationShort/L4_v14.10/L4_ConsolidationShort_v14.10.pla` | `STRATEGY_WILLY_SHORT_CTEST2` | T8（135 列／694,200）；組合報表 135／135 相同 | **10/5 換版**；策略屬性 2 口 | v14.6（`strategies/research/archive/live_until_20261005/L4_ConsolidationShort_v14.6.pla`） |
| **L5_BreakoutLong** | v19.9 | **v19.20**（`L5_v19.20`，`State_Start_Date` 1261005） | `strategies/research/L5_BreakoutLong/L5_v19.20/L5_BreakoutLong_v19.20.pla` | `STRATEGY_WILLY_LONG_BREAKOUT_C` | 研究圖 310 列／2,275,400；以實盤機別名報表為準；組合報表 ＝ 桌機 v19.18 ＋ 10 筆 | **10/5 換版** | v19.9（`strategies/research/archive/live_until_20261005/L5_BreakoutLong_v19.9.pla`） |

- 決定：Willy 2026-09-29 15:56。v18.2 ＝ v18.1 程式，只改 3 個預設值：`Stop_Day_Pct` 30、`Target_Room_Pct` 90、`SL_Pct` 0.7。G1 PASS；設定比對（G2）22/22 PASS。
- **切換前不得用 `STRATEGY_WILLY_LONG_C` 編譯或匯入 v18.2**：會立刻蓋掉正在跑的 v15.0。空跑用別名 `STRATEGY_WILLY_LONG_C_V182`。
- 切換完成後：§1 L3 列改為 v18.2，v15.0 移到 §3 標「前上架版（回退用）」，本節刪除這一列。
- 依據：`docs/decisions/L3_deploy_v18_20260928.md`；上線前驗證：`docs/ops/L3_v18.2_verification_20260929.md`；空跑與閘門：`docs/ops/L3_dryrun_0929_gate_0930.md`

### 1.1a 排定換版：2027 假日登錄表（五支，Willy 2026-11-19）

| 策略 | 現行（MC） | 換成 | 檔案 | MC Load Name | 狀態 |
|---|---|---|---|---|---|
| **L1_TrendLong** | V3.8 | **V1.1.0**（`L1_v1.1.0`） | `strategies/research/L1_TrendLong/L1_v1.1.0/L1_TrendLong_v1.1.0.pla` | `WILLY_ATR_LONG_60M` | **已換版 2026-11-19** |
| **L2_TrendShort** | v5.12（上架機原碼） | **V1.1.0**（`L2_v1.1.0`；回升保本改關 `Reb_On` 0，圖上輸入值也要改） | `strategies/research/L2_TrendShort/L2_v1.1.0/L2_TrendShort_v1.1.0.pla` | `Trendbearish_V1` | **已換版 2026-11-19** |
| **L3_ConsolidationLong** | v18.4 | **V1.1.0**（`L3_v1.1.0`） | `strategies/research/L3_ConsolidationLong/L3_v1.1.0/L3_ConsolidationLong_v1.1.0.pla` | `STRATEGY_WILLY_LONG_C` | **已換版 2026-11-19** |
| **L4_ConsolidationShort** | v14.10 | **V1.1.0**（`L4_v1.1.0`） | `strategies/research/L4_ConsolidationShort/L4_v1.1.0/L4_ConsolidationShort_v1.1.0.pla` | `STRATEGY_WILLY_SHORT_CTEST2` | **已換版 2026-11-19** |
| **L5_BreakoutLong** | v19.20 | **V1.1.0**（`L5_v1.1.0`） | `strategies/research/L5_BreakoutLong/L5_v1.1.0/L5_BreakoutLong_v1.1.0.pla` | `STRATEGY_WILLY_LONG_BREAKOUT_C` | **已換版 2026-11-19** |

- **截止：2027-01-04（一）08:45 開盤前**。不換：五支從 2027 年第一個開盤起擋進場、持倉強制平倉；2026-12-02 起圖上紅字
- 只改假日表（`Holiday_Tail[64]`–`[74]` 11 筆）與 `Registry_Valid_Until` 1270101 → 1271231；2027-02-02 以前的交易不變
- 資料來源：期交所 116 年行事曆（`2027Calendar.pdf`，台期交字第1150003597號）；決定：`docs/decisions/registry_2027_20261119.md`；換法與 MC 檢查單：`docs/ops/registry_2027_switch_20261119.md`
- MC 換完後：`python scripts/research/registry_2027_20261119/switch_live_registry_2027.py --date <換版日>`（先空跑再 `--apply`），會把本節狀態改成已換版、更新 §1

### 1.2 v18 設計摘要（現行 L3，`L3_v18.2` 預設值）

- 停損 ＝ 前一日振幅 % × `Stop_Day_Pct`（30）%，下限 60 點（`Stop_Min_Pts`），上限為進場價的 0.7%（`SL_Pct`）
- 停利 ＝ 進場價 ＋（箱頂 − 進場價）× `Target_Room_Pct`（90）%
- 只在夜盤進場（成交在 15:30–05:00 的 K 棒），部位可以留到日盤
- 資料：Data1 15M／Data2 60M／Data3 日線，**不需要週線**
- 程式裡沒有 R1（連虧暫停、停用線），停用線 1,500 點由人工盯；`Manual_Kill_Switch`：v18.2 只平倉、不擋進場，現行 v18.4 平倉並擋進場（10/31 更正）
- 待實測：回測的「前一日振幅」實際取的是「最近收完那根日 K 的前一根」（178/178 筆），實盤是否相同，9/29 夜盤用 `L3_DataProbe` 量測（驗證報告 B8）

---

## 2. RESEARCH —— 每支的最新研究版

**路徑一律 `strategies/research/<策略>/<策略代號>_v<版號>/`，版號帶小數點。**
**MC Load Name 一律帶 `_RESEARCH` 後綴，與 live 不同名 —— 匯入 MC12 不會蓋掉正式訊號。**（現有例外見 §4.1）

| 策略 | 最新研究版 | 相對 live | 錨點結果 | 狀態 |
|---|---|---|---|---|
| **L1** | `L1_v3.2` | **有行為變化** | 通過 | ⭐ 唯一改行為的一支，見 §2.1 |
| **L1** | `L1_v3.3` | 上架 V3.1 ＋ `Min_Gap_Hrs`（預設 0 ＝ V3.1） | 未記錄 | 研究版（2026-09-28 commit）；L1 驗收規則草案待鎖定（L5 已於 9/29 鎖定） |
| **L1** | `L1_v3.4` | 上架 V3.2（ReEntry_On 預設改 1 ＝ 實盤）＋ #24 `DTrend_Gate`（日線 MA20 > MA60 才進場，0 關）、#25／#26 均線長度、#27 `Loss_Pause_N`（連虧 N 筆後跳過訊號，0 關）、#28 `Loss_Pause_K`、#29 `SL_Max_Pts`（停損點數上限，0 關）、#30 `Day_Loss_Stop_N`（同一交易日連虧 N 筆停到下一交易日，0 關）；載入名 `WILLY_ATR_LONG_45M_V34_RESEARCH`（研究） | 回歸通過（Q1 全 0 ＝ 4,908,000／537／−952,400）；F1（#30 2）淘汰；F2 不上，待 M 批（細部資料 1 分鐘）定案 | Q4 L1 候選測試 |
| **L1** | `L1_v3.5` | v3.4 ＋ #31 `DTrend_Slope_N`（0 關 ＝ v3.4；N > 0 且 #24 ＝ 1：日線慢均線比 N 天前上升時閘門也打開，只在「快 < 慢 且 慢線下彎」才擋）；載入名 `WILLY_ATR_LONG_45M_V35_RESEARCH`（研究） | 回歸待做（預設 ＝ L1_0 4,908,000／537／−952,400；#24 1、#31 0 ＝ M4 4,523,600／418／−691,200） | Q4 L1 日線閘門改良（G 批） |
| **L1** | `L1_v3.6` | v3.5 ＋ #32 `Guard_Persist`（0 關；1 ＝ 持倉時每次計算重送 SetStopLoss，修 IOG 下引擎停損被取消）；載入名 `WILLY_ATR_LONG_45M_V36_RESEARCH`（研究） | 回歸通過（P0 ＝ L1_0 逐筆）；10/3 定案上線組合 ＝ #32 1、其餘新開關 0（P1 4,514,400／547）；正式版待實盤名稱確認 | Q4 L1 進場那根停損保護 |
| **L1** | `L1_v3.7` | 上線候選：v3.6 程式，預設 #24 1、#27 3、#29 450、#31 4、#32 1（其餘 ＝ V3.2）；標頭載入名 `WILLY_ATR_LONG_60M`（待實盤確認） | 預設值回測必須 ＝ 4,634,400／461（待跑） | Q4 L1 定案（10/3） |
| **L1** | `L1_v3.8` | **L1 上架最終版**（10/3 17:40）：V3.7 行為不變（逐筆應相同）；註解精簡與更正；Kill 開關也擋新進場（預設 False，回測不變）；強制平倉的那根清掉二次進場武裝（規格 §2.3；V3.7 的 7 筆二次進場都不受影響）；年度 MDD 標籤重用、到期警示只建一次；只在收盤用到的計算移到收盤區塊；載入名 `WILLY_ATR_LONG_60M`（上架名，回測先用別名） | 待 MC 回歸：預設值 ＝ 4,634,400／461（＝ V3.7 G4 逐筆）；G1 PASS；委託名稱 12／12；去註解後與 V3.7 只差上述程式行 | 待 Willy 裁示：獲利出場後仍武裝（規格 §2.3 不武裝；歷史 3 筆 ＋8,780）、暫停會被二次進場訊號用掉；上架實測：C1 週線讀 [0]、H1 雙停損單 |
| **L2** | `L2_v5.4` | 純標籤 | 24/24 相同，逐筆 8 欄僅 `entry_sig` 變 20 筆 | 未 promote |
| **L2** | `L2_v5.5` | 上架 5.3 ＋ #23 `Wk_Entry_Filter`（1 ＝ 上架：進場要週線收在 13 週均線下；0 ＝ 不看）、#24 `Wk_Exit_On`（1 ＝ 上架：週五 12:45 週線出場；0 ＝ 關）；載入名 `Trendbearish_V55_RESEARCH`（歸因用） | 回歸待做（預設 ＝ 2,882,400／78） | Q4 L2 歸因（A 批） |
| **L2** | `L2_v5.6` | v5.5 ＋ #25 `SL_Max_Pts`（停損點數上限：引擎停損、初始停損、移動停損都套）、#26 `Bear_Pause_N`（連虧 N 筆後停止進場直到週線濾網關閉）、#27 `Bear_Pause_Bars`（0 ＝ 只等週線關閉；> 0 ＝ 也可滿根數解除）、#28 `Hard_Stop_On`（盤中硬停損 ＝ 進場價＋#25，日夜盤都掛）；全部預設 0 ＝ 上架 5.3；載入名 `Trendbearish_V56_RESEARCH`（研究） | 回歸通過（10/3 14:08，逐筆 ＝ L2_540）；MC #26 2、#27 0：2,112,400／40 筆、最大策略虧損 −334,000、平倉 MDD −7,400（微台）；#25 450／#28 1 驗證報表待補 | Q4 L2 降風險（Willy 10/3 13:11）；10/5 上線候選待核准 |
| **L2** | `L2_v5.7` | 題目 ①：v5.6 ＋ #29 `SP_Pct`（停利啟動門檻改進場價 %；0 ＝ 沿用 `stopProfitPoints_Shrt` 250 點）；預設 #25 450、#26 2、#27 0、#28 1、#29 0；載入名 `Trendbearish_V57_RESEARCH`（研究） | 待 MC：全預設 ＝ v5.6 #26 2 報表（2,112,400／40／−334,000）；#29 0～2.0 掃描 | Q4 L2 題目 ①（Willy 10/3 14:46：一次只做一題） |
| **L2** | `L2_v5.8` | 方案 B：v5.7 ＋ #30 `Pause_Mode`（0 ＝ 停到週線濾網關閉；1 ＝ 連虧 #26 筆後只跳過下 #31 `Skip_K` 筆）；#29 預設改 0.75；載入名 `Trendbearish_V58_RESEARCH`（研究） | 待 MC：全預設 ＝ v5.7 #29 0.75 報表（1,958,800／45／−334,000）；#30 1 掃 #26 1～3 × #31 1～2 | Q4 L2 方案 B（Willy 10/3 15:30） |
| **L2** | `L2_v5.9` | 題目 ②：v5.8 方案 B（預設 Pause_Mode 1、Bear_Pause_N 3、Skip_K 1、SP_Pct 0.75）＋ 週均線之上的暴跌路徑（#32～#41 `Crash_*`，Crash_On 0 ＝ 方案 B）；載入名 `Trendbearish_V59_RESEARCH`（研究） | MC：全預設 ＝ 方案 B（85／85 逐筆）；Crash_On 1 ＝ 3,398,000／96／−630,000；9 參數單項掃描完成，組合未通過近兩年 MDD 驗收 | 由 v5.10 承接（同程式，改預設 Crash_On 1） |
| **L2** | `L2_v5.10` | **L2 定案版**（Willy 10/3 17:11）：v5.9 程式不變，只改預設 #32 `Crash_On` 0 → 1；其餘預設同 v5.9；載入名 `Trendbearish_V510_RESEARCH`（研究）；上架時改用 `Trendbearish_V1` | **回歸通過（10/3 17:17）**：預設值 MC ＝ 3,398,000／96／−630,000，與 v5.9 Crash_On 1 逐筆相同（96／96）；G2 設定比對 41／41；G1 PASS；委託名稱 17／17；去註解後與 v5.9 只差 1 行 | **L2 10/5 上架版**（非 WFA 五件套 1～4 件通過，第 5 件待跑） |
| **L2** | `L2_v5.11` | **L2 上架最終版**（10/3 18:02）：v5.10 行為不變（逐筆應相同）；註解精簡與更正；Kill 開關也擋新進場、且不消耗跳過次數（預設 False，回測不變）；`Crash_Time_Bars` 0 ＝ 關閉時間出場；刪除多餘的暴跌條件；載入名 `Trendbearish_V1`（上架名，回測先用別名） | 待 MC 回歸：預設值 ＝ 3,398,000／96／−630,000（＝ v5.10 逐筆）；G1 PASS；委託名稱 17／17；begin／end 56／56；去註解後與 v5.10 只差 6 行 | 上架實測：同價停損單是否重複成交（F3）；實盤滑價設定 ＝ 回測（F2） |
| **L2** | `L2_v5.12` | **研究版（11/16 重寫）**：v5.11 ＋ 三項極端日出場，各是獨立的單、每根都掛、空頭與急跌單都適用：① 用 K 棒最低點算的最高獲利 ≥ 2,500 點後保留 70%（TS_SPTier）；② 跌停先走：前一個 13:45 收盤 × 90.2% 掛買限價（TS_LimitDn）；③ 當天跌破 −8% 後回升到那條線保本出場（TS_Rebound，預設關：Willy 11/16 13:34）。不含當天不進場、不含盤中觸價取最緊。三項全關 ＝ v5.11 逐筆相同。載入名 `Trendbearish_V1_RESEARCH`；MC 跑單 `strategies/research/L2_TrendShort/L2_v5.12/MC_run_sheet_20261116.md`；11/6 五項草稿在 `strategies/research/archive/L2_v5.12_draft_20261106/` |
| **L3** | `L3_v18.2` | v18 設計（§1.2）；＝ v18.1 程式＋3 個預設值（30／90／0.7） | 設定比對 22/22（對 `L3_182`）；G1 PASS | **＝ 現行 live**（9/30 15:00 起；`strategies/live` 已同步） |
| **L3** | `L3_v18.4` | **L3 上架最終版**（10/3 18:14）：v18.2 行為不變（逐筆應相同）；Kill 開關擋進場並排在單一強制出場鏈第一；強制出場那根不再送其他出場單（避免同根兩張市價賣單）；引擎停損與出場停損加 450 點上限（新 input `SL_Max_Pts`，0.7% 在 64,286 以下先生效）；`Night_Only` 也擋 05:00 訊號；註解精簡更正；載入名 `STRATEGY_WILLY_LONG_C`（上架名，回測先用別名） | 待 MC 回歸：預設值 ＝ 522 筆／3,352,800／−631,200（＝ L3_182 逐筆，含出場名稱）；G2 參數 23（多 SL_Max_Pts）；G1 PASS；委託名稱 8／8；begin／end 27／27 | 上架實測：Data2／Data3 即時讀值（F8）、9/30 閘門 #4、#12 結果補登 |
| **L3** | `L3_v18.1` | v18.0 精簡版（不讀週線）＋停損上限輸入 `SL_Pct`，預設 0 ＝ 關 | 2019-01-10 起 450/450 筆與 v18.0 相同 | 研究版，由 v18.2 取代 |
| **L3** | `L3_v18.3` | v18.2 ＋ `Loser_Flat_On`：05:00 前平掉虧損多單，預設關 | 開關關：522/522 筆 ＝ v18.2 | **否決 2026-09-29 16:35**：開關開，樣本內淨利 −34.7%（超過 15% 上限）；樣本內回撤 −26,360 → −49,640（微台）；被平掉的 107 筆照抱合計 +180，平掉後 −62,180；只有 2026 年變好 |
| **L3** | `L3_v19.4` | v19.3 ＋ `Day_Pat_Mode` 2；預設 ＝ v15.0 行為 | 沒有 MC 結論的紀錄 | 研究版，未上架（v19 線見 §3） |
| **L4** | `L4_v14.7` | 純標籤 | 3,735 列 4 處差異（3 筆改標 + 策略名） | 未 promote |
| **L5** | `L5_v19.9_R1` | 純 log | 3,965 列 **0 差異**（2026-08-26 MC12 實跑） | 未 promote |
| **L5** | `L5_v19.10` | 上架 v19.9 ＋ `Min_Gap_Hrs`（預設 0 ＝ v19.9） | 未記錄 | 研究版（2026-09-28 commit），未再使用（9/30 改走 v19.11 線） |
| **L5** | `L5_v19.11` | 上架 v19.9 ＋ 開關 A（停損跟前一日振幅）／B（只做夜盤）／C1（第一停利模式）／C2（時間到改移動停利），全部預設關閉；載入名 `..._V1911_RESEARCH` | 第 0～3 批已判定；C1-1 70 未過連虧門檻，但 Willy 13:50 決定改為 L5 研究基準（例外決定）；實盤仍是 v19.9，換版時間待確認；同圖 v19.9 回歸待補 | 研究版（2026-09-30）；L5 驗收規則已鎖定（9/29 23:02） |
| **L5** | `L5_v19.12` | v19.11 ＋ 每個出場單名稱唯一（BL_SP1／SP2T／SP2、BL_BE2T／BE2），交易邏輯不變；載入名 `..._V1912_RESEARCH` | 回歸通過：TP 1／70 和 C1-1_70 共 317 筆逐筆相同（只差 7 筆出場名稱） | 研究版（2026-09-30 14:30）；修 MC「order name already used」錯誤 |
| **L5** | `L5_v19.13` | v19.12 程式不變，只改預設值：`TP_Mode` 1、`TP_Room_Pct` 70、`SP_Trigger_Pts` 100、`SP_Retain_Pct` 90；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C_V1913`（回測／空跑），換版時改用上架名 | 參考：v19.12 同參數報表 331 筆、MC 淨利 1,594,000；待預設值回歸 | 已由 v19.15 取代（2026-09-30 23:22） |
| **L5** | `L5_v19.14` | v19.13 ＋ `RR_Mode` 進場盈虧比門檻（0 ＝ v19.13；1 ＝ 半箱 ÷ 實際初始停損（含開關 A 的日振幅停損）；2 ＝ 半箱 ÷ 前一日振幅；3 ＝ 半箱 ÷ 前一週振幅），逐腳判斷；載入名 `..._V1914_RESEARCH` | 回歸通過：預設值和 v19.13 共 331 筆逐筆相同 | 研究版（2026-09-30 16:30 版） |
| **L5** | `L5_v19.15` | v19.14 程式不變，預設值改為 `RR_Mode` 1、`Min_RR_Bull` 1.5、`SL_Pct` 0（拿掉 1% 上限），其餘同 v19.13；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C_V1915`（回測／空跑） | 回歸通過（2026-10-01）：預設值 310 筆、MC 淨利 2,275,400，和 v19.14 同參數逐筆相同 | 已由 v19.17＋450／0.4 取代（2026-10-01 21:15） |
| **L5** | `L5_v19.16` | v19.15 ＋ 開關 E #33 `Min_RR_Mid`（中線腿獨立盈虧比門檻；0 ＝ 關，同 v19.15；99 ＝ 中線腿關閉）；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C_V1916`（僅研究） | 待回歸：#33＝0 要和 v19.15 同為 310 筆、2,275,400 | 研究版（2026-10-01），批次 E 用 |
| **L5** | `L5_v19.17` | v19.16 ＋ 防大虧開關（全部預設關）：#35 `LM_Mode` 損失記憶（1 兩腿／2 只擋中線）、#36 `LM_Trig_Pts` 450、#37 `LM_Alpha` 0.5、#38 `No_Fri_Night_Entry` 週五夜盤不新進場、#39 `Def_DD_Pts` 回落防守、#40 `Def_Manual_Reset`、#41 `State_Start_Date`；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C_V1917`（僅研究） | 回歸通過（2026-10-01 16:10）：預設值 310 筆、MC 淨利 2,275,400、最大策略虧損 −1,038,000，和 v19.15 逐筆相同 | 由 v19.18 承接（同程式，改預設值） |
| **L5** | `L5_v19.18` | v19.17 程式不變，只改預設值：`LM_Mode` 2、`LM_Trig_Pts` 450、`LM_Alpha` 0.4；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C_V1918`；上架時 `State_Start_Date` ＝ 1261005 | 回歸通過（2026-10-01 22:07，桌機）：306 筆、淨利 3,351,400、最大策略虧損 −768,000，和 v19.17＋450／0.4 逐筆相同；研究圖回歸待做 | **L5 上架候選**（Willy 2026-10-01；中線門檻、回落防守、週五夜盤不採用） |
| **L5** | `L5_v19.19` | v19.18 ＋ 短週期箱子開關（全部預設關）：#42 `Box_Src`（0 日 K／1 由 15 分 K 組箱）、#43 `Box_TF_Min` 60、#44 `Box_Bars` 16、#45 `Box_Lock`；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C_V1919`（僅研究） | 回歸通過（2026-10-02 12:24，筆電＝研究圖）：295 筆、2,737,800、−768,000，和 v19.18 逐筆相同；E1 80 組只有 5 組賺錢、無鄰近平台 → `Box_Src` 1 不採用 | 研究結束，開關保留預設關 |
| **L5** | `L5_v19.20` | **L5 上架最終版**（10/3 18:51）：v19.18 交易不變；預設 `State_Start_Date` ＝ 1261005（上架決定直接寫進預設值）；Kill 開關擋進場；明示 `[IntrabarOrderGeneration = false]`；強制出場那根不再送其他出場單；檔頭移除巢狀大括號（v19.18 第 198～199 行）；註解精簡更正；載入名 `STRATEGY_WILLY_LONG_BREAKOUT_C`（上架名，回測先用別名） | 待 MC 回歸（研究圖）：①全預設 ＝ 310 列／2,275,400／−1,038,000（損失記憶在歷史中不作用 ＝ v19.15）；②`State_Start_Date` 0 ＝ 295 列／2,737,800／−768,000（＝ v19.18 逐筆）；G1 PASS；委託名稱 34／34；begin／end 62／62 | `State_Start_Date` 1261005 維持（Willy 10/3 19:27 採 A；上線初期風險以 −51,900 估）；待 Willy 裁示：450 點規則未在程式中強制（歷史 3 筆超過：497／558／668 點）；上架實測：Data2／Data3 即時讀值（F8）、出場單重疊 |
| **L4** | `L4_v14.8` | 上架版 v14.6 ＋ R1 連虧跳過開關（預設關）：#24 `Streak_Skip_N`（0 關；N ＝ 連虧 N 筆後跳過下一個訊號）、#25 `State_Start_Date`、#26 `Macro_Mode`（日線多頭封鎖：0 ＝ A 或 B；1 ＝ A 且 B；2 ＝ 只 A；3 ＝ 關）；#27 `TP1_Room_Pct`（分批停利 1 口，0 關）、#28 `TP1_BE_On`（分批後剩下 1 口保本）；載入名 `STRATEGY_WILLY_SHORT_CTEST2_V148`（研究／候選） | 回歸通過（R1 ＝ R0，81 筆逐筆相同） | 10/5 上架 T8（22:05 驗證完成：U1 8／8、U2 估算通過、U3 風險 7／7、選參 0／3 已登記、固定 T8 樣本外 3／3 勝）：#23 0.8、#27 20（T7 為 35）、#28 false、#24 0、#26 0（D 批日線封鎖全不通過；1.0 在 48,000 點超過 450 點規則） |
| **L4** | `L4_v14.9` | v14.8 ＋ L3 鏡像測試（預設關）：#29 `Entry_Mode`（0 ＝ 假突破；1 ＝ 區間上緣壓力進場 `CS_ZEntry`；2 ＝ 兩者）、#30 `Zone_Pct`（0.5 ＝ 箱體上半部）、#26 `Macro_Mode` 4（日收盤 ≥ MA20 且 ≥ MA60 才封鎖）；載入名 `STRATEGY_WILLY_SHORT_CTEST2_V149`（研究） | 回歸通過（預設值 ＝ R0 934,800／81 筆） | **KILLED 2026-10-02 23:10**：Z 批 18 組，上緣進場 PF 全 < 1、Macro 4 全面變差 |
| **L1** | `L1_v1.1.0` | **V1.1.0 上架版（第二次實戰測試；Willy 11/19 編號）**：V3.8（MC 實盤版）＋ `Holiday_Tail[64]`～`[74]`（期交所 116 年行事曆）＋ `Registry_Valid_Until` 1271231，其餘程式逐句相同；檔頭是上架載入名（回測先用別名） | 待 MC：同圖對底版逐筆相同；待比對上架機原碼 | 排定換版（§1.1a） |
| **L2** | `L2_v1.1.0` | **V1.1.0 上架版（第二次實戰測試；Willy 11/19 編號）**：上架機原碼 v5.12（11/19 匯出）＋ `Holiday_Tail[64]`～`[74]`（期交所 116 年行事曆）＋ `Registry_Valid_Until` 1271231 ＋ `Reb_On` 1 → 0（Willy 11/19「關掉」）；去掉註解後 ＝ 研究版 `L2_v5.12` ＋ 假日表；檔頭是上架載入名（回測先用別名） | 待 MC：同圖對底版逐筆相同；待比對上架機原碼 | 排定換版（§1.1a） |
| **L3** | `L3_v1.1.0` | **V1.1.0 上架版（第二次實戰測試；Willy 11/19 編號）**：v18.4（MC 實盤版）＋ `Holiday_Tail[64]`～`[74]`（期交所 116 年行事曆）＋ `Registry_Valid_Until` 1271231，其餘程式逐句相同；檔頭是上架載入名（回測先用別名） | 待 MC：同圖對底版逐筆相同；待比對上架機原碼 | 排定換版（§1.1a） |
| **L4** | `L4_v1.1.0` | **V1.1.0 上架版（第二次實戰測試；Willy 11/19 編號）**：v14.10（MC 實盤版）＋ `Holiday_Tail[64]`～`[74]`（期交所 116 年行事曆）＋ `Registry_Valid_Until` 1271231，其餘程式逐句相同；檔頭是上架載入名（回測先用別名） | 11/22 Willy MC 報表（2019-05-24～2026-11-21）156 列／597,800／−455,400；**替代核對通過**：T8 135 列逐列相同、G2 29／29（`docs/ops/L4_v110_mc_check_20261122/`）；官方同圖對 v14.10 A／B 報表待補 | 排定換版（§1.1a） |
| **L5** | `L5_v1.1.0` | **V1.1.0 上架版（第二次實戰測試；Willy 11/19 編號）**：v19.20（MC 實盤版）＋ `Holiday_Tail[64]`～`[74]`（期交所 116 年行事曆）＋ `Registry_Valid_Until` 1271231，其餘程式逐句相同；檔頭是上架載入名（回測先用別名） | 待 MC：同圖對底版逐筆相同；待比對上架機原碼 | 排定換版（§1.1a） |
| **L4** | `L4_v14.10` | **L4 上架最終版**（10/3 18:32）：預設值直接 ＝ T8（`SL_Pct` 0.8、`TP1_Room_Pct` 20）；T8 交易不變；Kill 開關擋進場；引擎停損與出場停損加 450 點上限（新 input `SL_Max_Pts`，0.8% 在 56,250 以下先生效）；有市價出場的那根不再同時掛停損單；追蹤停損不再沿用上一筆的舊停損（樣本 1 筆，推估同價）；註解精簡更正；載入名 `STRATEGY_WILLY_SHORT_CTEST2`（上架名，回測先用別名） | 待 MC 回歸：預設值 ＝ 694,200／135 列／−390,800（＝ T8 逐筆）；G2 參數 29（v14.8 的 28 個＋SL_Max_Pts；10/3 19:15 更正，原誤寫 30）；G1 PASS；委託名稱 11／11；begin／end 37／37 | 上架實測：TP1 成交後其餘停損單口數（F2）、Data2／Data3 即時讀值（F8） |

### 2.1 ⭐ 四支是純標籤，只有 L1 改了行為

> 本節是 2026-09-06 的比較（L3 當時的最新研究版是 v15.1）。9/27 起 L3 的研究線改為 v18／v19，行為和 live 不同，不適用本節。

**L2 / L3 / L4 / L5 的最新研究版，經 MC12 錨點證實與 live 逐筆相同。**
它們只讓報告「說得更清楚」，不改變策略「做什麼」。

| 策略 | 新增標籤 | 筆數 | 佔淨利 | 勝率差 |
|---|---|---|---|---|
| L2 v5.4 | `TS_ReEntry` | 20 | **+8.4%** | +4.6pp |
| L3 v15.1 | `CL_ReEntry` | 49 | **−18.9%** | −11.5pp |
| L4 v14.7 | `CS_ReEntry` | 3 | **+1.9%** | — |
| L5 v19.9-R1 | 不貼標籤，改印 log | — | — | — |

**L5 為什麼不貼標籤**：它的 28 張出場單全部用 `from Entry ("BL_Entry_Bot")` 綁在進場名稱上
（L2 / L3 / L4 各為 0）。改進場標籤會讓那 28 張出場單失效、部位裸奔。

**L1 v3.2 則是真的多了東西**：外掛二次進場狀態機，`ReEntry_Trend_Ratio = 0.20` 已採用並回寫預設值，
淨利 5,133,200 → **5,483,600（+6.83%）**，七格 sweep 最大策略虧損全部不變。

### 2.2 ⭐ Python 移植採用哪一版 —— 用戶裁示 2026-09-06

> **「如果今天是依照原始上架策略的程式碼邏輯，那就不要產生新的版本的程式碼，
> 直接採用上架策略版本以及對應的 `.md`。」**

**因此：**

| 策略 | Python 移植對象 | 理由 |
|---|---|---|
| L2 / L3 / L4 / L5 | **live**（v5.3 / v15.0〔9/30 前的上架版〕/ v14.6 / v19.9） | 研究版經錨點證實行為相同，沒有新邏輯可移植 |
| **L1** | **live V3.1** | v3.2 的二次進場模組**尚未 promote**，不屬於「上架策略邏輯」 |

**L1 v3.2 的二次進場模組是獨立項目，不併入第一輪移植。**

**待決**：L3 已於 9/30 換成 v18.2，Python 移植對象是否改為 v18.2，待 Willy 決定。

---

## 3. 歷史研究版（保留供追溯，不再推進）

| 路徑 | 版本 | 結局 |
|---|---|---|
| `L1_v3.0` | V3.0 | 被 V3.1 取代（SL_Pct 上限） |
| `L1_v3.1` | V3.1 | **= 現行 live**。X4 突破品質濾網實驗 **KILLED 2026-07-25** |
| `L3_v14.1` | v14.1 | 被 v15.0 取代 |
| `L3_v15.0` | v15.0 | **前上架版，回退用**（9/30 15:00 由 v18.2 取代） |
| `L3_v15.1` | v15.1 | 純標籤研究版（`CL_ReEntry`），未 promote；9/27 起 L3 研究改走 v18／v19 線，不再推進 |
| `L3_v18.0` | v18.0 | 2026-09-28 21:19 決定上架（Willy 覆蓋決定）；需要週線（Data4）。由 v18.1 精簡、v18.2 定案取代 |
| `L3_v19.0` | v19.0 | 研究版，未上架。預設 ＝ v15.0 行為；新開關 `Target_Mode`／`Min_Gap_Hrs`／`Size_Mode` 預設關。組 6 曾是 9/30 上架候選，9/28 21:19 被 v18 取代 |
| `L3_v19.1` | v19.1 | 研究版，未上架。v19.0 ＋ `Stop_Cap_Pct`（組 8） |
| `L3_v19.2` | v19.2 | 研究版，未上架。v19.1 ＋ 同交易日暫停 `Day_Pat_On`；沒有 MC 結論的紀錄 |
| `L3_v19.3` | v19.3 | 研究版，未上架。v19.2 ＋ 被跳過的單改用虛擬單追蹤；沒有 MC 結論的紀錄 |
| `L4_v15.1` | v15.1 | **KILLED 2026-07-26**，v15 系列三個子實驗全敗 |
| `L4_v16.0` | v16.0 | **KILLED** |
| `L4_v17.0` | v17.0 | 風險形態掃描的**錨點基準**。四條風險腿全部被推翻 |
| `L4_v18.0` | v18.0 | **KILLED 2026-08-24**，二次進場零觸發（解除條件被自己的停損蘊含） |
| `L4_v18.0_DIAG` | v18.0-DIAG | 診斷版，與 v18.0 同時 KILL |
| `L5_v19.8` | v19.8 | 被 v19.9 取代 |

---

## 4. 命名規範（2026-09-06 起）

| 對象 | 規則 | 範例 |
|---|---|---|
| **live `.pla`** | **不帶版號**，版本只寫在標頭 | `L1_TrendLong.pla` |
| **research 目錄** | `<代號>_v<主>.<次>` **帶小數點** | `L4_v14.7` |
| **research `.pla`** | `<全名>_v<主>.<次>.pla` | `L4_ConsolidationShort_v14.7.pla` |
| **research MC Load Name** | 必須帶 `_RESEARCH`，**不得與 live 同名**（現有例外見 §4.1） | `STRATEGY_L4_V147_RESEARCH` |
| **文件檔名** | 版號同樣帶小數點 | `L4_v14.7_anchor_result_20260826.md` |
| **標頭 `Version:`** | **必須與目錄名、檔名一致** | 三者同為 v14.7 |

### 4.1 已知例外（保留原樣，不要「順手修正」）

| 項目 | 為什麼保留 |
|---|---|
| L1 的 MC Load Name 寫 `60M` 但實際 45M | 改名會斷掉 live 訊號連續性 |
| `strategies/live/L4_ConsolidationShort/docs/L4_v15_matrix_range_capture/` | 資料夾名寫 v15，內文只談 v14.4（2026-07-04 CLOSED）。**原作者意圖不明，不臆測改名** |
| L4 混用兩套編號 | v14.x 是產品線、v15/16/17/18 是實驗序號。**因此 v14.7 比 v18.0 新** |
| **L1 有兩個 V3.2** | **2026-07-25 的 X4 突破品質濾網（KILLED）** 與 **2026-08-22 的二次進場模組**（現存於 `L1_v3.2/`）。前者被砍後版號被重用。X4 結案書依 `version-promote` 慣例留在 `L1_v3.1/`（結案文件跟著它的 base 版本），檔名 `L1_v3.2_X4_FINAL_VERDICT.md` 指的是**被砍的那個 V3.2**。**不重新編號——那會改寫歷史。** |
| `scripts/verify_l4_v142.py` | Python 檔名不加小數點（`.` 會讓模組無法 import）。內容引用已更新 |
| **`L3_v18.2`（現行上架檔的研究版副本）** | 放在 research 下，標頭 MC Load Name 是上架名 `STRATEGY_WILLY_LONG_C`；9/30 已上線，和 `strategies/live/L3_ConsolidationLong` 內容相同。 |
| `L3_v18.0`、`L3_v18.1` | 研究版沿用上架名 `STRATEGY_WILLY_LONG_C`。已知例外，第 4 季改為 `_RESEARCH`；在那之前不得匯入 MC9 |
| `L3_v19.0`、`L3_v19.1`、`L3_v19.2`、`L3_v19.3`、`L3_v19.4` | 同上，沿用 `STRATEGY_WILLY_LONG_C`。第 4 季改名 |
| `L1_v3.3` | 沿用 L1 上架名 `WILLY_ATR_LONG_60M`。第 4 季改名 |
| `L5_v19.10` | 沿用 L5 上架名 `STRATEGY_WILLY_LONG_BREAKOUT_C`。第 4 季改名 |
| `R1_loss_rules/` 五支 `*_R1.pla` | 各自沿用 L1–L5 的上架名。第 4 季改名 |

- 目前合規的 L3 新研究版只有 `L3_v18.3`（`STRATEGY_WILLY_LONG_C_V183_RESEARCH`）。
- 另一個落差（未逐一核對）：9/27–9/28 MC 批次表實際用的訊號名稱（例如 `L3_ConsolidationLong_v19_1`）和標頭寫的名稱不同。

---

## 5. 誠實聲明

1. §1 §2 的版本號是人工直接讀 `.pla` 標頭填寫（2026-09-06、2026-09-29），**非引用二手文件**。原本寫「由腳本產生」，但 repo 內沒有這支腳本；2026-09-29 起由 `verify.bat` 內的版本比對（`verify_versions.py`）檢查本檔和研究資料夾是否一致。
2. §2.1 的績效數字引用各自的錨點結果文件，**本檔未重跑 MC12**。
3. §1 的「L1 P7 逐 tick 執行」由「該區塊無 `BarStatus` 護欄 + IOG=true + 註解自述」推得，
   **未在 MC12 上實測**。
4. §3 的 KILL 理由引用各版本的 `*_FINAL_VERDICT.md`，**本檔未複核其證據**。
5. 本文由 Claude 產出，**未經第二方審查**。
