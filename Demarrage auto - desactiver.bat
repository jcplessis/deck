@echo off
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Deck.lnk" 2>nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*server.py --discret*' } | ForEach-Object { Stop-Process -Id $_.ProcessId }"
echo Demarrage automatique retire, deck arrete.
pause
