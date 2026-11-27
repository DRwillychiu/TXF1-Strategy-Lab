# TXF1-Strategy-Lab — PROJECT.md
<!-- 依 docs/policies/templates_v1.0/PROJECT_template.md（v1.0，2026-10-31）。CLAUDE.md 放規則，這裡放現況。
     「目前狀態」「下一步」每次收工更新；「決策紀錄」只追加不改寫；「考題」每犯一次錯就加一題。
     2026-10-31 以前的逐筆進度：docs/archive/progress/PROGRESS_20260906_20261031.md；完整待辦：docs/ops/project_breakdown_20261009.md -->

> 目標：第二階段（10/1–12/31）在控制 MDD 與連虧的前提下，讓 L1–L5 實盤帳上超過 30 萬；同時把策略轉成 Python。
> 成功定義（可驗證）：12/31 13:45 帳上總資金 > 300,000（未平倉以結算價計）；Python 版每支對 MC 報表逐筆相同。

## 目前狀態
- 階段：實盤（MC，10/5 換版）＋ Python 開發
- 最後更新：2026-11-19
- 已可運作：
  - MC 實盤五支：五支 V1.1.0（第二次上架測試）（2026-11-19 換 2027 假日表；交易邏輯 ＝ L1 V3.8、L2 v5.12、L3 v18.4、L4 v14.10、L5 v19.20）；下單經下單大師
  - 上架 .pla 檢查（10/22、10/31）：G1 5／5、委託名稱 5／5、登錄表到期 2027/12/31（2026-11-19 換 2027 假日表）；Q4 休市（10/9、10/26、12/25）與結算日（10/21、11/18、12/16）判斷正確。L1 檢查的是 `strategies/live/` 的 V3.1 檔，不一定是實際在跑的版本
  - Python：L2 v5.11 對 MC 96／96、L4 v14.10 對 MC 135／135 逐筆相同；單元測試全過
  - 一鍵檢查 `verify.bat`：G0、G0b、G1（上架檔）、委託名稱、pytest
- 未完成／已知問題：
  - 10/5 之後的實盤紀錄沒有進到專案，實盤面無法判斷
  - 從沒在 MC 實測：Kill 開關、登錄表到期、450 點上限、雙停損同價、L4 TP1 後停損口數、Data2／Data3 盤中讀值
  - Python 待做：多單版模組 → L3 → L5 → L1；實盤執行層；錄製系統與下單大師 API；Q4 平行比對
  - 10/15、10/31 兩筆 L2 訊號 MC 有、券商沒有（電腦或 MC 當時沒在跑）；睡眠與自動重開機 11/16 已關
  - 待 Willy 決定：L4 第二口不加保護（11/9 量化建議，見 `docs/research/L2_L4_exit_efficiency_20261109.md`）；進場成交價定義、L1 基準 A4 或 G4、回覆格式以哪份為準

## 下一步（最多 3 項，依優先序）
1. Willy 在 MC 跑 L2 v5.12（R0、T12；`strategies/research/L2_TrendShort/L2_v5.12/MC_run_sheet_20261116.md`），報表給 Claude 逐筆比對；換版前下單大師對應表加新單名
2. H1 相對波動：Willy 先定 3 個定義（比較長度、週振幅取幾週、口徑）→ Claude 用 Python 跑 2020–今與 2001–2019（`docs/ops/handoff_claude_code_20261116.md`）
3. #9 防漏單：每天對帳（MC＝下單大師＝凱基）；心跳 TG

> 分工（Willy 11/16 15:56）：整個專案改在 Claude Code 推進（含已上架 L1–L5 與 MA空）；交接：`docs/ops/handoff_claude_code_20261116.md`。推送前先 `git pull`。
> 報價模組驗證（11/23）：`docs/ops/quotes_verify_20261123/quotes_verify_20261123.md`（合成 K 棒對 MC 匯出檔、1 分 K 對凱基逐筆）。
> 對話分工（11/22）：台指_上架策略＝總對話，各策略一個對話：`docs/ops/strategy_sessions_20261122.md`。
> 子對話復盤＋CLAUDE.md／skill 稽核（11/26，提案待裁決）：`docs/ops/retro_20261126/RETRO_sessions_20261126.md`。
> 七支策略體檢表（11/26；修法是提案）：`docs/ops/tearsheet_20261126/TEARSHEET_L1-L6_S3S_20261126.md`，標準 `docs/ops/tearsheet_20261126/TEARSHEET_criteria_20261126.md`。
> 組合優化規格與配置層回測（11/26；採用固定口數 B）：`docs/specs/PORTFOLIO_OPT_SPEC_v0.1_20261126.md`、`docs/specs/PORTFOLIO_OPT_SPEC_v0.2_addendum_20261126.md`、`docs/ops/alloc_20261126/ALLOC_backtest_20261126.md`。
> L5 降為模擬＋優化結果（11/26；四個改法都不通過，進場點沒有優勢）：`docs/ops/l5_opt_20261126/L5_OPT_report_20261126.md`，標準 `docs/ops/l5_opt_20261126/L5_OPT_criteria_20261126.md`，決定 `docs/decisions/l5_demote_20261126.md`。
> 盤整格局多單（低買高賣）研究＋論文（11/26；四個變體都不通過，能賺的盤整多是 L3）：`docs/ops/range_long_20261126/RANGE_LONG_report_20261126.md`，標準 `docs/ops/range_long_20261126/RANGE_LONG_criteria_20261126.md`。
> L3 大週期濾網的機會成本（11/27；擋掉的是虧錢單，維持現行）：`docs/ops/l3_filter_cost_20261127/L3_FILTER_report_20261127.md`，標準 `docs/ops/l3_filter_cost_20261127/L3_FILTER_criteria_20261127.md`。
> L1–L6 轉 Python 完成（11/27；六支進出場模組分開、下單表 ＝ .pla、逐筆對 MC）：`docs/ops/py_port_20261127/PY_PORT_done_20261127.md`。L3 日線濾網替代定義（11/27；五個都沒贏現行）：`docs/ops/l3_daily_filter_20261127/L3_DAILY_report_20261127.md`。

## 考題（eval）
- 控制組（本來就該對，防退步）：
  - L2 v5.11 對 MC v5.10 報表 96／96 逐筆相同：`tests/test_port_l2_v5_11.py::test_matches_mc_v510_trade_by_trade`（需 TXF1_MIN_DATA）
  - L4 v14.10 對 T8 報表 135／135：`tests/test_port_l4_v14_10.py::test_matches_mc_t8_row_by_row`（需 TXF1_MIN_DATA）
  - 上架版對 MC 11/22 報表逐筆（2026-11-23）：L2 120、L3 524、L4 156、L5 94、L6 145 —— `tests/test_port_l2_v110.py`、`test_port_l3_v110.py`、`test_port_l4_v110.py`、`test_port_l5_v110.py`、`test_port_l6_v100.py`（需 TXF1_MIN_DATA；`docs/ops/py_port_20261123/PY_PORT_report_20261123.md`）
  - 設定檔參數 ＝ .pla 預設值：`tests/test_modules.py::test_configs_equal_pla_defaults`
  - 分層邊界不被打破：`tests/test_layer_boundaries.py`
  - 上架 .pla 規範與委託名稱：`verify.bat` 的 G1 與委託名稱步驟
- 歷史失敗（出過錯，修好後要一直通過）：
  - 連虧跳過的判斷被短路跳過，L2 掉到 11 筆（審查 B1）：`test_skip_next_run_skips_whole_run_then_resets`＋L2 逐筆考題
  - 靜態結算規則漏掉遞延結算日（2023-01-30、2026-02-23）：`tests/test_engine.py::test_static_rule_misses_deferred_settlements`
  - 換了 1 分 K 資料，結算日曆卻沒重推：`test_data_guard_rejects_wrong_version`、`test_settlement_source_hash_recorded`
  - .pla 註解裡的文字被當成參數：`test_inputs_match_pla`
  - L5 v19.9 出場名稱重複（MC 會停掉策略）：`tools/check_order_names.py`（verify.bat）
  - G1 掃的是 10/5 前的舊上架檔：`tests/test_verify_docs.py::test_live_folder_matches_live_versions`
- 邊界案例（應拒絕、停單或標「待確認」）：
  - 1 分 K 雜湊不符：拒絕使用結算日曆（`test_data_guard_rejects_wrong_version`）
  - 設定檔 ≠ .pla：載入時直接報錯（`txfcore/config/loader.py`）
  - Kill、登錄表到期、假日前最後一盤、結算日：強制平倉且優先序正確（`test_forced_exit_priority_and_times`）

## 決策紀錄（只追加）
- 2026-09-22｜決定：第二階段及格 ＝ 12/31 帳上超過 30 萬；不論結果 12/31 都檢討｜原因：給第二階段一條可驗證的線｜放棄的選項：未記錄
- 2026-09-28｜決定：L3 排名規則 B（樣本外優先）｜原因：樣本外是唯一沒拿來設計的資料｜放棄的選項：只看樣本內（`docs/decisions/L3_ranking_rule_B_20260928.md`）
- 2026-09-28｜決定：L3 10/1 上架 v18 系列（後定 v18.2），覆蓋同日鎖定的規則 B 結果｜原因：Willy 以報酬與樣本外為優先；v18 未過門檻（最大連虧沒有變小），風險已揭露｜放棄的選項：規則 B 第一名「上架版＋間隔 72 小時」（`docs/decisions/L3_deploy_v18_20260928.md`）
- 2026-10-03｜決定：L2 優先降風險；連虧後只跳過下一筆｜原因：停到空頭結束會讓 12/31 前都沒有交易｜放棄的選項：停到空頭結束（`docs/decisions/L2_risk_build_20261003.md`）
- 2026-10-03｜決定：L5 `State_Start_Date` 維持 1261005｜原因：損失記憶只認 10/5 起的實盤｜放棄的選項：改用歷史起算（`docs/decisions/L5_state_start_date_20261003.md`）
- 2026-10-04｜決定：L1 A4 回歸未通過 → 10/5 L1 維持 V3.2，其餘四支換版｜原因：事前規則｜放棄的選項：L1 換 V3.8（`docs/decisions/go_live_20261005.md`）
- 2026-10-04｜決定：實盤下單全部經下單大師，MC 不直接下到實盤帳戶｜原因：只留一條下單路徑，解除重複下單風險（`docs/ops/order_lifecycle_simulation_20261004.md`）｜放棄的選項：MC 直連券商（`docs/decisions/go_live_20261005.md`）
- 2026-10-07｜決定：Q4 Python 只做訊號平行比對，最快 2027/1 接下單大師 API；進度可超前｜原因：先驗證再接手｜放棄的選項：Q4 就用 Python 下單
- 2026-10-07｜決定：Python 先模組化，策略檔只組裝｜原因：規則要能跨策略重用｜放棄的選項：每支策略一份完整 .py
- 2026-10-07｜決定：MA空（S16_S）暫停｜原因：型態判斷階段效率太低｜放棄的選項：繼續改版
- 2026-10-14｜決定：近遠月價差收斂策略放在本 repo，但作為獨立專案，資金另外準備｜原因：未記錄（Willy 10/14 指示）｜放棄的選項：未記錄
- 2026-10-31｜決定：採用 v1.0 範本：CLAUDE.md 只放規則、PROJECT.md 放現況；PROGRESS.md 歸檔｜原因：Willy 10/31 優化清單｜放棄的選項：PROGRESS.md 與 PROJECT.md 並存（兩處進度會互相矛盾）
- 2026-10-31｜決定：10/5 換版的四支複製進 `strategies/live/`，舊上架檔移到 `strategies/research/archive/live_until_20261005/`｜原因：G1 一直在檢查舊版、舊版沒有備份｜放棄的選項：維持 `strategies/live/` 舊檔
- 2026-11-06｜決定：L2 出場改版 v5.12（研究）：出場線全部盤中觸價、取最緊；獲利 ≥ 2,500 點保留 70%；跌停先走；跌破 −8% 回升保本並當天不進場；驗收：MC 全期淨利 ≥ v5.11、最大回撤不變大、逐年列出、受影響交易逐筆列出｜原因：11/6 實盤單最高 +2,177 點，移動停利線只在收盤檢查，以 TS_StopProfit +979 點出場，回吐 55%｜放棄的選項：維持 v5.11 收盤確認出場
- 2026-11-09｜決定：舊做法「實盤一筆 → 補一條規則」歸檔；規則改動改為先量化全歷史、再設計、再驗證（含樣本外與空方帳戶組合回撤）；L2 v5.12 凍結待量化；L4 第一批後保本不採用｜原因：L4 保本經 Python 全歷史驗證反而變差（淨利 −21～−34%、平倉回撤 12,950 → 20,340～22,230），證明單筆推規則不可靠｜放棄的選項：直接把 v5.12 送 MC、L4 開 TP1_BE_On

- 2026-11-16｜決定：（Willy）L2 v5.12 重寫為 v5.11 ＋ 三項：用 K 棒最低點算的最高獲利 ≥ 2,500 點保留 70%、跌停先走、跌破 −8% 回升保本；「跌破 −8% 當天不再進場」關；11/6 五項草稿歸檔｜原因：三項只在極端日動作（2020–11/7 的 101 筆只影響 2024/8、2026/6/5、11/6 前後幾筆），當作尾部保護；Python 預測（推論）三項全開到 11/7 淨利 232,500 對 v5.11 194,200、到 9/24 168,720 對 169,900，最大回撤不變；其中 −8% 回升單項為負（到 11/7 185,820）（`docs/decisions/L2_v512_rewrite_20261116.md`）｜放棄的選項：v5.12 停止（11/9 建議）、保留 11/6 五項版

- 2026-11-16｜決定：（Willy 13:34）L2 v5.12 預設 ① 2,500 點保留 70% 開、② 跌停先走 開、③ −8% 回升保本 關（Reb_On 0）；空方帳戶層面不另設計｜原因：Python 預測（推論）① 單獨 +23,280、② 單獨 +51,620、③ 單獨 −8,380；①＋② 到 11/7 淨利 245,820 對 v5.11 194,200，最大回撤不變｜放棄的選項：三項全開（232,500）；帳戶回撤上限

- 2026-11-19｜決定：（Willy）五支上架策略換 2027 假日登錄表：五支 V1.1.0（邏輯 ＝ L1 V3.8、L2 v5.12、L3 v18.4、L4 v14.10、L5 v19.20，加 2027 假日表）（只加 2027 假日 11 筆、`Registry_Valid_Until` 1271231），相關程式（Python 假日表、休市日總表）一起同步｜原因：Willy 11/19 原話「把現階段的所有上架策略，全部針對2027的國定假日以及假日表完整更新補上」；1270101 到期後 2027-01-04 開盤起五支全擋（`docs/decisions/registry_2027_20261119.md`）｜放棄的選項：未記錄（9/16 結算順延另待決定）

- 2026-11-19｜決定：（Willy）版本編號改成上架版 V1.x.y、開發中未實戰 V0.X.X；第一次實戰測試 ＝ V1.0（失敗），第二次上架測試加 2027 假日表 ＝ V1.1.0（五支同號；資料夾 `L1_v1.1.0` 等）｜原因：Willy 11/19 原話「現在是第二次上架測試。所以我認為版本應該要設定成，這邊加入假日的部分後，變成:V1.1.0」（`docs/decisions/versioning_v1_20261119.md`）｜放棄的選項：沿用各支舊編號加 .1（v5.12.1 等，11/19 上午用過、未上架）

- 2026-11-19｜決定：（Willy）L2 V1.1.0 的 −8% 回升保本關（`Reb_On` 0；上架機程式原本是 1），換版時圖上輸入值也改 0｜原因：Willy 11/19 原話「關掉」；Python 2020–2026 開比關少賺 266,400（MC 口徑，推論）、回撤相同（`docs/research/L2_reb_and_recent_shorts_20261119.md`）｜放棄的選項：維持上架機的開（`Reb_On` 1）

- 2026-11-19｜決定：（Willy 執行 11/19 的決定）MC 五支換成 2027 假日表版（五支 V1.1.0（第二次上架測試））；repo 同步：舊上架檔移到 `strategies/research/archive/live_until_20261119/`，`strategies/live` 換成研究版原檔｜原因：`Registry_Valid_Until` 1270101 到期（`docs/decisions/registry_2027_20261119.md`）｜放棄的選項：無
- 2026-11-19｜決定：（Willy）S16 新版定名 `L6_MACrossShort_v1.0.0`（邏輯＝S16 v1.28.1 B，Build 2611193）。放空方帳戶 15 萬，和 L2、L4 同帳戶；L6 資金 120,000（2 口 × 保證金 60,000）。停單線：L6 從最高點回落 18,000 或連虧 10 筆停 L6；空方帳戶淨值比起始資金少 15%（22,500）全部停。上線要等老闆 11/20 拍板｜原因：Willy 11/19 原話「放同帳戶加資金」「空方資金就是15萬」「用起始資金算」「18000」「L6_MACrossShort_v1.0.0」，Telegram /ok｜放棄的選項：另開帳戶；從最高點回落 15% 停單（2020 起會觸發 3 次）（`docs/decisions/L6_v100_20261119.md`）
- 2026-11-20｜決定：（Willy）L6_MACrossShort_v1.0.0 放上架，`strategies/live/L6_MACrossShort/` ＝ 研究版原檔｜原因：Willy 11/20 原話「L6 放上架」；MC 報表 145 筆和 Python 逐筆一致｜放棄的選項：無
- 2026-11-20｜決定：（Willy）六支補結算日遞延表：第三個週三休市時順延的結算日也當結算日（擋進場、12:30 平倉），只放 2027 年起（2027-09-15 休市 → 9/16）；開發版 L1–L5 V0.1.0（＝ V1.1.0 ＋ 2 行）、L6 v0.1.0（＝ V1.0.0 ＋ 2 行），Python 行事曆同步；2027-08-02 起上架檔沒有遞延表 verify 會失敗｜原因：Willy 11/20 原話「把 2027-09-16 結算日缺口先修掉。包含最新的L6策略。」（`docs/decisions/settle_table_20261120.md`、換法 `docs/ops/settle_table_switch_20261120.md`）｜放棄的選項：連 2023-01-30、2026-02-23 一起補（歷史交易會和 MC 報表不同，要重跑驗收；Willy 11/20「歷史的結算順延不補，維持和 MC 一致。」）
- 2026-11-20｜決定：（Willy）L6 V1.0.0 改用精簡版上正式機：開發版 v0.2.0 改名 V1.0.0（Build 2611202），刪 32 個關閉／固定模式 input、含 2027-09-16 遞延表；第一版 b2611193 歸檔｜原因：Willy 11/20 原話「L6只保留現階段定案的參數以及程式碼就好。」「把v0.2.0 改成V1.0.0上正式機，做上架換版」；MC 報表 145 筆和第一版逐筆相同｜放棄的選項：先上第一版、實戰期後再換（`docs/decisions/L6_v100_clean_20261120.md`）
- 2026-11-21｜決定：（Willy）S3_S live_simulation 換成 v0.1.0（＝ v1.9.7 停損上限 1.5% ＋ `BWPctile` 55；`Regime_FastMA`／`SlowMA` 預設同步成 MC 圖上的 60／160）；舊版 v1.9.6 歸檔 `strategies/research/archive/live_sim_until_20261121/`｜原因：Willy 11/21 原話「我覺得就是55/120為主」「換，給換版文件」；MC 102 筆、微台淨利 161,040 → 206,880、最深回落 23,180 → 19,280｜放棄的選項：維持 40（55 的 2022 年第 5 條沒過，Willy 本人裁決接受）；加進空方帳戶真錢下單另外決定（`docs/decisions/S3S_v010_20261121.md`）

## 已知坑
- MC 會保留上次的輸入值，整批報表作廢 → 每份報表先跑 G2 設定比對
- MC 日 K 依收盤日歸屬（前一晚夜盤＋當天日盤）；Python 要用 NIGHT_FIRST
- MC 引擎停損只在進場那根有效；停損價進位到整點
- L1 是唯一 IOG ＝ true：離線重放要做到逐筆，K 棒級不夠；載入名寫 60M、實際 45M，不要改名
- 兩台電腦的 MC 回測可能不同（L1 A4）
- 雲端工作區會被重置；沒推上 GitHub 的變更只剩同步包
- 長時間的雲端工作階段會自動載入「開工當時」的舊 CLAUDE.md（11/16 發現：載入的是 9 月版總管，v1.0 全域規則沒套用）→ 開工先確認載入的是 v1.0；舊複本已改成指向正本
- 下單大師只核對部位、只提醒不補單
- L2 v5.11 的 TTP 要波段 ≥ 4 × ATR 才啟動；11/6 波段 2,172 點沒到門檻，出場的是獲利保護（保留峰值 45%）。不要再說「TTP 慢一根」是 11/6 的原因
- 同一根 K 棒兩張買停損都碰到時，Python 預設先成交較差的價（v5.11 從沒遇過）；MC 實際順序未驗證，L2 v5.12 T1 的 MC 報表會給答案
- MC 新匯出的 1 分 K 有 12 欄（Up/Down/Total Volume、Ticks），`txfcore` 只收 7 欄 → 先轉檔（`scripts/research/l2l4_exit_eff_20261109/README.md`）
- 完整 38 坑：`docs/methodology/retro_TXF1_20261007.md`
