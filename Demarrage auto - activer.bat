@echo off
cd /d "%~dp0"
set "DECK=%~dp0"
powershell -NoProfile -Command "$p=Join-Path $env:USERPROFILE 'scoop\apps\python\current\pythonw.exe'; if(-not (Test-Path $p)){$p=(Get-Command pythonw.exe -ErrorAction Stop).Source}; $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'Deck.lnk')); $s.TargetPath=$p; $s.Arguments='server.py --discret'; $s.WorkingDirectory=$env:DECK.TrimEnd('\'); $s.Save(); Start-Process $s.FullName; 'OK : le deck demarrera avec Windows, sans fenetre.'"
pause
