@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0.."

set "PYTHON_CMD="
py -3 --version >nul 2>nul && set "PYTHON_CMD=py -3"
if not defined PYTHON_CMD (
    python --version >nul 2>nul && set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
    exit /b 3
)

if not exist "logs" mkdir "logs"

%PYTHON_CMD% -c "import flask, pystray, PIL" >nul 2>nul
if errorlevel 1 (
    echo [SETUP] Installing dashboard dependencies... >> "logs\setup.log"
    %PYTHON_CMD% -m pip install flask pystray pillow >> "logs\setup.log" 2>&1
)
if errorlevel 1 exit /b 4

set "PYTHONW_CMD="
where pythonw >nul 2>nul && set "PYTHONW_CMD=pythonw"
if not defined PYTHONW_CMD (
    where pyw >nul 2>nul && set "PYTHONW_CMD=pyw -3"
)
if not defined PYTHONW_CMD (
    echo [ERROR] pythonw was not found in PATH. >> "logs\dashboard.log"
    exit /b 5
)

start "" /b %PYTHONW_CMD% dashboard\app.py --tray
exit /b 0
