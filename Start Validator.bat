@echo off
REM Starts the NY Address Validator in your browser. No admin rights needed.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First start: setting up. This takes 1-2 minutes...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Python 3.10 or newer was not found. See README.md.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if not exist "data\ny_addresses.duckdb" if not exist "data\sample.duckdb" (
  echo No reference data yet. Building the small SYNTHETIC sample for a demo...
  ".venv\Scripts\python.exe" scripts\build_reference.py sample\sample_reference.csv --out data\sample.duckdb
  ".venv\Scripts\python.exe" scripts\build_pad.py sample\sample_pad_bobaadr.txt --db data\sample.duckdb
)
echo Opening http://localhost:8501 ... Close this window to stop the validator.
".venv\Scripts\python.exe" -m streamlit run app.py
