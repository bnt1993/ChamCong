@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
where py >nul 2>nul
if not errorlevel 1 set "PYTHON=py -3"
%PYTHON% -c "import xlsxwriter, openpyxl, defusedxml, holidays" >nul 2>nul
if errorlevel 1 (
  echo Installing Excel export support...
  %PYTHON% -m pip install -r requirements.txt
  if errorlevel 1 echo Excel export unavailable. See README.md.
)
%PYTHON% app.py %*
pause
