@echo off
REM Opens the SPE dashboard (on the server PC) in its own Chrome app window with audio alerts
REM allowed without a click. Works on any PC: the profile goes in that PC's own
REM %LOCALAPPDATA%, and Chrome is looked up in its usual install folders.
REM Chrome applies these switches only when it starts this profile, so if a dashboard
REM window that was opened some other way is still open, close it first (or use reset).
REM   app.bat         open the dashboard
REM   app.bat reset   close this profile's Chrome (only this one), then open the dashboard
REM   app.bat debug   show what is launched and open chrome://version for this profile
REM   app.bat session for programs that start app.bat and close it at the end: app.bat
REM                   then stays running while the dashboard is open, closing app.bat
REM                   closes the dashboard, and closing the dashboard ends app.bat
REM                   (see app-session.ps1)
REM
REM Server address: the first line of server-url.txt next to this file (not in git), e.g.
REM http://192.168.1.50:8080, else this PC. Prefer the server's IP address to its name: if the
REM router's DNS doesn't answer, names only resolve via mDNS, which also returns an IPv6
REM link-local address that other PCs can't reach (Chrome's app window then fails).
set "URL=http://localhost:8080"
if exist "%~dp0server-url.txt" set /p URL=<"%~dp0server-url.txt"
REM Window size and position. Chrome doesn't remember an app window's size (tested), so the
REM page reports it to the server whenever you move or resize the window, saved per PC name,
REM and the lookup below reads it back. These are only the first-time defaults (pixels,
REM width,height and left,top; empty WINPOS = Windows decides). 520,520 fits compact view.
set "WINSIZE=520,520"
set "WINPOS="
set "APPURL=%URL%/?win=%COMPUTERNAME%"
set "SAVED="
for /f "usebackq delims=" %%s in (`curl.exe -sf -m 2 "%URL%/api/window/%COMPUTERNAME%" 2^>nul`) do set "SAVED=%%s"
if defined SAVED for /f "tokens=1,2 delims=;" %%a in ("%SAVED%") do set "WINSIZE=%%a" & set "WINPOS=%%b"

set "PROFILE=%LOCALAPPDATA%\SPE-dash-chrome"
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" (echo chrome.exe not found & pause & exit /b 1)
REM --no-proxy-server: skip proxy auto-detection (WPAD). With a DNS server that doesn't
REM answer, that lookup has to time out before Chrome loads the page.
set "FLAGS=--user-data-dir="%PROFILE%" --autoplay-policy=no-user-gesture-required --no-proxy-server --no-first-run --no-default-browser-check"
if defined WINSIZE set "FLAGS=%FLAGS% --window-size=%WINSIZE%"
if defined WINPOS set "FLAGS=%FLAGS% --window-position=%WINPOS%"
if /i "%~1"=="debug" goto debug
if /i "%~1"=="session" goto session
if /i "%~1"=="reset" (
  echo Closing this profile's Chrome...
  powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -match 'SPE-dash-chrome' -and $_.CommandLine -notmatch '--type=' }; foreach ($x in $p) { taskkill /PID $x.ProcessId >$null 2>&1 }; for ($i = 0; $i -lt 20; $i++) { if (-not (Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -match 'SPE-dash-chrome' })) { break }; Start-Sleep -Milliseconds 250 }; Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -match 'SPE-dash-chrome' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
)
echo app.bat (%~f0)
echo Opening: %APPURL%   size %WINSIZE%  position %WINPOS%
echo Command: "%CHROME%" %FLAGS% --app=%APPURL%
start "" "%CHROME%" %FLAGS% --app=%APPURL%
timeout /t 5 >nul 2>&1
exit /b 0

:session
echo Dashboard session: %APPURL%   size %WINSIZE%  position %WINPOS%
echo Closing this window closes the dashboard.
set "CARGS=%FLAGS% --app=%APPURL%"
REM Everything is logged to %TEMP%\spe-dash-session.log (the console may vanish too fast to read).
set "LOG=%TEMP%\spe-dash-session.log"
> "%LOG%" echo %DATE% %TIME%  app.bat session  (%~f0)
>> "%LOG%" echo cwd:     %CD%
>> "%LOG%" echo chrome:  %CHROME%
>> "%LOG%" echo args:    %CARGS%
>> "%LOG%" echo helper:  %~dp0app-session.ps1
if not exist "%~dp0app-session.ps1" (>> "%LOG%" echo app-session.ps1 NOT FOUND & echo app-session.ps1 not found next to app.bat & exit /b 1)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app-session.ps1" -Chrome "%CHROME%" -ChromeArgs "%CARGS:"=\"%" >> "%LOG%" 2>&1
>> "%LOG%" echo %TIME%  helper exited with code %ERRORLEVEL%
exit /b 0

:debug
echo Chrome:  %CHROME%
echo Profile: %PROFILE%
echo URL:     %URL%
echo.
echo Running instances of this profile:
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -match 'SPE-dash-chrome' -and $_.CommandLine -notmatch '--type=' } | ForEach-Object { $_.CommandLine }"
echo.
echo Checking the server...
powershell -NoProfile -Command "$t = Measure-Command { try { $c = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 '%URL%/api/status').StatusCode } catch { $c = $_.Exception.Message } }; \"$c in $([int]$t.TotalMilliseconds) ms\""
start "" "%CHROME%" %FLAGS% --app=%APPURL%
start "" "%CHROME%" %FLAGS% chrome://version
pause