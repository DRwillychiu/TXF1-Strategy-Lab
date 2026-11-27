# 六支上架策略的完整下單清單（2026-11-23，由 .pla 逐句解析）

> 來源：`strategies/live/<策略>/<策略>.pla`。程式：`tools/order_inventory.py`。「價位式子」是 .pla 原文的變數名。
> 同一個訊號名稱在 .pla 出現多句（不同條件分支）時各列一列。

## 一、單別統計（訊號名稱個數與各單別句數）

| 策略 | 操作週期 | 盤中下單 | 訊號名稱 | 進場市價 | 進場停損單 | 進場限價 | 出場市價 | 出場停損單 | 出場限價 | 引擎停損 |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 45 分 | 開（盤中逐筆） | 12 | 1 | 1 | 0 | 6 | 4 | 0 | 有 |
| L2 | 60 分 | 關 | 20 | 2 | 0 | 0 | 10 | 7 | 1 | 有 |
| L3 | 15 分 | 關 | 8 | 0 | 1 | 0 | 5 | 1 | 1 | 有 |
| L4 | 15 分 | 關 | 11 | 1 | 0 | 0 | 6 | 3 | 1 | 有 |
| L5 | 15 分 | 關 | 34 | 0 | 2 | 0 | 14 | 16 | 2 | 有 |
| L6 | 5 分 | 關 | 15 | 1 | 1 | 0 | 9 | 3 | 1 | 有 |

## 二、逐句清單

## L1 L1_TrendLong（12 句、12 個訊號名稱）

| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |
|---|---|---|---|---|---|---|---|
| TL_Entry | 進場 | 買進 | 市價單 | — | 全部 | — | 下一根 |
| TL_ReEntry | 進場 | 買進 | 停損單（觸價） | v_ReEntry_Price | 全部 | — | 下一根 |
| TL_SP_Gap | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| TL_SL_Gap | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| TL_SL | 出場 | 賣出 | 停損單（觸價） | Final_Exit_Price | 全部 | — | 下一根 |
| TL_SP | 出場 | 賣出 | 停損單（觸價） | Final_Exit_Price | 全部 | — | 下一根 |
| TL_TP | 出場 | 賣出 | 停損單（觸價） | Final_Exit_Price | 全部 | — | 下一根 |
| TL_TSL | 出場 | 賣出 | 停損單（觸價） | Final_Exit_Price | 全部 | — | 下一根 |
| TL_RegistryEnd | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| TL_Holiday | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| TL_Settlement | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| TL_Kill | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |

## L2 L2_TrendShort（20 句、20 個訊號名稱）

| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |
|---|---|---|---|---|---|---|---|
| TS_Entry | 進場 | 賣出放空 | 市價單 | — | 全部 | — | 下一根 |
| CR_Entry | 進場 | 賣出放空 | 市價單 | — | 全部 | — | 下一根 |
| TS_Kill | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_RegistryEnd | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_Holiday | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_Settlement | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CR_Time | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CR_Stop | 出場 | 買回 | 停損單（觸價） | v_Crash_Stop | 全部 | — | 下一根 |
| TS_WeeklyExit | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_StructureTP | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_TTP | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_StopProfit | 出場 | 買回 | 停損單（觸價） | stopProfitPrice | 全部 | — | 下一根 |
| TS_TSL_D | 出場 | 買回 | 停損單（觸價） | Active_SL | 全部 | — | 下一根 |
| TS_InitSL_D | 出場 | 買回 | 停損單（觸價） | Active_SL | 全部 | — | 下一根 |
| TS_TSL_N | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_InitSL_N | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| TS_SPTier | 出場 | 買回 | 停損單（觸價） | v_Tier_Px | 全部 | — | 下一根 |
| TS_LimitDn | 出場 | 買回 | 限價單 | v_LimDn_Px | 全部 | — | 下一根 |
| TS_Rebound | 出場 | 買回 | 停損單（觸價） | v_Reb_Line | 全部 | — | 下一根 |
| TS_HardSL | 出場 | 買回 | 停損單（觸價） | v_Hard_Stop_Px | 全部 | — | 下一根 |
| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |

## L3 L3_ConsolidationLong（8 句、8 個訊號名稱）

| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |
|---|---|---|---|---|---|---|---|
| CL_Entry | 進場 | 買進 | 停損單（觸價） | v_Entry_Px | 全部 | — | 下一根 |
| CL_TP | 出場 | 賣出 | 限價單 | v_Work_Target | 全部 | — | 下一根 |
| CL_SL | 出場 | 賣出 | 停損單（觸價） | v_Work_SL | 全部 | — | 下一根 |
| CL_BreakExit | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| CL_Kill | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| CL_RegistryEnd | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| CL_Holiday | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| CL_Settlement | 出場 | 賣出 | 市價單 | — | 全部 | — | 下一根 |
| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |

## L4 L4_ConsolidationShort（11 句、11 個訊號名稱）

| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |
|---|---|---|---|---|---|---|---|
| CS_Entry | 進場 | 賣出放空 | 市價單 | — | 全部 | — | 下一根 |
| CS_Kill | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CS_RegistryEnd | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CS_Holiday | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CS_Settlement | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CS_BreakExit | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CS_TimeExit | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| CS_TP1 | 出場 | 買回 | 限價單 | v_TP1_Px | 1 | — | 下一根 |
| CS_SP | 出場 | 買回 | 停損單（觸價） | v_Effective_Stop | 全部 | — | 下一根 |
| CS_BE | 出場 | 買回 | 停損單（觸價） | v_Effective_Stop | 全部 | — | 下一根 |
| CS_SL | 出場 | 買回 | 停損單（觸價） | v_Effective_Stop | 全部 | — | 下一根 |
| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |

## L5 L5_BreakoutLong（34 句、34 個訊號名稱）

| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |
|---|---|---|---|---|---|---|---|
| BL_Entry_Bot | 進場 | 買進 | 停損單（觸價） | v_Box_Btm | 全部 | — | 下一根 |
| BL_Entry_Mid | 進場 | 買進 | 停損單（觸價） | v_Mid_Line | 全部 | — | 下一根 |
| BL_Kill_Bot | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Bot | 下一根 |
| BL_Kill_Mid | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Mid | 下一根 |
| BL_RegistryEnd_Bot | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Bot | 下一根 |
| BL_RegistryEnd_Mid | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Mid | 下一根 |
| BL_Holiday_Bot | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Bot | 下一根 |
| BL_Holiday_Mid | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Mid | 下一根 |
| BL_Settlement_Bot | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Bot | 下一根 |
| BL_Settlement_Mid | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Mid | 下一根 |
| BL_TTMkt_Bot | 出場 | 賣出 | 市價單 | — | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_TTMkt_Mid | 出場 | 賣出 | 市價單 | — | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_TTrail_Bot | 出場 | 賣出 | 停損單（觸價） | v_TT_Stop | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_TTrail_Mid | 出場 | 賣出 | 停損單（觸價） | v_TT_Stop | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_TP_Bot | 出場 | 賣出 | 限價單 | v_TP_Bot_Use | v_ScaleOut_Size | BL_Entry_Bot | 下一根 |
| BL_TP_Mid | 出場 | 賣出 | 限價單 | v_TP_Mid_Use | v_ScaleOut_Size | BL_Entry_Mid | 下一根 |
| BL_SP1_Bot | 出場 | 賣出 | 停損單（觸價） | v_SP_Floor | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_SL_Bot | 出場 | 賣出 | 停損單（觸價） | v_Bot_Base_Stop | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_SP1_Mid | 出場 | 賣出 | 停損單（觸價） | v_SP_Floor | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_SL_Mid | 出場 | 賣出 | 停損單（觸價） | v_Mid_Base_Stop | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_TimeExit_Bot | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Bot | 下一根 |
| BL_TimeExit_Mid | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Mid | 下一根 |
| BL_Trail_Bot | 出場 | 賣出 | 停損單（觸價） | v_Dynamic_Stop | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_Trail_Mid | 出場 | 賣出 | 停損單（觸價） | v_Dynamic_Stop | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_SP2T_Bot | 出場 | 賣出 | 停損單（觸價） | v_SP_Floor | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_SP2T_Mid | 出場 | 賣出 | 停損單（觸價） | v_SP_Floor | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_BE2T_Bot | 出場 | 賣出 | 停損單（觸價） | EntryPrice | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_BE2T_Mid | 出場 | 賣出 | 停損單（觸價） | EntryPrice | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_SP2_Bot | 出場 | 賣出 | 停損單（觸價） | v_SP_Floor | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_SP2_Mid | 出場 | 賣出 | 停損單（觸價） | v_SP_Floor | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_BE2_Bot | 出場 | 賣出 | 停損單（觸價） | EntryPrice | CurrentContracts | BL_Entry_Bot | 下一根 |
| BL_BE2_Mid | 出場 | 賣出 | 停損單（觸價） | EntryPrice | CurrentContracts | BL_Entry_Mid | 下一根 |
| BL_BreakExit_Bot | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Bot | 下一根 |
| BL_BreakExit_Mid | 出場 | 賣出 | 市價單 | — | 全部 | BL_Entry_Mid | 下一根 |
| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |

## L6 L6_MACrossShort（15 句、15 個訊號名稱）

| 訊號名稱 | 進／出 | 動作 | 單別 | 價位式子 | 口數 | 綁哪條腿 | 何時生效 |
|---|---|---|---|---|---|---|---|
| SE_MA_DeathCross | 進場 | 賣出放空 | 市價單 | — | 全部 | — | 下一根 |
| SE_MA_ReEntry | 進場 | 賣出放空 | 停損單（觸價） | v_ReEntry_Price | 全部 | — | 下一根 |
| SX_MA_Kill | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_Registry | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_Holiday | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_Settlement | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_TailFlat | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_QuickStop_Loss | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_QuickStop_Time | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_Struct | 出場 | 買回 | 停損單（觸價） | v_BE_Stop_Level | 全部 | — | 下一根 |
| SX_MA_BE | 出場 | 買回 | 停損單（觸價） | v_BE_Stop_Level | 全部 | — | 下一根 |
| SX_MA_GoldenCross | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_TimeStop_Pct | 出場 | 買回 | 限價單 | v_M8_Target | 全部 | — | 下一根 |
| SX_MA_TimeStop | 出場 | 買回 | 市價單 | — | 全部 | — | 下一根 |
| SX_MA_SL | 出場 | 買回 | 停損單（觸價） | v_SL_Level | 全部 | — | 下一根 |
| Stop Loss | 跟著進場 | SetStopLoss | 引擎停損 | 進場價 ± 距離 | 全部（每口計） | — | 進場那一根 |

