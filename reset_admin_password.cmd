@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe scripts\reset_password.py
if errorlevel 1 pause
