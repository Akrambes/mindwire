@echo off
REM Runs the project's own Python, e.g.:  scripts\python.cmd -m unittest tests.test_smoke
setlocal
for /d %%D in ("%~dp0..\runtime\cpython-*") do if exist "%%D\python.exe" set "PYHOME=%%D"
"%PYHOME%\python.exe" %*
exit /b %errorlevel%
