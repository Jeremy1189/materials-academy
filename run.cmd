@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto ready
py -3.13 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 goto fail
:ready
".venv\Scripts\python.exe" -c "import numpy, scipy" 2>nul
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" reproduce.py full
if errorlevel 1 goto fail
echo Check output\full\summary.json
pause
exit /b 0
:fail
echo Check Python 3.13, internet for pip, and the first error above.
pause
exit /b 1
