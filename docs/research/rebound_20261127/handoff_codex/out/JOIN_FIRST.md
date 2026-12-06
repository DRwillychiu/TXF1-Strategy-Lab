# 筆電第一步：把分割檔合回 zip（PowerShell）

5 個分割檔全部下載到「下載」資料夾後，一行一行貼：

```powershell
cd "$env:USERPROFILE\Downloads"
```

```powershell
cmd /c copy /b "TXF1_rebound_codex_20261130.zip.001+TXF1_rebound_codex_20261130.zip.002+TXF1_rebound_codex_20261130.zip.003" "TXF1_rebound_codex_20261130.zip"
```

```powershell
cmd /c copy /b "TXF1_rebound_data_20261130.zip.001+TXF1_rebound_data_20261130.zip.002" "TXF1_rebound_data_20261130.zip"
```

```powershell
Get-FileHash TXF1_rebound_*.zip -Algorithm SHA256 | Format-Table Hash, Path
```

預期的 Hash：

| 檔案 | SHA256 |
|---|---|
| TXF1_rebound_codex_20261130.zip | 817DEDC68EFB760EF6CB41ECA97E009B1047A8A8623152A7F30030676E38E496 |
| TXF1_rebound_data_20261130.zip | AAD331824828A2717503F5781E7AEC453C7B5614421A4D5A419EE6EDE8502AB1 |

對上之後解壓，到桌面的 `TXF1_rebound_codex`：

```powershell
Expand-Archive -Path "TXF1_rebound_codex_20261130.zip" -DestinationPath "$env:USERPROFILE\Desktop\TXF1_rebound_codex" -Force
```

```powershell
Expand-Archive -Path "TXF1_rebound_data_20261130.zip" -DestinationPath "$env:USERPROFILE\Desktop\TXF1_rebound_codex" -Force
```

接著照資料夾裡 `RUN_COMMANDS.md` 的第 2 步以後做：先跑 `verify_pkg.py` 檢查，再開 `codex`，最後貼 `CODEX_PROMPT.md`。
