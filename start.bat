@echo off
title Darzi-AI
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo First start: setting things up. This takes a few minutes, only once.
  py -m venv .venv 2>nul
  if not exist ".venv\Scripts\python.exe" python -m venv .venv
  if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Could not set up Python. Install Python 3.10 or newer from python.org, then run this again.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo.
    echo Installing the packages failed. Check the internet connection, then run this again.
    rmdir /s /q .venv
    pause
    exit /b 1
  )
) else (
  rem Quietly add anything new in requirements.txt. Offline is fine: it carries on.
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt >nul 2>nul
)

if not exist ".env" copy ".env.example" ".env" >nul

echo Starting Darzi-AI. Keep this window open while you use the app. Close it to stop.
".venv\Scripts\python.exe" run.py --open
echo.
echo Darzi-AI has stopped.
pause
