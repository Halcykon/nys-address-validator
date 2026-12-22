@echo off
REM Starts the NY Address Validator in your browser. No admin rights needed.
REM Drag one or more CSV files onto this file to open the validator with them.
cd /d "%~dp0"
REM Portable version (the ZIP with its own Python in the "python" folder):
REM the launcher shows a setup page with Install and Download buttons.
REM The whole block is read at once, so an update can change this file safely.
if exist "python\python.exe" (
  "python\python.exe" program\portable\launcher.py %*
  if errorlevel 1 pause
  exit /b
)
REM Normal version: uses the Python that is installed on the computer.
if not exist ".venv\Scripts\python.exe" (
  echo First start: setting up. This takes 1-2 minutes...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Python 3.10 or newer was not found. See README.md.
    pause
    exit /b 1
  )
)
REM Say what happens first, so the window is never blank while Python loads.
REM On a network drive this check can take a minute.
echo Checking the Python packages. On a network drive this can take a minute...
REM Install or repair the packages each time one of them is missing,
REM for example after an install that stopped before it was complete.
".venv\Scripts\python.exe" -c "import duckdb, streamlit, pandas, usaddress, rapidfuzz, openpyxl, jellyfish" 2>nul
if errorlevel 1 (
  echo Installing the Python packages into .venv. This takes 1-2 minutes...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install --no-cache-dir -r program\requirements.txt
  if errorlevel 1 (
    echo ERROR: The package install failed. Read the messages above. See README.md.
    pause
    exit /b 1
  )
)
if not exist "data\ny_addresses.duckdb" if not exist "data\sample.duckdb" (
  echo No reference data yet. Building the small SYNTHETIC sample for a demo...
  ".venv\Scripts\python.exe" program\scripts\build_reference.py program\sample\sample_reference.csv --out data\sample.duckdb
  if errorlevel 1 goto :failed
  ".venv\Scripts\python.exe" program\scripts\build_pad.py program\sample\sample_pad_bobaadr.txt --db data\sample.duckdb
  if errorlevel 1 goto :failed
)
REM Streamlit asks for an email address on its first start. Answer it once with
REM "no email" (the same as pressing Enter), so the validator starts at once.
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  mkdir "%USERPROFILE%\.streamlit" 2>nul
  > "%USERPROFILE%\.streamlit\credentials.toml" (
    echo [general]
    echo email = ""
  )
)
echo Starting the validator. Your browser shows the progress.
echo Close this window to stop the validator.
REM The loading page shows a progress bar and opens the validator when it is ready.
start "" "%~dp0program\scripts\loading.html"
REM CSV files that you drag onto this .bat file are passed to the app after "--".
REM Start in the "program" folder: Streamlit reads its settings from program\.streamlit.
REM The paths of dragged files are full paths, so they still work there.
cd program
"..\.venv\Scripts\python.exe" -m streamlit run app.py --server.headless true -- %*
exit /b 0

:failed
del "data\sample.duckdb" 2>nul
echo ERROR: Building the sample database failed. Read the messages above.
pause
exit /b 1
