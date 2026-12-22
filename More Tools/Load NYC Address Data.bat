@echo off
REM The manual way to load the NYC address data (PAD). Most people do not need
REM this file: "2 Update.bat", choice 2, downloads and loads the data for you.
REM Use this file if you downloaded the PAD zip yourself: load the NYS data
REM first, then drag bobaadr.txt from the PAD zip onto this file.
cd /d "%~dp0.."
if "%~1"=="" (
  echo Drag bobaadr.txt from the PAD zip onto this file.
  echo Or double-click "2 Update.bat" and choose 2 to download it.
  pause
  exit /b 1
)
set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
if not exist "%PY%" (
  echo Double-click "1 Start Validator.bat" once first.
  pause
  exit /b 1
)
"%PY%" program\scripts\build_pad.py "%~1"
pause
