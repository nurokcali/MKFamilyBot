@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "OPENAI_API_KEY="
set "PYTHONUTF8=1"
echo MK Family Smart Order 6.5 - local tests
echo No API key or running server is required.
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -m unittest discover -s tests -v
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m unittest discover -s tests -v
  ) else (
    py -3 -m unittest discover -s tests -v
  )
)
if errorlevel 1 (
  echo Some tests failed. Check the messages above.
  pause
  exit /b 1
)
echo All tests passed.
pause
