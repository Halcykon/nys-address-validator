@echo off
REM Updates the NY Address Validator. Close the validator first.
REM Double-click this file and choose:
REM   1  The program: the newest version of the tool from GitHub.
REM      Keeps your data, your saved work, and the .venv and python folders.
REM   2  The address data: new NYS and NYC address files (do this each quarter).
REM   3  Repair: install the Python packages again.
REM To update the program from a ZIP file that you downloaded yourself,
REM drag the ZIP file onto this file. Git and admin rights are not necessary.
cd /d "%~dp0"
set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if exist "python\python.exe" set "PY=python\python.exe"
set "CHOICE=1"
if "%~1"=="" (
  echo.
  echo  What do you want to update?
  echo.
  echo    1  The program        New version of the tool from GitHub.
  echo                          Keeps your data and your saved work.
  echo    2  The address data   New NYS and NYC address files. Do this each quarter.
  echo    3  Repair             Install the Python packages again.
  echo.
  echo  Close the validator first.
  echo.
  set "CHOICE="
  set /p "CHOICE=Type 1, 2 or 3 and press Enter: "
)
if "%CHOICE%"=="2" goto :setup
if "%CHOICE%"=="3" goto :setup
if not "%CHOICE%"=="1" (
  echo Type 1, 2 or 3. Nothing was changed.
  pause
  exit /b 1
)
if not defined PY (
  py -3 -c "1" >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  python -c "1" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python was not found. Double-click "1 Start Validator.bat" once first. See README.md.
  pause
  exit /b 1
)
REM The update can replace this file. Windows reads a .bat file while it runs,
REM so the rest of choice 1 is one block: Windows reads the whole block first.
(
  if "%~1"=="" (
    %PY% program\scripts\update_tool.py
  ) else (
    %PY% program\scripts\update_tool.py --zip "%~1"
  )
  pause
  exit /b
)

:setup
REM Choices 2 and 3 open the setup page in the browser. It has the buttons
REM that download the address data and install the packages again.
if not defined PY (
  echo Double-click "1 Start Validator.bat" once first. It sets up the tool.
  pause
  exit /b 1
)
echo Opening the setup page in your browser. Keep this window open while you use it.
echo Close this window when you are done.
"%PY%" program\portable\launcher.py --setup
if errorlevel 1 pause
