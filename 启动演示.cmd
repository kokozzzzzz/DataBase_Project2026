@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=%CD%\.venv\Scripts\python.exe"
if exist ".venv\d-web-deps\fastapi" (
    set "PYTHONPATH=%CD%\.venv\d-web-deps"
    if exist "D:\python\python.exe" set "PY=D:\python\python.exe"
)
set "BROWSER_ARG=--open-browser"
if /i "%~1"=="--no-browser" set "BROWSER_ARG="
"%PY%" -m scripts.d_demo serve --schema charging_platform_d_verify_20261218 --port 18185 %BROWSER_ARG%
set "RESULT=%ERRORLEVEL%"
if defined BROWSER_ARG pause
exit /b %RESULT%
