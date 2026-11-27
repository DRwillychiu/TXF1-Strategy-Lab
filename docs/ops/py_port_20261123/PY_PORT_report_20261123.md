# L1–L6 轉 Python：進度與證據（2026-11-23）

標準：`PY_PORT_criteria_20261123.md`（看結果前寫死）。答案卷：Willy 11/22 匯出的 MC 報表（資料到 2026-11-21 05:00）。

## 逐筆核對結果

| 策略 | 上架版 | MC 筆數 | Python 逐筆相同 | 淨利（MC 口徑） | 考題 |
|---|---|---|---|---|---|
| L1 | V1.1.0 | 120 | L1 對話進行中 | 3,983,200 | `tests/test_port_l1_v110.py`（L1 對話） |
| L2 | V1.1.0（v5.12） | 120 | **120／120** | 5,022,000 | `tests/test_port_l2_v110.py` |
| L3 | V1.1.0（v18.4） | 524 | **524／524** | 3,200,800 | `tests/test_port_l3_v110.py` |
| L4 | V1.1.0（v14.10） | 156 列 | **156／156** | 597,800 | `tests/test_port_l4_v110.py` |
| L5 | V1.1.0（v19.20） | 94 列 | **94／94** | 1,315,800 | `tests/test_port_l5_v110.py` |
| L6 | v1.0.0 | 145 | **145／145** | 4,081,200 | `tests/test_port_l6_v100.py` |

逐筆＝進場時間、進場訊號、進場價、出場時間、出場訊號、出場價、口數、淨利全部相同（價格容差 0.5 點、淨利容差 1 元）。
每支另驗：參數檔 ＝ 上架 .pla 預設值 ＝ MC 報表設定頁參數向量。

執行（約 3 分鐘）：
```
set TXF1_MIN_DATA=C:\Users\WILLY CHIU\Desktop\Multichart_9\報價\近月數據\TXF1 1 分鐘.txt
python -m pytest -v -p no:cacheprovider tests/test_port_l2_v110.py tests/test_port_l3_v110.py tests/test_port_l4_v110.py tests/test_port_l5_v110.py tests/test_port_l6_v100.py
```
輸出：`L2-L6_pytest_output_20261123.txt`（12 passed）。快測全套 454 passed、26 skipped。
舊考題（L2 v5.11 對 96 筆、L4 v14.10 對 135 列）在引擎修改後重跑仍通過。

## 這次查出的 MC 行為（之後所有移植共用）

1. **多單方向的進位與限價進場成本**（專案規則要求先驗）：L3 524 筆、L5 94 列逐筆相同 → 賣出停損往下進位、賣出限價往上進位、買進停損開盤跳過就用開盤價，`mc_compat` 現行設定正確。
2. **進場那一根的引擎停損照 MC 盤中路徑**：開盤離高點近 → 開高低收，否則開低高收；只有進場之後的路段碰到停損才出場。
   實例：L5 2025-11-14 22:45 那根先跌到 26,954、再漲上 27,155 進場、收 27,195，MC 不出場。
   新設定 `FillPolicy.same_bar_stop_path`（`txfcore/engine/fill_mc12.py`），`mc_compat` 已開；L2、L3、L4、L6 與舊考題重跑都不變。
3. **日 K 戳記一律 13:45**：週五夜盤自成一根（日期＝週六）也是 13:45，所以要到週一第一根 15 分 K 才算收盤。
   L5 的日線箱體在週一出場差一根（09:00 vs 09:15）就是這個。程式：`txfcore/quotes/mc_htf.py`（同 L1 對話的實測）。
4. **L2 的 MC 圖資料起點約 2018-09-10**（推論）：Python 從 09-10～09-12 起算都 120／120，09-07 或 09-13 起就不同（週線 SMA 暖機與連虧狀態跟著起點走）。實盤用 Python 時要從同一個起點跑，或接受最早幾筆不同。

## 標準第 1 條（只組裝、規則在 modules）的現況

| 策略 | 現況 |
|---|---|
| L2 | 達成：v5.11 組裝＋新模組 `modules/exits/extreme_day.py` |
| L4 | 達成：沿用 v14.10 組裝，只換參數檔 |
| L3 | 達成：箱體 `signals/core`、前日振幅停損 `stops/day_range`、箱底計畫與凍結停利停損 `exits/frozen_bracket`、時段 `gates/session_windows` |
| L5 | 達成：日線箱 `signals/daily_box`、雙腿計畫 `signals/breakout_legs`、損失記憶 `gates/loss_memory`、停利與跑單 `exits/mfe_trail`、時段 `gates/session_windows` |
| L6 | 未達成：仍是單一檔 `txfcore/strategies/s16_s_v1_26.py`（768 行），參數直接讀 .pla |

## 新增／修改的檔案

- 新增
  - 組裝檔：`txfcore/strategies/l2_trendshort_v110.py`、`l3_consollong_v110.py`、`l4_consolshort_v110.py`、`l5_breakoutlong_v110.py`
  - 模組：`txfcore/modules/exits/extreme_day.py`、`exits/frozen_bracket.py`、`exits/mfe_trail.py`、`stops/day_range.py`、`signals/daily_box.py`、`signals/breakout_legs.py`、`gates/loss_memory.py`、`gates/session_windows.py`；`txfcore/quotes/mc_htf.py`
  - 參數檔：`config/strategies/L2_v1.1.0.toml`、`L3_v1.1.0.toml`、`L4_v1.1.0.toml`、`L5_v1.1.0.toml`
  - 考題：`tests/test_port_l2_v110.py`、`test_port_l3_v110.py`、`test_port_l4_v110.py`、`test_port_l5_v110.py`、`test_port_l6_v100.py`、`tests/mc_fixture.py`
  - 答案卷：`tests/fixtures/mc_<策略>_v110_20261122_trades.csv`、`_settings.txt`（L6 是 v100；由 MC 報表轉出，原報表不動）
- 修改（共用）
  - `txfcore/engine/fill_mc12.py`：加 `same_bar_stop_path`、`mc_bar_path`、`stop_hit_after_entry`
  - `txfcore/runtime/multi.py`、`txfcore/runtime/backtest.py`：同根停損改看路徑
  - `txfcore/profiles/mc_compat.py`：開啟 `same_bar_stop_path`
- .txt 閱讀版：本資料夾 `L2_*.txt`～`L6_*.txt`、`common_mc_fixture.txt`

不在範圍內、沒有動：策略邏輯、參數、`strategies/live/`。
