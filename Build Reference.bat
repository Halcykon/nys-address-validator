@echo off
REM Builds data\ny_addresses.duckdb from the NYS Address Points file.
REM Drag the downloaded CSV file onto this .bat file, or run: "Build Reference.bat" C:\path\file.csv
cd /d "%~dp0"
if "%~1"=="" (
  echo Drag the NYS Address Points CSV file onto this file.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Run "Start Validator.bat" once first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\build_reference.py "%~1"
pause
