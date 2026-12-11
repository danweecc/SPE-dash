# Stops and removes the "SPE Dashboard" startup task. Run in an ADMIN PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\uninstall-autostart.ps1
$name = 'SPE Dashboard'
Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
# Stopping the task does not end the node child start-server.cmd launched. That child is the
# only node process started with the quoted full path, so match exactly that command line.
Get-CimInstance Win32_Process -Filter "Name='node.exe'" |
  Where-Object { $_.CommandLine -match '^"C:\\Program Files\\nodejs\\node\.exe"\s+server\.js\s*$' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "Stopped node PID $($_.ProcessId)" }
Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "Removed task '$name'."
