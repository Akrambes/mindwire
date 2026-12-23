@echo off
REM Shared launcher.  run.cmd hidden [option]  |  run.cmd console [options]
setlocal
cd /d "%~dp0.."
set "MODE=%~1"
set PYTHONIOENCODING=utf-8
REM Stay offline: install.cmd already downloaded the speech model.
if not defined HF_HUB_OFFLINE set HF_HUB_OFFLINE=1

for /d %%D in (runtime\cpython-*) do if exist "%%D\python.exe" set "PYHOME=%%D"

if "%MODE%"=="console" goto console

REM Start Ollama if it is installed but not running (used for self-corrections).
tasklist /FI "IMAGENAME eq ollama.exe" 2>nul | find /I "ollama.exe" >nul
if errorlevel 1 if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" start "" /B "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"

REM A running copy keeps its log locked; use the other one so a restart works.
set "LOG=%CD%\app_stdout.log"
2>nul (type nul>>"%LOG%") || set "LOG=%CD%\app_stdout.2.log"
"%PYHOME%\pythonw.exe" mindwire.py %2 > "%LOG%" 2>&1
exit /b %errorlevel%

:console
set "ARGS="
:collect
shift
if "%~1"=="" goto run
if /i not "%~1"=="--console" set ARGS=%ARGS% %1
goto collect
:run
"%PYHOME%\python.exe" mindwire.py %ARGS%
exit /b %errorlevel%
