@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "ENGINE="
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys, sqlite3;sys.exit(sys.version_info < (3,10))" >nul 2>&1
  if not errorlevel 1 set "ENGINE=.venv\Scripts\python.exe"
)
if not defined ENGINE (
  py -3 -c "import sys, sqlite3;sys.exit(sys.version_info < (3,10))" >nul 2>&1
  if not errorlevel 1 set "ENGINE=py -3"
)
if not defined ENGINE (
  python -c "import sys, sqlite3;sys.exit(sys.version_info < (3,10))" >nul 2>&1
  if not errorlevel 1 set "ENGINE=python"
)
if not defined ENGINE (
  echo OpenDenshaGO requires Python 3.10 or newer with SQLite.
  echo Install Python from https://www.python.org/downloads/windows/ and try again.
  pause
  exit /b 1
)
if /i "%~1"=="--check" (
  %ENGINE% -m unittest discover -s tests -p "test_v050*.py" -v
) else (
  %ENGINE% app.py
)
set "STATUS=%ERRORLEVEL%"
pause
exit /b %STATUS%
