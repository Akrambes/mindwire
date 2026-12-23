@echo off
REM Double-click to start Mindwire in the background (starting again restarts it).
REM With options it runs in this window instead, e.g.:
REM   start.cmd --console    show live messages
REM   start.cmd --window     open the Mindwire window
REM   start.cmd --doctor     check that everything is set up
if not exist "%~dp0runtime\" (
    echo Not installed yet. Run install.cmd first.
    pause
    exit /b 1
)
if not "%~1"=="" goto console

wscript.exe "%~dp0scripts\launch_hidden.vbs"
echo.
echo   Mindwire is starting in the background.
echo   The tray icon appears once the speech model is loaded, up to a minute.
echo   Then press Ctrl+CapsLock, speak, and press it again.
echo.
timeout /t 6 >nul
exit /b 0

:console
call "%~dp0scripts\run.cmd" console %*
exit /b %errorlevel%
