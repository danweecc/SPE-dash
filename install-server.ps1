# Registers the "SPE Dashboard" scheduled task to run spe-server.exe (the Rust server, no
# Node.js needed): at boot (before login), as SYSTEM, no window, restarted every minute if it
# exits. Replaces the Node.js task of the same name; to go back, run install-autostart.ps1.
# Also allows the program through Windows Firewall so other PCs and the Mac can connect.
# Run in an ADMIN PowerShell:  powershell -ExecutionPolicy Bypass -File .\install-server.ps1
$ErrorActionPreference = 'Stop'
$name = 'SPE Dashboard'
$exe = Join-Path $PSScriptRoot 'spe-server.exe'
if (-not (Test-Path $exe)) { throw "Missing $exe (build it with server\build.cmd)" }

if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
  Write-Host "Stopping the current '$name' task..."
  Stop-ScheduledTask -TaskName $name
  Start-Sleep -Seconds 2
}

# A build made while the server was running (server\build.cmd) waits as spe-server.new.exe.
$new = Join-Path $PSScriptRoot 'spe-server.new.exe'
if (Test-Path $new) {
  for ($i = 0; ; $i++) {
    try { Move-Item $new $exe -Force -ErrorAction Stop; Write-Host 'Installed the new build (spe-server.new.exe).'; break }
    catch { if ($i -ge 10) { throw "Cannot replace ${exe}: $_" }; Start-Sleep -Milliseconds 500 }
  }
}

$port = 8080
$cfg =Join-Path $PSScriptRoot 'config.json'
if (Test-Path $cfg) { $c = Get-Content $cfg -Raw | ConvertFrom-Json; if ($c.httpPort) { $port = $c.httpPort } }
$busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
# The old task ran cmd.exe -> node server.js; stopping the task can leave that node running.
foreach ($c in @($busy)) {
  $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)" -ErrorAction SilentlyContinue
  if ($p -and $p.Name -eq 'node.exe' -and $p.CommandLine -match 'server\.js') {
    Write-Host "Stopping the old Node server (PID $($p.ProcessId))..."
    Stop-Process -Id $p.ProcessId -Force
  }
}
for ($i = 0; $i -lt 10 -and $busy; $i++) {
  Start-Sleep -Milliseconds 500
  $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
}
if ($busy) {
  $p = Get-Process -Id $busy[0].OwningProcess -ErrorAction SilentlyContinue
  throw "Port $port is still in use by $($p.ProcessName) (PID $($busy[0].OwningProcess)). Stop it, then run this again."
}

$action = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT30S' # give USB serial drivers a moment after boot
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal `
  -Settings $settings -Description 'SPE Expert amplifier dashboard (spe-server.exe)' -Force | Out-Null

$rule = 'SPE Dashboard server'
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule -Direction Inbound -Program $exe -Protocol TCP -Action Allow -Profile Any | Out-Null
  Write-Host "Added firewall rule '$rule'."
}

Write-Host "Registered task '$name'. Starting it now..."
Start-ScheduledTask -TaskName $name
Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $name | Select-Object TaskName, State

try {
  $s = Invoke-RestMethod "http://localhost:$port/api/status" -TimeoutSec 5
  Write-Host "Server answers on port ${port}: amp online = $($s.online), serial port $($s.serialPort)"
} catch { Write-Host "No answer on port $port yet; see $PSScriptRoot\logs\server.log" }
Write-Host "Dashboard: http://localhost:$port   Log: $PSScriptRoot\logs\server.log"
