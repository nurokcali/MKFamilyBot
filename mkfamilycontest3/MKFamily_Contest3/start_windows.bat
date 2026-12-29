@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MK Family Smart Order 6.5
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv
  if errorlevel 1 python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
  echo Python not found. Install Python 3.10+ first.
  pause
  exit /b 1
)
if not exist .env copy .env.example .env >nul
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check internet connection.
  pause
  exit /b 1
)
echo.
echo Open in your browser: http://127.0.0.1:8064
echo Operator: http://127.0.0.1:8064/operator
echo Keep this window open. Press Ctrl+C to stop.
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8064
pause
