@echo off
cd /d "%~dp0"
python build.py && python check.py
pause
