@echo off
rem Builds both Windows installers into ..\..\dist:
rem   spe-server-setup-<version>.exe  the server, run at boot (needs admin to install)
rem   spe-dash-setup-<version>.exe    the native app (installs per user, no admin)
rem Needs Rust, the VS C++ build tools and Inno Setup 6 (winget install JRSoftware.InnoSetup).
setlocal
for %%I in ("%~dp0..\..") do set "ROOT=%%~fI"
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 6 is missing: winget install JRSoftware.InnoSetup
  exit /b 1
)

rem Build both programs into a staging folder (spe-server.exe may be locked by the running server).
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
rem Keep local paths (home folder, user name) out of the binaries' panic messages.
rem The project folder too: the shared core\ crate is built from its full path.
set "RUSTFLAGS=%RUSTFLAGS% --remap-path-prefix=%USERPROFILE%=~ --remap-path-prefix=%ROOT%=spe-dash"
set "CARGO_TARGET_DIR=%LOCALAPPDATA%\spe-server-target"
pushd "%ROOT%\server" && cargo build --release || exit /b 1
popd
set "STAGE=%TEMP%\spe-dash-installer"
if not exist "%STAGE%" mkdir "%STAGE%"
copy /y "%CARGO_TARGET_DIR%\release\spe-server.exe" "%STAGE%\spe-server.exe" >nul || exit /b 1
set "CARGO_TARGET_DIR=%LOCALAPPDATA%\spe-dash-target"
pushd "%ROOT%\client" && cargo build --release || exit /b 1
popd
copy /y "%CARGO_TARGET_DIR%\release\spe-dash.exe" "%STAGE%\SPE-Dash.exe" >nul || exit /b 1

for /f "tokens=3 delims= " %%v in ('findstr /b /c:"version = " "%ROOT%\server\Cargo.toml"') do set "SV=%%~v"
for /f "tokens=3 delims= " %%v in ('findstr /b /c:"version = " "%ROOT%\client\Cargo.toml"') do set "CV=%%~v"

rem Compile outside Dropbox (it locks files while they are written), then copy into dist.
if exist "%STAGE%\out" rmdir /s /q "%STAGE%\out"
"%ISCC%" /Q /DAppVersion=%SV% /DBin="%STAGE%" /O"%STAGE%\out" "%~dp0server.iss" || exit /b 1
"%ISCC%" /Q /DAppVersion=%CV% /DBin="%STAGE%" /O"%STAGE%\out" "%~dp0client.iss" || exit /b 1
if not exist "%ROOT%\dist" mkdir "%ROOT%\dist"
copy /y "%STAGE%\out\*.exe" "%ROOT%\dist\" >nul || exit /b 1
echo Built:
dir /b "%ROOT%\dist\*%SV%*.exe" "%ROOT%\dist\*%CV%*.exe"
