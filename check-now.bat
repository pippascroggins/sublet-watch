@echo off
REM Double-click this on Windows to check for new listings.
cd /d "%~dp0"

echo Checking Boston sublet listings...
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo Python isn't installed.
  echo Get it from https://python.org/downloads
  echo IMPORTANT: tick "Add Python to PATH" on the first installer screen.
  echo.
  pause
  exit /b 1
)

REM Install dependencies the first time only.
python -c "import requests, bs4, yaml" >nul 2>&1
if errorlevel 1 (
  echo First run - installing a few things, this takes a minute...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo Install failed. Try running this in Command Prompt:
    echo     python -m pip install -r requirements.txt
    pause
    exit /b 1
  )
  echo.
)

python run.py --open
echo.
if errorlevel 1 (
  echo Something went wrong above. The README has a "When something
  echo breaks" section that covers the usual causes.
)
pause
