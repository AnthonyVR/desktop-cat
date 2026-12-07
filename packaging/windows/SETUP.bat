@echo off
setlocal
cd /d "%~dp0"
echo Desktop Cat - first-time setup
echo.
where py >nul 2>nul
if not errorlevel 1 goto use_py
where python >nul 2>nul
if not errorlevel 1 goto use_python
goto missing_python
:use_py
set "CAT_PYTHON=py"
goto create_environment
:use_python
set "CAT_PYTHON=python"
:create_environment
%CAT_PYTHON% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 goto missing_python
if exist ".venv\Scripts\python.exe" goto install_packages
%CAT_PYTHON% -m venv .venv
if errorlevel 1 goto failed
:install_packages
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6.QtWidgets import QApplication"
if errorlevel 1 goto failed
echo.
echo Setup finished. Double-click START CAT.bat to play.
pause
exit /b 0
:missing_python
echo.
echo Install Python first from https://www.python.org/downloads/windows/
echo Then close this window and double-click SETUP.bat again.
pause
exit /b 1
:failed
echo.
echo Setup failed. Keep this window open or copy its error message.
echo Check your internet connection and the instructions in START HERE.txt.
pause
exit /b 1
