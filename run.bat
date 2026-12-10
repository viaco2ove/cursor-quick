@echo off
rem cursor-quick launcher: open Windows mouse pointer settings by default
rem usage: run.bat [mouse|pointer|properties|gui]  (default: gui)
setlocal
set "ROOT=%~dp0"
set "PY=%ROOT%.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
if "%~1"=="" (
  start "" "%PY%" "%ROOT%gui.py"
) else if /i "%~1"=="gui" (
  start "" "%PY%" "%ROOT%gui.py"
) else (
  "%PY%" "%ROOT%main.py" quick %1
)
endlocal
