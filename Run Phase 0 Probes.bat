@echo off
REM Runs the Phase 0 probes: checks the audit findings against the reference data.
REM It changes nothing. The report opens in your browser when it is done.
REM Output folder: phase0_output
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
if not exist "%PY%" (
  echo Run "Start Validator.bat" once first.
  pause
  exit /b 1
)
"%PY%" scripts\phase0_probes.py %*
pause
