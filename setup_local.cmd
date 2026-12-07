@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 scripts\setup_local.py %*) else (python scripts\setup_local.py %*)
if errorlevel 1 pause
