@echo off
setlocal EnableExtensions
cd /d "%~dp0.."

set "PIDFILE=%CD%\.cache\dashboard.pid"
if not exist "%PIDFILE%" (
    echo Dashboard is not running.
    pause
    exit /b 1
)

set "PID="
for /f "usebackq delims=" %%P in (`python -c "import json;print(json.load(open(r'%PIDFILE%'))['pid'])" 2^>nul`) do set "PID=%%P"
if not defined PID (
    echo Could not read PID file.
    pause
    exit /b 2
)

taskkill /PID %PID% /T /F
if exist "%PIDFILE%" del "%PIDFILE%"
echo Dashboard stopped.
pause
