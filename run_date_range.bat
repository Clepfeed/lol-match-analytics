@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title LoL Ranked Export: 27.08.2026 - today

if not exist "params.txt" (
    echo [SETUP] params.txt not found.
    if exist "params.example.txt" (
        copy /Y "params.example.txt" "params.txt" >nul
        echo [SETUP] Created params.txt from params.example.txt.
        echo [SETUP] Fill in api_key and riot_id, then run this shortcut again.
    ) else (
        echo [ERROR] params.example.txt is missing.
    )
    if exist "params.txt" start "" notepad "params.txt"
    pause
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
    pause
    exit /b 3
)

echo ============================================================
echo  Exporting ALL ranked matches
echo  from 27.08.2026 00:00 local time
echo  through today 23:59 local time
echo ============================================================
echo.

%PYTHON_CMD% main_date_range.py --config "params.txt" --queue ranked --start-date "2026-08-27" --non-interactive
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo [DONE] Export complete. Files are in the "exports" folder.
) else (
    echo [ERROR] Script exited with code %RC%. Read the messages above.
)
pause
exit /b %RC%
