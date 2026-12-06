@echo off
setlocal
cd /d "%~dp0"
py -3.12 -c "import sys" >nul 2>nul
if errorlevel 1 goto fallback
py -3.12 -B -X utf8 "tools\launcher\credentials.py"
goto finish
:fallback
python -B -X utf8 "tools\launcher\credentials.py"
:finish
pause
