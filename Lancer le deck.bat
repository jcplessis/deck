@echo off
cd /d "%~dp0"
set "PY=%USERPROFILE%\scoop\apps\python\current\python.exe"
if not exist "%PY%" set "PY=python"
title Deck
"%PY%" server.py
pause
