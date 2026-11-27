# L1–L6 轉成 Python：完成定義（2026-11-23 寫死，期限 2026-11-27）

> Willy 11/23 原話：「絕對要在11/27前，完整把L1-L6的策略轉換成python程式碼。」
> 本檔在動手前寫死，結果出來後不改。

## 完成定義（每支都要過，6／6 才算完成）
1. 程式放在 `txfcore/strategies/`，只組裝；規則在 `txfcore/modules/`，參數在 `config/strategies/<策略>_v1.1.0.toml`（L6 用 v1.0.0），載入時自動比對 .pla 預設值。成交一律用 `txfcore/profiles/mc_compat.py`。
2. 對象是**現在上架版**（`docs/LIVE_VERSIONS.md` §1）：L1 V1.1.0、L2 V1.1.0、L3 V1.1.0、L4 V1.1.0、L5 V1.1.0、L6 v1.0.0。
3. 答案卷是 Willy 11/22 匯出的 MC 報表（資料到 2026-11-21 05:00）：
   - L1 `docs/ops/L1_mc_check_20261122/MC_L1_v1.1.0_report_20261122.xls`
   - L2 `docs/ops/L2_v512_mccheck_20261122/MC_L2_TrendShort_v1.1.0_20261122.xlsx`
   - L3 `docs/ops/L3_v110_check_20261122/MC_L3_v110_20261122.xls`
   - L4 `docs/ops/L4_v110_mc_check_20261122/MC_L4_v1.1.0_20261122.xls`
   - L5 `docs/ops/L5_v110_mc_20261122/MC_L5_v110_20261122.xlsx`
   - L6 `docs/ops/account_dd_20261122/MC_L6_v1.0.0_20261122.xls`
4. **通過＝逐筆完全相同**：筆數、每筆進場／出場時間、訊號名稱、價格、口數都相同，總淨利相同。差 1 筆就不算通過。
5. 每支一個考題 `tests/test_port_<策略>_v110.py`（需 `TXF1_MIN_DATA`），實際執行並附輸出。
6. 每支附 .txt 閱讀版。

## 已知風險（先講清楚，不算例外）
- **L1 是唯一 IOG＝true**：盤中逐 tick 下單。Python 要先確認 MC 報表是用什麼粒度回測（每根 4 價或 1 分 K 放大），照同樣粒度模擬。對不上的原因若是 MC 回測本身的粒度，寫明並停下來問。
- **多單方向的進位與限價進場成本還沒實證**（專案規則）：L3、L5、L1 移植前先用 MC 報表驗這一項。
- 現有舊移植（L1 v3.2、L3 v15.1、L5 v19.9）版本落後，只當起點，不當答案。

## 不在範圍內
- 不改任何策略邏輯或參數；不接下單；不碰 `strategies/live/`。
- 對不上時只回報原因，不為了對上而改 .pla 的行為定義。
