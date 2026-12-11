# Runs the dashboard's Chrome for as long as this script runs, for programs that start the
# dashboard and close it at the end of a session. Two ways to start it:
#   - directly (no cmd.exe needed). Program: powershell.exe, parameters:
#       -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "<path>\app-session.ps1"
#     It then works out Chrome's path, the switches and the saved window size itself,
#     and logs to %TEMP%\spe-dash-session.log.
#   - "app.bat session", which passes -Chrome and -ChromeArgs.
# Either way:
#  - Chrome is started inside a Windows job object set to "kill on close". However this
#    script ends, even if it is killed outright or its console window is closed, Windows
#    closes the job and Chrome with it.
#  - If the program that started this script (its parent process) exits, Chrome's window
#    is closed normally first.
#  - If you close the Chrome window, this script ends too.
param(
  [string]$Chrome,
  [string]$ChromeArgs,
  [string]$Url,   # default: first line of server-url.txt next to this file, else this PC (see app.bat)
  [string]$ProfileDir = (Join-Path $env:LOCALAPPDATA 'SPE-dash-chrome'),
  [string]$ProfileMatch = 'SPE-dash-chrome'
)
$ErrorActionPreference = 'Stop'
if (-not $Url) {
  $f = Join-Path $PSScriptRoot 'server-url.txt'
  $Url = if (Test-Path $f) { (Get-Content $f -TotalCount 1).Trim() } else { 'http://localhost:8080' }
}

$standalone = -not $ChromeArgs
$logFile = Join-Path $env:TEMP 'spe-dash-session.log'
if ($standalone) { Set-Content $logFile "$(Get-Date)  app-session.ps1 started directly ($PSCommandPath)" }
function Say($m) {
  $line = '{0:HH:mm:ss.fff}  {1}' -f (Get-Date), $m
  if ($standalone) { Add-Content $logFile $line } else { Write-Output $line }  # app.bat logs stdout
}
trap { Say "ERROR: $_"; exit 1 }

if ($standalone) {
  # Same settings as app.bat.
  $Chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $Chrome) { throw 'chrome.exe not found' }
  $size = '520,520'; $pos = ''   # first-time defaults
  try {
    $saved = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "$Url/api/window/$env:COMPUTERNAME").Content
    if ($saved -match '^(\d+,\d+);(-?\d+,-?\d+)$') { $size = $Matches[1]; $pos = $Matches[2] }
  } catch { Say "no saved window size ($($_.Exception.Message))" }
  $ChromeArgs = "--user-data-dir=`"$ProfileDir`" --autoplay-policy=no-user-gesture-required --no-proxy-server --no-first-run --no-default-browser-check --window-size=$size" +
    $(if ($pos) { " --window-position=$pos" } else { '' }) + " --app=$Url/?win=$env:COMPUTERNAME"
  Say "chrome:  $Chrome"
  Say "args:    $ChromeArgs"
}

function Get-ProfileChrome([switch]$MainOnly) {
  Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object {
    $_.CommandLine -match [regex]::Escape($ProfileMatch) -and (-not $MainOnly -or $_.CommandLine -notmatch '--type=') }
}
function Close-ProfileChrome {
  # Polite close (WM_CLOSE, as if the X button was clicked), then force after 5 s.
  foreach ($p in Get-ProfileChrome -MainOnly) { taskkill /PID $p.ProcessId > $null 2>&1 }
  for ($i = 0; $i -lt 20 -and (Get-ProfileChrome); $i++) { Start-Sleep -Milliseconds 250 }
  Get-ProfileChrome | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

# A Chrome already running this profile would take over the new window and keep running
# outside our control, so close it first.
Say "helper started (PowerShell $($PSVersionTable.PSVersion), language mode $($ExecutionContext.SessionState.LanguageMode))"
Close-ProfileChrome
Say 'earlier dashboard windows closed'

Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class SpeJob {
  [StructLayout(LayoutKind.Sequential)] struct BASIC { public long a, b; public uint LimitFlags; public UIntPtr c, d; public uint e; public UIntPtr f; public uint g, h; }
  [StructLayout(LayoutKind.Sequential)] struct IO { public ulong a, b, c, d, e, f; }
  [StructLayout(LayoutKind.Sequential)] struct EXT { public BASIC Basic; public IO Io; public UIntPtr g, h, i, j; }
  [DllImport("kernel32", SetLastError = true)] static extern IntPtr CreateJobObject(IntPtr a, string n);
  [DllImport("kernel32", SetLastError = true)] static extern bool SetInformationJobObject(IntPtr j, int c, ref EXT i, int l);
  [DllImport("kernel32", SetLastError = true)] static extern bool AssignProcessToJobObject(IntPtr j, IntPtr p);
  [DllImport("kernel32")] static extern IntPtr GetCurrentProcess();
  // Put this process in a kill-on-close job; Chrome, started afterwards, inherits it.
  public static IntPtr JoinKillOnClose() {
    IntPtr job = CreateJobObject(IntPtr.Zero, null);
    var info = new EXT(); info.Basic.LimitFlags = 0x2000; // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if (!SetInformationJobObject(job, 9, ref info, Marshal.SizeOf(typeof(EXT)))) throw new Exception("SetInformationJobObject " + Marshal.GetLastWin32Error());
    if (!AssignProcessToJobObject(job, GetCurrentProcess())) throw new Exception("AssignProcessToJobObject " + Marshal.GetLastWin32Error());
    return job;
  }
}
'@
$job = [SpeJob]::JoinKillOnClose()   # keep the handle: closing it (at exit) kills Chrome

$parentId = (Get-CimInstance Win32_Process -Filter "ProcessId=$PID").ParentProcessId
$parent = Get-Process -Id $parentId -ErrorAction SilentlyContinue
Say "job ready; parent $parentId ($($parent.ProcessName))"
$chromeProc = Start-Process -FilePath $Chrome -ArgumentList $ChromeArgs -PassThru
Say "chrome started, pid $($chromeProc.Id)"

# Watch the profile's processes, not just the chrome.exe started above: Chrome sometimes
# hands over to a new process and the first one exits (e.g. when it applies an update).
# Those children are still in the job. The session ends once none of them are left.
$seen = $false; $firstGone = $false; $t0 = Get-Date
while ($true) {
  Start-Sleep -Milliseconds 500
  if ($parent -and $parent.HasExited) { Say 'app.bat closed: closing chrome'; Close-ProfileChrome; break }
  $n = @(Get-ProfileChrome).Count
  if ($n -gt 0 -and -not $seen) { $seen = $true; Say "dashboard running ($n chrome processes)" }
  if ($chromeProc.HasExited -and -not $firstGone) { $firstGone = $true; Say "first chrome.exe exited (code $($chromeProc.ExitCode)); $n profile processes remain" }
  if ($seen -and $n -eq 0) { Say 'dashboard closed'; break }
  if (-not $seen -and ((Get-Date) - $t0).TotalSeconds -gt 20) { Say 'chrome never started with this profile'; exit 1 }
}
