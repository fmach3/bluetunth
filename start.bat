@echo off
:: BlueTunth Setup Launcher — runs first-time setup then starts the app.
:: For day-to-day use after setup, just double-click run.bat instead.
::
:: Options (passed through to setup.ps1):
::   -WithOllama   Install Ollama locally (skipped by default — use OLLAMA_HOST in .env for proxy)
::   -Port 8080    Use a different port
::   -McpOnly      Start MCP server only
::   -FlaskOnly    Start Flask server only

title BlueTunth Launcher
echo.
echo  =========================================
echo   BlueTunth - Bluetooth Dev Kit + OBD2
echo  =========================================
echo.

:: Check if we're in the right directory
if not exist "%~dp0run.py" (
    echo [ERROR] run.py not found. Make sure you run this from the bluetunth folder
    pause
    exit /b 1
)

:: Launch PowerShell setup script with bypass policy
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Setup failed with code %ERRORLEVEL%
    pause
    exit /b %ERRORLEVEL%
)
