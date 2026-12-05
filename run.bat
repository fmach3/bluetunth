@echo off
title BlueTunth
setlocal

set "DIR=%~dp0"
set "PYTHON=%DIR%venv\Scripts\python.exe"
set "PORT=5000"

if not exist "%PYTHON%" (
    echo.
    echo  [ERROR] venv not found. Run setup.ps1 first:
    echo  powershell -ExecutionPolicy Bypass -File setup.ps1
    echo.
    pause
    exit /b 1
)

:: Read PORT from .env if present
if exist "%DIR%.env" (
    for /f "tokens=2 delims==" %%A in ('findstr /i "^PORT=" "%DIR%.env"') do set PORT=%%A
)

echo.
echo  ================================================
echo   BlueTunth ^| http://localhost:%PORT%
echo  ================================================
echo   OBD2 ^| http://localhost:%PORT%/obd2
echo   Chat ^| http://localhost:%PORT%/chat
echo   Logs ^| http://localhost:%PORT%/logs-viewer
echo  ------------------------------------------------
echo   Ctrl+C to stop
echo  ================================================
echo.

"%PYTHON%" "%DIR%run.py"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  [ERROR] BlueTunth exited with code %ERRORLEVEL%
    pause
)
