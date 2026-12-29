@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First run start_windows.bat once.
  pause
  exit /b 1
)
.venv\Scripts\python.exe setup_ai.py
pause
