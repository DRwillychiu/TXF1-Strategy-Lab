# L1–L6 轉 Python：完成（2026-11-27）

> Willy 11/23 原話：「絕對要在11/27前，完整把L1-L6的策略轉換成python程式碼。」
> Willy 11/23 原話：「進出場模組絕對要明確區分清楚」
> 完成定義（11/23 寫死）：`docs/ops/py_port_20261123/PY_PORT_criteria_20261123.md`＋細則 `PY_PORT_structure_standard_20261123.md`

## 1. 結論

- **六支全部完成**：每支都拆成「行情狀態／能不能做／進場模組／出場模組」，組裝檔只組裝；下單表逐列 ＝ .pla；拆完後仍和 MC 11/22 報表逐筆相同。
- 這次新拆：L1、L2、L4、L5、L6（L3 是 11/23 的範本）。交易邏輯和參數一行都沒改，只搬位置。

## 2. 每支結果

| 策略 | 進場模組 | 出場模組 | 下單表 ＝ .pla | 逐筆對 MC 11/22 |
|---|---|---|---|---|
| L1 V1.1.0 | `entries/atr_breakout_long`（3 張） | `exits/atr_trail_long`（10 張） | 13／13 | 120／120，3,983,200 |
| L2 V1.1.0 | `entries/channel_crash_short`（3 張） | `exits/trend_chain_short`（18 張） | 21／21 | 120／120，5,022,000 |
| L3 V1.1.0 | `entries/box_bottom_long`（2 張） | `exits/box_bracket_long`（7 張） | 9／9 | 524／524，3,200,800 |
| L4 V1.1.0 | `entries/spring_short`（2 張） | `exits/box_chain_short`（10 張） | 12／12 | 156 列／156，597,800 |
| L5 V1.1.0（模擬） | `entries/box_legs_long`（3 張） | `exits/two_leg_long`（32 張） | 35／35 | 94 列／94，1,315,800 |
| L6 V1.0.0 | `entries/ma_cross_short`（3 張） | `exits/ma_cross_short_exit`（13 張） | 16／16 | 145／145，4,081,200 |

- 每支的考題 `tests/test_port_<策略>_v110.py`（L6 是 v100）都加了兩條結構考題：
  1. 下單表逐列 ＝ .pla；進場模組只有進場單、出場模組只有出場單；MC 報表出現過的訊號名稱都在下單表裡。
  2. 組裝檔裡找不到任何訊號名稱字串、也不直接建立委託。
- 下單表文件（每支一份）：本資料夾 `ORDER_TABLE_<組裝檔>.md`。

## 3. 驗證證據

執行（用合併 1 分 K，資料到 2026-11-25；考題只取到 2026-11-21 05:00）：
```
set TXF1_MIN_DATA=C:\Users\WILLY CHIU\Desktop\TXF1-Strategy-Lab\.cache\quotes_merged\TXF1_1min_merged_20261125.txt
python -m pytest -v -p no:cacheprovider tests/test_port_l1_v110.py tests/test_port_l2_v110.py tests/test_port_l3_v110.py tests/test_port_l4_v110.py tests/test_port_l5_v110.py tests/test_port_l6_v100.py
```
- 輸出：`pytest_port_L1-L6_20261127.txt`（28 passed，約 2 分鐘）；之後再加一條 5 分 K 防漂移考題，也通過。
- 舊考題重跑也通過：L2 v5.11、L4 v14.10、S16 v1.26、L6 v0.1.0／v0.2.0。
- 快測全套：486 passed、28 skipped；G0、G0b、G1、委託名稱檢查全過。

## 4. 新增／修改的檔案

- 組裝檔（改寫）：`txfcore/strategies/l1_trendlong_v110.py`、`l2_trendshort_v110.py`、`l4_consolshort_v110.py`、`l5_breakoutlong_v110.py`；新增 `l6_macrossshort_v100.py`
- 進場模組（新增）：`txfcore/modules/entries/atr_breakout_long.py`、`channel_crash_short.py`、`spring_short.py`、`box_legs_long.py`、`ma_cross_short.py`
- 出場模組（新增）：`txfcore/modules/exits/atr_trail_long.py`、`trend_chain_short.py`、`box_chain_short.py`、`two_leg_long.py`、`ma_cross_short_exit.py`
- 狀態與閘門（新增）：`txfcore/modules/gates/l1_bar_state.py`、`gates/l6_session.py`、`signals/l6_signals.py`、`signals/l6_engine.py`（L6 5 分撮合）、`signals/kb_patterns.py`（K 棒型態，從 S16 單檔搬出）
- 資料：`txfcore/types/bar5.py`（5 分 K 型別）、`txfcore/quotes/bars5.py`（5 分聚合）
- 考題：`tests/test_port_l1_v110.py`、`l2`、`l4`、`l5`、`l6_v100` 加結構考題；L6 加模組化逐筆考題與防漂移考題
- .txt 閱讀版：本資料夾（檔名 ＝ 路徑把 / 換成 _）

## 5. 已知例外（照實寫）

- **L1、L6 沒有用 `mc_compat`**：L1 是 IOG（盤中逐 tick），用 `signals/l1_iog_engine`；L6 用 `signals/l6_engine`（5 分 K，同根買停損＋買限價＋引擎停損）。兩份引擎都已逐筆對過 MC；11/23 的標準就已把 L1 列為已知風險。
- **舊單檔保留**：`l2_trendshort_v5_11.py`、`l4_consolshort_v14_10.py`、`s16_s_v1_26.py` 留給舊考題和 S16 研究腳本；上架用的是新組裝檔。
- **5 分 K 聚合有兩份**：`strategies/s16_s_v1_26.py` 和 `quotes/bars5.py`。分層規則不准策略層 import 報價層，所以 S16 研究單檔保留自己那份；考題 `test_bars5_copy_equals_s16_aggregate` 逐根比對兩份相同，防止漂移。
- 體檢、配置層等研究腳本的 L6 仍呼叫 S16 單檔（同一份交易結果，145 筆相同）。
