# Creates "SPE Dashboard" shortcuts (Desktop + Start menu) that open the dashboard in its own
# Chrome window, using a separate Chrome profile started with autoplay allowed, so audio
# alerts play without a click. Your normal Chrome is unaffected. No admin needed.
#   powershell -ExecutionPolicy Bypass -File .\make-shortcut.ps1
# Optional: -Url http://other-host:8080
param([string]$Url = 'http://localhost:8080')
$ErrorActionPreference = 'Stop'

$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
  "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $chrome) { throw 'chrome.exe not found' }

# Dedicated profile (outside Dropbox, so it isn't synced). Because it is a separate profile,
# the shortcut always starts its own Chrome process and the autoplay switch applies.
$profileDir = Join-Path $env:LOCALAPPDATA 'SPE-dash-chrome'

# Icon: wrap the 256 px PNG in an .ico (Windows Vista+ reads PNG-compressed icons).
Add-Type -AssemblyName System.Drawing
$icoPath = Join-Path $PSScriptRoot 'public\icon.ico'
$src = [System.Drawing.Image]::FromFile((Join-Path $PSScriptRoot 'public\icon-512.png'))
$bmp = New-Object System.Drawing.Bitmap 256, 256
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.InterpolationMode = 'HighQualityBicubic'
$g.DrawImage($src, 0, 0, 256, 256)
$g.Dispose(); $src.Dispose()
$ms = New-Object System.IO.MemoryStream
$bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
$png = $ms.ToArray()
$fs = [System.IO.File]::Create($icoPath)
$w = New-Object System.IO.BinaryWriter $fs
$w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]1)          # header: reserved, type=icon, count=1
$w.Write([byte]0); $w.Write([byte]0); $w.Write([byte]0); $w.Write([byte]0) # 256x256 (0 = 256), no palette
$w.Write([uint16]1); $w.Write([uint16]32)                              # planes, bpp
$w.Write([uint32]$png.Length); $w.Write([uint32]22)                    # size, offset
$w.Write($png); $w.Close()

$chromeArgs = "--user-data-dir=`"$profileDir`" --app=$Url --autoplay-policy=no-user-gesture-required --no-first-run --no-default-browser-check"
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in [Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) '')) {
  $lnk = $shell.CreateShortcut((Join-Path $dir 'SPE Dashboard.lnk'))
  $lnk.TargetPath = $chrome
  $lnk.Arguments = $chromeArgs
  $lnk.IconLocation = "$icoPath,0"
  $lnk.Description = 'SPE Expert amplifier dashboard (audio alerts without a click)'
  $lnk.Save()
  Write-Host "Created $($lnk.FullName)"
}
