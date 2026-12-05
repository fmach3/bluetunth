@echo off
echo Launching Hantek Bridge Server (elevated)...
powershell -Command "Start-Process -FilePath '%~dp0..\venv\Scripts\python.exe' -ArgumentList '%~dp0bridge_server.py' -Verb RunAs -WindowStyle Normal"
echo Bridge server launched in elevated window.
echo You can now use /api/hantek endpoints in BlueTunth.
pause
