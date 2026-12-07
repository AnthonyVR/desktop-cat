@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto needs_setup
".venv\Scripts\python.exe" cat.py
if errorlevel 1 pause
exit /b
:needs_setup
echo Run SETUP.bat first, then try again.
pause
