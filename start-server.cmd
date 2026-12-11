@echo off
rem Launcher for the SPE dashboard (used by the startup task; also fine to double-click).
rem Output goes to logs\server.log; the previous run is kept as logs\server.old.log.
cd /d "%~dp0"
if not exist logs mkdir logs
if exist logs\server.log move /y logs\server.log logs\server.old.log >nul
"C:\Program Files\nodejs\node.exe" server.js >> logs\server.log 2>&1
