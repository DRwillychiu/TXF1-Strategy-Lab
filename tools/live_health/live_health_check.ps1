# live_health_check.ps1 -- 實盤機健康檢查（唯讀：只讀設定與狀態，不改任何東西）
# 對應：事前驗屍第 3 項「停損只存在本機」、第三節第 4 項「實盤機健康檢查表」（docs/ops/live_premortem_20261204/）
# 用法（在實盤機的 PowerShell，評估期內每週一次，收盤後跑）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\tools\live_health\live_health_check.ps1"
# 輸出：畫面＋桌面 live_health_yyyyMMdd_HHmm.txt。全部通過結束碼 0，有不通過 1。
# 唯讀保證：tests/test_live_health_readonly.py 會掃描本檔，出現改設定、重開機、停程式、排程、上傳的指令就失敗。
param(
  [string]$BrokerHost = 'itrade.kgi.com.tw',   # 下單大師用的凱基 TradeCom 主機（同 tools/order_monitor/kgi_probe_readonly.ps1）
  [int]$BrokerPort = 8000,
  [string]$TimeServer = 'time.stdtime.gov.tw',  # 國家時間與頻率標準實驗室
  [int]$MinFreeGB = 20,
  [string]$EvalEnd = '2027-01-06',              # 評估期結束隔天：更新要暫停到這天之後
  [string]$OutDir = [Environment]::GetFolderPath('Desktop')
)
$ErrorActionPreference = 'Continue'
$now = Get-Date
$rows = New-Object System.Collections.Generic.List[object]
function Add-Row([string]$name, $ok, [string]$detail, [string]$fix = '') {
  $rows.Add([pscustomobject]@{ Name = $name; OK = $ok; Detail = $detail; Fix = $fix })
}

# 1. Windows 更新：有沒有等著重開機
$pending = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
           (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')
Add-Row 'Windows 更新：沒有等著重開機' (-not $pending) $(if ($pending) { '有更新等著重開機，Windows 可能自己挑時間重開' } else { '沒有' }) '收盤後（13:45–15:00）或週末手動重開一次'

# 2. Windows 更新：暫停到評估期之後
$ux = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings' -ErrorAction SilentlyContinue
$pauseOk = $false; $pauseTxt = '沒有暫停'
if ($ux -and $ux.PauseUpdatesExpiryTime) {
  try {
    $pe = [datetime]::Parse($ux.PauseUpdatesExpiryTime, [Globalization.CultureInfo]::InvariantCulture).ToLocalTime()
    $pauseOk = $pe -ge [datetime]::ParseExact($EvalEnd, 'yyyy-MM-dd', $null)
    $pauseTxt = if ($pe -lt $now) { "暫停已在 $($pe.ToString('yyyy-MM-dd')) 到期" } else { "暫停到 $($pe.ToString('yyyy-MM-dd'))" }
  } catch { $pauseTxt = "讀不懂暫停日期：$($ux.PauseUpdatesExpiryTime)" }
}
Add-Row "Windows 更新：暫停到 $EvalEnd 之後" $pauseOk $pauseTxt '設定 → Windows Update → 暫停更新，選最長（5 週）'

# 3. 使用時段（資訊）：最多 18 小時，蓋不住日盤＋夜盤
if ($ux -and $null -ne $ux.ActiveHoursStart) {
  Add-Row '使用時段（資訊）' $null ('{0}:00 到 {1}:00；最多 18 小時，蓋不住日盤＋夜盤，所以主要靠暫停更新' -f $ux.ActiveHoursStart, $ux.ActiveHoursEnd)
}

# 4. 電源：插電時不睡眠、不休眠（powercfg 只查詢）
function Get-AcIndex([string]$setting) {
  $line = powercfg /query SCHEME_CURRENT SUB_SLEEP $setting | Where-Object { $_ -match 'AC' -and $_ -match '0x[0-9a-fA-F]+' } | Select-Object -First 1
  if ($line -match '(0x[0-9a-fA-F]+)\s*$') { return [Convert]::ToInt64($Matches[1], 16) }
  return $null
}
$sleep = Get-AcIndex 'STANDBYIDLE'
Add-Row '電源：插電時不睡眠' ($sleep -eq 0) $(if ($null -eq $sleep) { '讀不到' } elseif ($sleep -eq 0) { '永不睡眠' } else { "閒置 $([int]($sleep / 60)) 分鐘後睡眠" }) '設定 → 系統 → 電源 → 插電時的睡眠改「永不」'
$hib = Get-AcIndex 'HIBERNATEIDLE'
if ($null -eq $hib) {
  Add-Row '電源：插電時不休眠' $null '讀不到（休眠可能已整個關閉）'
} else {
  Add-Row '電源：插電時不休眠' ($hib -eq 0) $(if ($hib -eq 0) { '永不休眠' } else { "閒置 $([int]($hib / 60)) 分鐘後休眠" }) '控制台 → 電源選項 → 變更計畫設定 → 進階 → 休眠改「永不」'
}

# 5. 停電保護：UPS 接 USB 線後，Windows 會把它當成電池
$bat = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
Add-Row '停電保護：偵測到 UPS 或電池' ($null -ne $bat) $(if ($bat) { "$($bat.Name)，電量 $($bat.EstimatedChargeRemaining)%" } else { '沒有偵測到（UPS 沒接 USB 線也會這樣）' }) '接 UPS，並把 UPS 的 USB 線接到電腦'

# 6. 程式在跑：MC、下單大師
foreach ($p in @(@('MultiCharts', @('MultiCharts64', 'MultiCharts')), @('下單大師', @('OrderMaster64', 'OrderMaster')))) {
  $proc = Get-Process -Name $p[1] -ErrorAction SilentlyContinue | Select-Object -First 1
  $d = '沒有在跑'
  if ($proc) {
    $d = "執行中（$($proc.ProcessName)）"
    try { $d = "執行中（$($proc.ProcessName)，$($proc.StartTime.ToString('MM-dd HH:mm')) 開的）" } catch { }
  }
  Add-Row "$($p[0]) 在跑" ($null -ne $proc) $d "打開 $($p[0])"
}

# 7. 時鐘：下單大師自動轉倉、MC 的收盤時間都看電腦時鐘（w32tm 只量差距，不改時間）
$off = $null
$sc = w32tm /stripchart /computer:$TimeServer /dataonly /samples:1 2>$null
foreach ($l in $sc) { if ($l -match ',\s*([+-]?\d+\.\d+)s') { $off = [double]$Matches[1] } }
Add-Row '時鐘：和標準時間差 1 秒內' ($null -ne $off -and [math]::Abs($off) -le 1) $(if ($null -eq $off) { "連不到 $TimeServer" } else { '差 {0:+0.000;-0.000} 秒' -f $off }) '設定 → 時間與語言 → 日期和時間 → 立即同步'

# 8. 網路：連得到凱基下單主機（只建立連線就關掉，不登入、不送資料）
$tcpOk = $false
try {
  $c = New-Object System.Net.Sockets.TcpClient
  $iar = $c.BeginConnect($BrokerHost, $BrokerPort, $null, $null)
  $tcpOk = $iar.AsyncWaitHandle.WaitOne(3000) -and $c.Connected
  $c.Close()
} catch { $tcpOk = $false }
Add-Row "網路：連得到凱基下單主機 ${BrokerHost}:$BrokerPort" $tcpOk $(if ($tcpOk) { '連得上（只測連線，沒有登入）' } else { '3 秒內連不上' }) '檢查網路線和路由器；考慮手機熱點當備援'

# 9. 備援網路（資訊）
$up = @(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' })
Add-Row '網路：連線中的網路卡（資訊）' $null ('{0} 張：{1}' -f $up.Count, (($up | ForEach-Object { $_.Name }) -join '、'))

# 10. 磁碟
$free = [math]::Round((Get-PSDrive C).Free / 1GB, 1)
Add-Row "磁碟：C 槽剩 $MinFreeGB GB 以上" ($free -ge $MinFreeGB) "剩 $free GB" '清理下載資料夾和舊的 MC 匯出檔'

# 11. 上次開機（資訊）
$boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
Add-Row '上次開機（資訊）' $null ('{0}（已開 {1:N1} 天）' -f $boot.ToString('yyyy-MM-dd HH:mm'), ($now - $boot).TotalDays)

# 程式讀不到、要看畫面確認的項目（事前驗屍第三節第 4 項）
$manual = @(
  'MC：每張實盤圖（L1、L2、L3、L4、L6）的委託輸出路徑、倍數、口數上限',
  'MC 自動交易：委託被拒 3 次就停止自動交易',
  'MC 自動交易：沒收到委託最終狀態就停止自動交易',
  '下單大師：執行中的版本和位置（11/20 是 v4.0.0120）、回補單設「只平倉」'
)

$ng = @($rows | Where-Object { $_.OK -eq $false }).Count
$lines = New-Object System.Collections.Generic.List[string]
$lines.Add(('實盤機健康檢查 {0}｜{1}｜不通過 {2} 項' -f $now.ToString('yyyy-MM-dd HH:mm'), $env:COMPUTERNAME, $ng))
foreach ($r in $rows) {
  $tag = if ($r.OK -eq $true) { 'OK' } elseif ($r.OK -eq $false) { 'NG' } else { '--' }
  $s = "[$tag] $($r.Name)：$($r.Detail)"
  if ($r.OK -eq $false -and $r.Fix) { $s += " → $($r.Fix)" }
  $lines.Add($s)
}
$lines.Add('要你看畫面確認（程式讀不到）：')
foreach ($m in $manual) { $lines.Add("[  ] $m") }
$out = Join-Path $OutDir ('live_health_{0}.txt' -f $now.ToString('yyyyMMdd_HHmm'))
$lines | Out-File -FilePath $out -Encoding utf8
$lines | ForEach-Object { Write-Host $_ }
Write-Host "已存：$out"
exit ([int]($ng -gt 0))
