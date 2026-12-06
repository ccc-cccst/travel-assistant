@echo off
cd /d "%~dp0..\.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\app\ShortTrip\Start-LocalQwen.ps1" %*
if errorlevel 1 pause
