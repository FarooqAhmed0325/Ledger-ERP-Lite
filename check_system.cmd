@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe backend\manage.py check
if errorlevel 1 pause
