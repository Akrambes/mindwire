@echo off
REM Double-click to install. Options are passed on, e.g.:  install.cmd -Cpu
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install.ps1" %*
echo.
pause
