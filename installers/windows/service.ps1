# Used by the server's Setup.exe (runs as admin):
#   install: register the "SPE Dashboard" scheduled task (at boot, as SYSTEM, no window,
#            restarted if it exits), allow the program through the firewall, start it.
#   stop:    stop the task and the program (before an upgrade replaces the exe).
#   remove:  stop it and remove the task and the firewall rule (uninstall).
param(
  [Parameter(Mandatory)][ValidateSet('install', 'stop', 'remove')][string]$Action,
  [string]$Exe,
  [string]$Config
)
$ErrorActionPreference = 'Stop'
$name = 'SPE Dashboard'
$rule = 'SPE Dashboard server'

function Stop-Server {
  if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
  }
  # The task may have started spe-server, or the old Node.js server (cmd.exe running
  # start-server.cmd -> node server.js); any other node.exe is left alone.
  foreach ($p in Get-CimInstance Win32_Process -Filter "Name='spe-server.exe' OR Name='node.exe'" -ErrorAction SilentlyContinue) {
    $ours = $p.Name -eq 'spe-server.exe'
    if (-not $ours -and $p.CommandLine -match 'server\.js') {
      $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" -ErrorAction SilentlyContinue
      $ours = $parent -and $parent.CommandLine -match 'start-server\.cmd'
    }
    if ($ours) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
  }
  Start-Sleep -Seconds 1
}

switch ($Action) {
  'stop' { Stop-Server }
  'remove' {
    Stop-Server
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  }
  'install' {
    Stop-Server
    $dir = Split-Path $Exe
    $taskAction = New-ScheduledTaskAction -Execute $Exe -Argument "--config `"$Config`"" -WorkingDirectory $dir
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $trigger.Delay = 'PT30S' # give USB serial drivers (and VSPE) a moment after boot
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
      -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
      -MultipleInstances IgnoreNew -StartWhenAvailable
    Register-ScheduledTask -TaskName $name -Action $taskAction -Trigger $trigger -Principal $principal `
      -Settings $settings -Description 'SPE Expert amplifier dashboard server (spe-server.exe)' -Force | Out-Null
    Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $rule -Direction Inbound -Program $Exe -Protocol TCP -Action Allow -Profile Any | Out-Null
    Start-ScheduledTask -TaskName $name
  }
}
