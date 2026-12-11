@echo off
REM Adds the NYC PAD address file (bobaadr.txt) to data\ny_addresses.duckdb.
REM Run "Build Reference.bat" first. Then drag bobaadr.txt onto this .bat file.
cd /d "%~dp0"
if "%~1"=="" (
  echo Drag bobaadr.txt from the PAD zip onto this file.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Run "Start Validator.bat" once first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\build_pad.py "%~1"
pause
