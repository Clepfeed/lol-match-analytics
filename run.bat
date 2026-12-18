@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title LoL Match Export

set "SILENT=0"
if /I "%~1"=="--silent" set "SILENT=1"

if not exist "params.txt" (
    echo [SETUP] params.txt not found.
    if exist "params.example.txt" (
        copy /Y "params.example.txt" "params.txt" >nul
        echo [SETUP] Created params.txt from params.example.txt.
        echo [SETUP] Fill in api_key and riot_id, then run this shortcut again.
    ) else (
        echo [ERROR] params.example.txt is missing.
    )
    if "%SILENT%"=="0" (
        if exist "params.txt" start "" notepad "params.txt"
        pause
    )
    exit /b 2
)

set "PYTHON_CMD="
py -3 --version >nul 2>nul && set "PYTHON_CMD=py -3"
if not defined PYTHON_CMD (
    python --version >nul 2>nul && set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
    echo [ERROR] Python was not found in PATH.
    echo Install Python 3 and enable "Add python.exe to PATH".
    if "%SILENT%"=="0" pause
    exit /b 3
)

if "%SILENT%"=="1" goto :silent

:visible
%PYTHON_CMD% main.py --config "params.txt"
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo [DONE] Export complete. Files are in the "exports" folder.
) else (
    echo [ERROR] Script exited with code %RC%. Read the messages above.
)
pause
exit /b %RC%

:silent
if not exist "logs" mkdir "logs"
%PYTHON_CMD% main.py --config "params.txt" --non-interactive > "logs\last_run.log" 2>&1
exit /b %ERRORLEVEL%
