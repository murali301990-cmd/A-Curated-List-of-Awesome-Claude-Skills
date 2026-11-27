@echo off
REM kcaa setup for Windows (cmd). Delegates to the PowerShell script.
REM Usage: setup_plugin.bat [KICAD_VERSION]
setlocal
set "KVER=%~1"
if "%KVER%"=="" set "KVER=9.0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_plugin.ps1" -KiCadVersion %KVER%
if errorlevel 1 (
  echo Setup failed.
  exit /b 1
)
endlocal
