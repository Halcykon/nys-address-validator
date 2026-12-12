@echo off
REM Adds the NYC PAD address file (bobaadr.txt) to data\ny_addresses.duckdb.
REM Run "Build Reference.bat" first. Then drag bobaadr.txt onto this .bat file.
cd /d "%~dp0"
if "%~1"=="" (
  echo Drag bobaadr.txt from the PAD zip onto this file.
  pause
  exit /b 1
)
set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
if not exist "%PY%" (
  echo Run "Start Validator.bat" once first.
  pause
  exit /b 1
)
"%PY%" scripts\build_pad.py "%~1"
pause
