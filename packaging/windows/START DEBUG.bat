@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto needs_setup
".venv\Scripts\python.exe" cat.py --debug
pause
exit /b
:needs_setup
echo Run SETUP.bat first, then try again.
pause
