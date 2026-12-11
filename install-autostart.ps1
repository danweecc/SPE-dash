# Registers the "SPE Dashboard" scheduled task: starts the server at boot (before login),
# as SYSTEM, with no window, and restarts it every minute if it exits.
# Run in an ADMIN PowerShell:  powershell -ExecutionPolicy Bypass -File .\install-autostart.ps1
$ErrorActionPreference = 'Stop'
$name = 'SPE Dashboard'
$launcher = Join-Path $PSScriptRoot 'start-server.cmd'
if (-not (Test-Path $launcher)) { throw "Missing $launcher" }

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$launcher`"" -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT30S' # give USB serial drivers a moment after boot
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -MultipleInstances IgnoreNew -StartWhenAvailable

Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal `
  -Settings $settings -Description 'SPE Expert amplifier web dashboard (SPE-dash\server.js)' -Force | Out-Null
Write-Host "Registered task '$name'. Starting it now..."
Start-ScheduledTask -TaskName $name
Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $name | Select-Object TaskName, State
Write-Host "Dashboard: http://localhost:8080   Log: $PSScriptRoot\logs\server.log"
