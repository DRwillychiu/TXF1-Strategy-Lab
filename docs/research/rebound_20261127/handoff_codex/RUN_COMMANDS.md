# 筆電執行指令（PowerShell，一行一行貼）

## 1. 解壓到同一個資料夾
兩個 zip 放在「下載」資料夾，解壓到桌面的 `TXF1_rebound_codex`（兩個都解壓到同一個資料夾）：

```powershell
Expand-Archive -Path "$env:USERPROFILE\Downloads\TXF1_rebound_codex_20261130.zip" -DestinationPath "$env:USERPROFILE\Desktop\TXF1_rebound_codex" -Force
```

```powershell
Expand-Archive -Path "$env:USERPROFILE\Downloads\TXF1_rebound_data_20261130.zip" -DestinationPath "$env:USERPROFILE\Desktop\TXF1_rebound_codex" -Force
```

## 2. 進資料夾、檢查環境
```powershell
cd "$env:USERPROFILE\Desktop\TXF1_rebound_codex"
```

```powershell
python -I -X utf8 verify_pkg.py
```

預期輸出（7 行 OK，最後一行）：

```
OK   Python ≥ 3.10｜3.11.x
OK   套件 numpy／pandas／matplotlib｜...
OK   資料夾 scripts、docs、txfcore、ref
OK   1 分 K 資料 sha256｜050a904e7de918f6
OK   每個 .py 都有一致的 .py.txt｜...
OK   成本函式 cost_pts（TMF 手續費＋稅）｜3.20 點
OK   重現 45K 粗估（2018–24 筆數 310、多出 8.0）｜2018–24 筆數 310 ...
全部通過（共 7 項）
```

缺套件時：

```powershell
python -m pip install numpy==1.26.4 pandas==2.2.2 matplotlib==3.9.2
```

## 3. 開 Codex
```powershell
codex
```

開啟後，把 `CODEX_PROMPT.md` 裡「貼這段」的整段文字貼進去。

## 4. 獨立審查（另開一個 PowerShell 視窗）
```powershell
cd "$env:USERPROFILE\Desktop\TXF1_rebound_codex"; codex
```

貼 `REVIEW_PROMPT.md` 的內容，把 `<主題>` 換成「段數研究」「反彈前後」或「數據模型」，一個對話審一項。

## 5. 常用重跑指令（Codex 也會用）
```powershell
python -I -X utf8 scripts/research/rebound_20261127/sequence.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
```

```powershell
python -I -X utf8 scripts/research/rebound_20261127/fullmodel_a.py .cache/quotes_merged/TXF1_1min_merged_20261125.txt docs/research/rebound_20261127
```

```powershell
python -I -X utf8 scripts/research/rebound_20261127/phone_html.py docs/research/rebound_20261127
```

## 6. 做完帶回桌機
筆電做完後，把整個 `scripts\research\rebound_20261127` 和 `docs\research\rebound_20261127` 壓成 zip，帶回桌機蓋回 `Desktop\TXF1-Strategy-Lab` 的同名資料夾，再由你用 push.bat 推。

```powershell
Compress-Archive -Path "scripts\research\rebound_20261127","docs\research\rebound_20261127" -DestinationPath "$env:USERPROFILE\Desktop\rebound_back_$(Get-Date -Format yyyyMMdd_HHmm).zip"
```
