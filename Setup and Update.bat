@echo off
REM Opens the setup and update page of the portable version:
REM install or repair packages, get new NYS or NYC PAD data, update the tool.
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo This file is only for the portable ZIP version. See README.md.
  pause
  exit /b 1
)
"python\python.exe" portable\launcher.py --setup
if errorlevel 1 pause
