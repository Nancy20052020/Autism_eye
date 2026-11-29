@echo off
setlocal
cd /d "%~dp0" || exit /b 1

set "ASSESSMENT_MODE=time"
if /i "%~1"=="model" set "ASSESSMENT_MODE=model"
if not "%~1"=="" if /i not "%~1"=="time" if /i not "%~1"=="model" (
    echo Usage: start.cmd [time^|model]
    exit /b 1
)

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

if "%ASSESSMENT_MODE%"=="model" (
    ".venv\Scripts\python.exe" -m pip --disable-pip-version-check install tensorflow "gdown>=5.2,<6"
    if errorlevel 1 exit /b 1
    if not defined MODEL_PATH (
        ".venv\Scripts\python.exe" download_model.py "instance\autism_eye_model.h5"
        if errorlevel 1 exit /b 1
        set "MODEL_PATH=instance\autism_eye_model.h5"
    )
)
echo Assessment mode: %ASSESSMENT_MODE%
echo Open http://localhost:5000 in Chrome or Edge.
".venv\Scripts\python.exe" app.py
exit /b %errorlevel%
