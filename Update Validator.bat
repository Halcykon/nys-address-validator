@echo off
REM Updates the program files to the newest version from GitHub.
REM Keeps your data, .venv and python folders. Git and admin rights are not necessary.
REM Close the validator first. To use a ZIP that you downloaded yourself,
REM drag the ZIP file onto this file.
cd /d "%~dp0"
set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
if not defined PY (
  py -3 -c "1" >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  python -c "1" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python was not found. Run "Start Validator.bat" once first. See README.md.
  pause
  exit /b 1
)
REM A folder from an older ZIP does not have the update program yet: get it first.
if not exist "scripts\update_tool.py" (
  echo Getting the update program from GitHub...
  %PY% -c "import ssl, urllib.request as u; c = ssl.create_default_context(); c.verify_flags &= ~getattr(ssl, 'VERIFY_X509_STRICT', 0); open(r'scripts\update_tool.py', 'wb').write(u.urlopen('https://raw.githubusercontent.com/Halcykon/nys-address-validator/main/scripts/update_tool.py', context=c, timeout=120).read())"
  if errorlevel 1 (
    echo ERROR: Cannot reach GitHub. Check the internet connection.
    pause
    exit /b 1
  )
)
REM The update can replace this file. Windows reads a .bat file while it runs,
REM so the rest is one block: Windows reads the whole block before it starts.
(
  if "%~1"=="" (
    %PY% scripts\update_tool.py
  ) else (
    %PY% scripts\update_tool.py --zip "%~1"
  )
  pause
  exit /b
)
