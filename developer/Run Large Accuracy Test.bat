@echo off
REM Large accuracy test: 3000 test addresses for each kind of ordinary error (probe C).
REM It changes nothing. It can take a long time. The window shows the progress.
REM Output folder: developer\phase0_output_large
cd /d "%~dp0.."
set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
if not exist "%PY%" (
  echo Double-click "1 Start Validator.bat" once first.
  pause
  exit /b 1
)
"%PY%" program\scripts\phase0_probes.py --ordinary-cases 3000 --out developer\phase0_output_large %*
pause
