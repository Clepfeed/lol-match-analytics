@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0.."
title LoL Match Dashboard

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

%PYTHON_CMD% -c "import flask" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Flask is not installed. Installing...
    %PYTHON_CMD% -m pip install flask
    if errorlevel 1 (
        echo [ERROR] Could not install Flask.
        pause
        exit /b 4
    )
)

echo ============================================================
echo  LoL Match Dashboard
echo  CSV folder: %CD%\exports
echo  The browser will open automatically.
echo  Close this window to stop the dashboard.
echo ============================================================
echo.

%PYTHON_CMD% dashboard\app.py
set "RC=%ERRORLEVEL%"
echo.
echo [INFO] Dashboard stopped with code %RC%.
pause
exit /b %RC%
