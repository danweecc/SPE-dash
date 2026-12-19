@echo off
rem Builds the native dashboard (Rust) and copies it to ..\SPE-Dash.exe.
rem Needs Rust (https://rustup.rs) and the Visual Studio C++ build tools.
rem The build folder is kept outside Dropbox (it grows to ~1 GB).
setlocal
set "CARGO_TARGET_DIR=%LOCALAPPDATA%\spe-dash-target"
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
rem Keep local paths (home folder, user name) out of the binaries' panic messages.
rem The project folder too: the shared core\ crate is built from its full path.
for %%I in ("%~dp0..") do set "PROJ=%%~fI"
set "RUSTFLAGS=%RUSTFLAGS% --remap-path-prefix=%USERPROFILE%=~ --remap-path-prefix=%PROJ%=spe-dash"
cd /d "%~dp0"
cargo build --release || exit /b 1
copy /y "%CARGO_TARGET_DIR%\release\spe-dash.exe" "%~dp0..\SPE-Dash.exe" >nul || exit /b 1
echo Built %~dp0..\SPE-Dash.exe
