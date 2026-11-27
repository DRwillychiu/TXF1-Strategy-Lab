# S3_S 波動率壓縮空 — MC 重跑單（2026-11-20）

## 要跑的檔
`C:\Users\WILLY CHIU\Desktop\TXF1-Strategy-Lab\docs\ops\S3S_rerun_20261120\S3_S_VolSqueezeShort_v196_rerun.txt`
- 和 `strategies/live_simulation/S3_S_VolSqueezeShort/S3_S_VolSqueezeShort.pla` 內容相同，只換成 CRLF，全 ASCII，共 1,145 行
- 請用 .txt 複製貼上，不要雙擊 .pla
- 假日表到 2027-01-01（`Registry_Valid_Until = 1270101`），跑到 11/20 不受影響

## 步驟（MC12 研究機）
1. PowerLanguage Editor → 新增訊號，名稱 `S3_S_VolSqueezeShort_rerun1120`（用新名字，不動舊的）→ 貼上 → 編譯。編譯錯誤請截圖給我，不要自己改。
2. 開一張圖，三個資料序列：
   - Data1 = TXF1 1 分
   - Data2 = TXF1 60 分
   - Data3 = TXF1 日 K
3. 策略設定和 7/28 那份報表相同：
   - 2 口
   - 滑價每口 1,000
   - 手續費 0
   - 原始資本 2,000,000
   - MaxBarsBack 1000
   - 盤中下單（IOG）關閉
4. 資料範圍：從 2019-05 起（和 7/28 那份一樣），到 2026-11-20 最新。參數全部用預設值，不要改。
5. 匯出含交易明細的回測報表（.xls），放到 Downloads，告訴我檔名。

## 預期（用來核對）
- 2026-07-25 以前的交易要和 7/28 報表完全相同：67 筆，首筆 2019-05-23 09:46 進場、10305，淨利 854,800（大台 2 口）。
- 不同就先停，我來查是程式還是資料的差異。

## 拿到報表後 Claude 做的事
```
python -I scripts/research/s3s_rerun_20261120/s3s_eval.py <新報表.xls> docs/ops/S3S_rerun_20261120/MC_L6_v100_20261120.xls docs/ops/portfolio_20261120/MC_portfolio_report_20261120.xls docs/ops/S3S_rerun_20261120/S3S_eval_20261120.md docs/ops/S3S_rerun_20261120/MC_S3S_20260728.xls
```
依 `S3S_eval_criteria_20261120.md` 判定。
