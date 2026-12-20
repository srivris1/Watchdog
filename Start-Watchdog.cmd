@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
  if errorlevel 1 goto fail
)
if not exist ".venv\Scripts\watchdog.exe" (
  ".venv\Scripts\python.exe" -m pip install .
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m agent_watchdog demo
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m agent_watchdog dashboard --open --port 0
if errorlevel 1 goto fail
exit /b 0
:fail
echo Watchdog could not start. Check that Python 3.10 or later is installed and read the error above.
pause
exit /b 1
