@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 (
        echo Install Python 3.10 or newer from python.org and try again.
        exit /b 1
    )
)

".venv\Scripts\python.exe" -m pip --disable-pip-version-check install -r requirements.txt
if errorlevel 1 exit /b 1

".venv\Scripts\python.exe" -m pip --disable-pip-version-check install -r requirements-model.txt
if errorlevel 1 echo Optional model dependencies could not be installed. Timing rules are still available.

echo Open http://localhost:5000 in Chrome or Edge.
".venv\Scripts\python.exe" app.py
exit /b %errorlevel%
