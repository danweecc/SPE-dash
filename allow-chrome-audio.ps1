# Lets Chrome play the dashboard's audio alerts without a click first, by adding the
# dashboard to Chrome's AutoplayAllowlist policy (machine-wide, this PC only).
# Run in an ADMIN PowerShell, then fully restart Chrome:
#   powershell -ExecutionPolicy Bypass -File .\allow-chrome-audio.ps1
# Undo:
#   powershell -ExecutionPolicy Bypass -File .\allow-chrome-audio.ps1 -Remove
# Check: chrome://policy should list AutoplayAllowlist. Chrome's settings page will say
# "Managed by your organization" while any Chrome policy is set.
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$key = 'HKLM:\SOFTWARE\Policies\Google\Chrome\AutoplayAllowlist'
$urls = @('http://localhost:8080', 'http://127.0.0.1:8080')

if ($Remove) {
  if (Test-Path $key) {
    $props = Get-ItemProperty $key
    foreach ($p in $props.PSObject.Properties | Where-Object { $_.Name -match '^\d+$' }) {
      if ($urls -contains $p.Value) { Remove-ItemProperty $key -Name $p.Name; Write-Host "Removed $($p.Value)" }
    }
    # Drop the key (and the empty Chrome policy key) if nothing else is in them.
    if (-not ((Get-Item $key).Property)) { Remove-Item $key }
    $parent = Split-Path $key
    if ((Test-Path $parent) -and -not (Get-ChildItem $parent) -and -not ((Get-Item $parent).Property)) { Remove-Item $parent }
  }
  Write-Host 'Done. Restart Chrome.'
  return
}

New-Item -Path $key -Force | Out-Null
$existing = (Get-ItemProperty $key).PSObject.Properties | Where-Object { $_.Name -match '^\d+$' }
$next = 1 + (@($existing | ForEach-Object { [int]$_.Name }) + 0 | Measure-Object -Maximum).Maximum
foreach ($u in $urls) {
  if ($existing.Value -contains $u) { Write-Host "Already allowed: $u"; continue }
  New-ItemProperty -Path $key -Name "$next" -Value $u -PropertyType String | Out-Null
  Write-Host "Allowed: $u"
  $next++
}
Write-Host 'Done. Fully restart Chrome (close all windows, including the dashboard app), then check chrome://policy.'
