@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MK Family - Local rehearsal
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv
  if errorlevel 1 python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
  echo Python not found. Install Python 3.10+ first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check internet connection.
  pause
  exit /b 1
)
.venv\Scripts\python.exe tools\jury_demo.py
if errorlevel 1 pause
