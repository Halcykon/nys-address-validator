@echo off
REM Shows the rows with a wrong address from the last probe run, without house numbers.
REM It does not run the probes again. It takes a few seconds.
cd /d "%~dp0.."
set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
if not exist "%PY%" (
  echo Double-click "1 Start Validator.bat" once first.
  pause
  exit /b 1
)
"%PY%" program\scripts\phase0_wrong_rows.py %*
pause
