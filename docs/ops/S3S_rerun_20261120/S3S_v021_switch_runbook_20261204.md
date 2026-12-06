# S3_S v0.2.1 換版步驟（live_simulation，2026-12-04）

> 決定：`docs/decisions/S3S_v021_20261204.md`（Willy 12/4「換，給換版文件」）。
> 檔案：`strategies/live_simulation/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort.txt`（＝ .pla ＝ 研究版 v0.2.1，全 ASCII、CRLF，793 行）。
> 期限：2027-01-01 前換完。現在模擬盤上那版的假日表到這天失效。

## 換之前
1. 確認空手：S3_S 在圖上沒有部位；模擬帳戶如果有掛單或部位，先清掉。
   - 原因：編譯會重算歷史，持倉中換版會讓 MC 部位和帳戶不一致。
2. 推送：在筆電專案資料夾 `C:\Users\WILLY CHIU\Desktop\TXF1-Strategy-Lab` 跑 `push.bat`，讓 repo 和你要貼的檔案一致。

## 在 MC 換（跑 S3_S 模擬盤的那台電腦）
1. 打開 `strategies\live_simulation\S3_S_VolSqueezeShort\S3_S_VolSqueezeShort.txt`，全選、複製。
   - 那台沒有最新的 repo，就用 12/4 傳給你的 `S3_S_VolSqueezeShort_v0.2.1.txt`，內容完全相同。
2. PowerLanguage Editor 打開訊號 `STRATEGY_GEN_S3_VolSqueezeShort`，全選、刪掉舊碼。
3. 貼上，編譯。載入名不改。有錯誤就截圖給我，不要自己改。
4. 圖上 S3_S 按右鍵「格式化訊號」→「輸入」：應該只剩 33 個。逐一確認這 5 個值：

| 參數 | 應該是 |
|---|---|
| `BWPctile` | 55 |
| `SL_Pct` | 1.5 |
| `Regime_FastMA` | 60 |
| `Regime_SlowMA` | 160 |
| `Registry_Valid_Until` | **1271231**（舊值 1270101，一定要手動改） |

   - 圖上原本的值會保留，不會自動變成新預設，所以要逐一看。
5. 「格式化商品」確認資料序列：Data1 TXF1 1 分 K、Data2 TXF1 60 分 K、Data3 TXF1 **240 分 K**（不是日 K）。口數 2 口。

## 換完檢查
- 圖上紅字「HOLIDAY REGISTRY EXPIRES 1270101」消失。還在，代表 `Registry_Valid_Until` 沒改到。
- 跑一次回測，績效報告要和研究機相同（大台 2 口、滑價每口 1,000 口徑）：
  - 到 2026-11-20 為止 102 筆、淨利 4,137,600。
  - 11/21 到 12/3 沒有交易。
- 數字不同就先別讓它下單，把報表給我比對。
- 圖上沒有部位才算換完。
- 換完回我一句「換好了」，我記錄換版日期。

## 回退
- 把 `strategies/research/archive/live_sim_until_20261204/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort_v0.1.0.txt` 貼回去編譯。
- 輸入會變回 52 個：確認 `BWPctile` 55、`SL_Pct` 1.5、`Regime_FastMA`／`SlowMA` 60／160、`Registry_Valid_Until` 1270101。
- v0.1.0 的假日表到 2027-01-01 失效，回退只能撐到那天。
