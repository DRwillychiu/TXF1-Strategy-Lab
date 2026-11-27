# S3_S v0.1.0 換版步驟（live_simulation，2026-11-21）

> 決定：`docs/decisions/S3S_v010_20261121.md`（Willy 11/21「換，給換版文件」）。
> 檔案：`strategies/live_simulation/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort.txt`（＝ .pla，全 ASCII、CRLF，1,162 行）

## 換之前
1. **確認空手**：S3_S 在圖上沒有部位。如果模擬帳戶有掛單或部位，也先清掉。
   - 編譯會重算歷史，持倉中換版會讓 MC 部位和帳戶不一致。
2. 推送：先在專案資料夾跑 `push.bat`，讓 repo 和你要貼的檔案一致。

## 在 MC 換（跑 S3_S 模擬的那台）
1. 打開訊號 `STRATEGY_GEN_S3_VolSqueezeShort`，全選刪掉舊碼。
2. 貼上 `S3_S_VolSqueezeShort.txt` 全文，編譯。載入名不改。
3. 打開圖上 S3_S 的「格式化訊號」→「輸入」，確認這 4 個值（其他照預設）：

| 參數 | 應該是 | 舊版預設 |
|---|---|---|
| `BWPctile` | **55** | 40 |
| `SL_Pct` | **1.5** | 0 |
| `Regime_FastMA` | **60** | 15 |
| `Regime_SlowMA` | **160** | 40 |

   - 圖上原本的值會保留，不會自動變成新預設，所以要逐一看。
   - **如果圖上的 `Regime_FastMA`／`Regime_SlowMA` 是 15／40**，代表這台和研究機設定不同，先停下來告訴我。所有 MC 報表都是 60／160。
4. 圖的資料序列不變，但要確認 Data3 的週期（「格式化商品」）：

| 序列 | 應該是 |
|---|---|
| Data1 | TXF1 1 分 K |
| Data2 | TXF1 60 分 K |
| Data3 | TXF1 **240 分 K**（不是日 K） |

   - 程式註解一直寫 Data3 是日 K，但這台電腦的範本 `Multichart_9/模板/波動率壓縮_空.wsp` 是 240 分 K。60／160 根 240 分 K 約等於 13／34 個交易日。
   - 如果模擬那台的 Data3 是日 K、均線又是 60／160，大環境就變成 60 日÷160 日，和回測不同。這時先停下來告訴我。
   - 口數 2 口。

## 換完檢查
- 跑一次回測，績效報告要和研究機相同：
  - 102 筆、淨利 4,137,600（大台 2 口、滑價每口 1,000 口徑）。
  - 最後一筆：2026-11-20 21:23 出場。
- 數字不同就先別讓它下單，把報表給我比對。
- 圖上沒有部位才算換完。報表結尾不該有未平倉部位。

## 回退
- 把 `strategies/research/archive/live_sim_until_20261121/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort_v1.9.6.txt` 貼回去編譯。
- 4 個參數改回 40／0／60／160。60／160 是 7 月起圖上的值。

## 11/21 已查（這台電腦的 MC 範本，不是模擬盤那台）
- 檔案：`Desktop/Multichart_9/模板/波動率壓縮_空.wsp`（11/20 22:57 存檔；資料來源 ASCII Mapping，是回測用的圖）。
- 讀到的值：
  - 資料序列：Data1 1 分 K、Data2 60 分 K、**Data3 240 分 K**。
  - `Regime_FastMA` 60、`Regime_SlowMA` 160。
  - `BWPctile` 40、`BWLookback` 120、`Thrust_Margin_ATR` 0.15。
  - 兩個大環境開關都是 true。
- 這份範本只有 51 個 inputs，沒有 `SL_Pct`，代表裡面存的是 8/4 以前的舊訊號。換上 v0.1.0 後會多出 `SL_Pct`，要確認它是 1.5。
- 模擬盤那台：Willy 11/21 確認 Data3 也是 **240 分 K**，和回測相同，可以換版。
