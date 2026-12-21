@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" -c "import flask, waitress, openpyxl" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" app.py --open %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Khong the mo ung dung. Kiem tra Python 3.11+, ket noi mang va cong 8766.
pause
exit /b 1
