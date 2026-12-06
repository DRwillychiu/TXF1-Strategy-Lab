# 檔名改成 ASCII（2026-12-04）

- 起因：`tests/test_txfcore.py::test_no_non_ascii_filenames_in_repo` 不過（Windows tar 解不開中文檔名），擋住 push.bat。S3_S 對話回報。
- 只改檔名與資料夾名，內容不動（下表雜湊改名前後相同）。
- 會跑的程式改了路徑（.py 與 .py.txt 同步）：hammer_v010_opt.py、hammer_v011_inst_review.py、hammer_v011_inst_review_lookahead.py、hammer_v011_inst_review_numbers.py、hammer_v011_inst_review_trials.py。
- 已產生的結果檔（inst_review/B6_trials.csv、B7_plateau.csv、B7_universe.csv、F17_governance.csv、HAMMER_V010_OPT_SUMMARY_20261203.csv）和舊文件內文照舊不改，裡面的舊名照下表對應。

| 舊名 | 新名 | SHA-256（檔案）或項目數（資料夾） |
|---|---|---|
| `docs/research/rebound_20261127/HAMMER_V010_OPT_A_放量與跌幅_20261203.csv` | `docs/research/rebound_20261127/HAMMER_V010_OPT_A_vol_drop_20261203.csv` | fcd4944c9960af2f444be579ab172f90a0d4fede6a5572bc7667d3e635b953bb |
| `docs/research/rebound_20261127/hammer_v010/opt/A_放量與跌幅` | `docs/research/rebound_20261127/hammer_v010/opt/A_vol_drop` | 資料夾，432 個項目 |
| `docs/research/rebound_20261127/HAMMER_V010_OPT_B_槌子形狀_20261203.csv` | `docs/research/rebound_20261127/HAMMER_V010_OPT_B_hammer_shape_20261203.csv` | 342a6dc50781955f10d8cd65bc8c8c17b4bae6dd167b21d9a34e034164684e27 |
| `docs/research/rebound_20261127/hammer_v010/opt/B_槌子形狀` | `docs/research/rebound_20261127/hammer_v010/opt/B_hammer_shape` | 資料夾，480 個項目 |
| `docs/research/rebound_20261127/HAMMER_V010_OPT_C_趨勢_20261203.csv` | `docs/research/rebound_20261127/HAMMER_V010_OPT_C_trend_20261203.csv` | 76eff3d987713d2bd4e430021fdfad90bbb1ff398814720cf56abe97b78225c3 |
| `docs/research/rebound_20261127/hammer_v010/opt/C_趨勢` | `docs/research/rebound_20261127/hammer_v010/opt/C_trend` | 資料夾，240 個項目 |
| `docs/research/rebound_20261127/HAMMER_V010_OPT_D_停損停利_20261203.csv` | `docs/research/rebound_20261127/HAMMER_V010_OPT_D_stop_target_20261203.csv` | 3cfc59c5174e50e914059a0691ab094b54026e24cf5ccc45fd4732527c546da4 |
| `docs/research/rebound_20261127/hammer_v010/opt/D_停損停利` | `docs/research/rebound_20261127/hammer_v010/opt/D_stop_target` | 資料夾，1764 個項目 |
| `docs/research/rebound_20261127/HAMMER_V010_OPT_E_第二口_20261203.csv` | `docs/research/rebound_20261127/HAMMER_V010_OPT_E_second_lot_20261203.csv` | e0ad81ca840fe9adf2fc1046d295c2993eded9868d95c1ab53e94f52dcf49045 |
| `docs/research/rebound_20261127/hammer_v010/opt/E_第二口` | `docs/research/rebound_20261127/hammer_v010/opt/E_second_lot` | 資料夾，44 個項目 |
| `docs/research/rebound_20261127/mc_reports/20261203_2138_MC參數回到預設值_等於v0.0.9支撐開.xls` | `docs/research/rebound_20261127/mc_reports/20261203_2138_mc_default_params_eq_v0.0.9_support_on.xls` | 6cd56664a7c1faa15ffc75d9a8051f1e227a61c377fcd71e0af360015161dd29 |
| `docs/research/rebound_20261127/mc_reports/20261203_2153_v0.0.11_frozen_72組.xls` | `docs/research/rebound_20261127/mc_reports/20261203_2153_v0.0.11_frozen_72trades.xls` | c659d0526cf6f9fb1ecc4f8e89d8cdd67a576836b20aaf17c8a73afd5cfc5e94 |
