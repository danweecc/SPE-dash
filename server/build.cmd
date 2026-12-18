@echo off
rem Builds the dashboard server (Rust) and copies it to ..\spe-server.exe.
rem Needs Rust (https://rustup.rs) and the Visual Studio C++ build tools.
rem The web page (..\public) is built into the program; changing it triggers a rebuild.
rem The build folder is kept outside Dropbox.
rem While the server runs its exe is locked: the build is then left as ..\spe-server.new.exe,
rem and install-server.ps1 (admin) swaps it in.
setlocal
set "CARGO_TARGET_DIR=%LOCALAPPDATA%\spe-server-target"
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
rem Keep local paths (home folder, user name) out of the binaries' panic messages.
rem The project folder too: the shared core\ crate is built from its full path.
for %%I in ("%~dp0..") do set "PROJ=%%~fI"
set "RUSTFLAGS=%RUSTFLAGS% --remap-path-prefix=%USERPROFILE%=~ --remap-path-prefix=%PROJ%=spe-dash"
cd /d "%~dp0"
cargo build --release || exit /b 1
copy /y "%CARGO_TARGET_DIR%\release\spe-server.exe" "%~dp0..\spe-server.exe" >nul 2>&1
if not errorlevel 1 (
  echo Built %~dp0..\spe-server.exe
  exit /b 0
)
copy /y "%CARGO_TARGET_DIR%\release\spe-server.exe" "%~dp0..\spe-server.new.exe" >nul || exit /b 1
echo Built %~dp0..\spe-server.new.exe because spe-server.exe is running.
echo To switch to it, run install-server.ps1 in an admin PowerShell.
