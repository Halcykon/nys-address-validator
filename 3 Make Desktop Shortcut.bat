@echo off
REM Puts a "NY Address Validator" shortcut with an icon on your desktop.
REM Double-click the shortcut to start the validator, or drag CSV files onto it.
REM Admin rights are not necessary. Run this file again if you move this folder.
cd /d "%~dp0"
set "NYSAV_TARGET=%~dp01 Start Validator.bat"
set "NYSAV_DIR=%~dp0"
set "NYSAV_ICON=%~dp0program\validator.ico"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = [Environment]::GetFolderPath('Desktop');" ^
  "$l = Join-Path $d 'NY Address Validator.lnk';" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($l);" ^
  "$s.TargetPath = $env:NYSAV_TARGET;" ^
  "$s.WorkingDirectory = $env:NYSAV_DIR;" ^
  "$s.IconLocation = $env:NYSAV_ICON + ',0';" ^
  "$s.Description = 'Start the NY Address Validator';" ^
  "$s.Save();" ^
  "Write-Host ('Made the shortcut: ' + $l)"
if errorlevel 1 (
  echo ERROR: Windows did not let this file make the shortcut.
  echo Make it yourself: right-click "1 Start Validator.bat", click "Show more options",
  echo then "Send to" and "Desktop (create shortcut)".
)
pause
