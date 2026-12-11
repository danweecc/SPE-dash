@echo off
REM Builds SPE-Dashboard.exe (in the project folder) from SPE-Dashboard.cs, using the C#
REM compiler that comes with Windows' .NET Framework 4. No other tools needed.
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ /out:"%~dp0..\SPE-Dashboard.exe" /win32icon:"%~dp0..\public\icon.ico" /reference:System.Management.dll "%~dp0SPE-Dashboard.cs"
