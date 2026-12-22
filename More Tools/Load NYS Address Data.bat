@echo off
REM The manual way to load the NYS address data. Most people do not need this
REM file: "2 Update.bat", choice 2, downloads and loads the data for you.
REM Use this file if you downloaded the NYS Address Points CSV file yourself:
REM drag the CSV file onto this file. It builds data\ny_addresses.duckdb.
cd /d "%~dp0.."
if "%~1"=="" (
  echo Drag the NYS Address Points CSV file onto this file.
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
"%PY%" program\scripts\build_reference.py "%~1"
pause
