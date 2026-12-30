@echo off
cd /d "%~dp0"
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force }"
timeout /t 1 /nobreak >nul
set "PY=%USERPROFILE%\scoop\apps\python\current\pythonw.exe"
if not exist "%PY%" set "PY=pythonw"
start "" "%PY%" server.py --discret
echo Deck relance.
timeout /t 3 >nul
