@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=python"
if exist "D:\ChargingPlatform_MySQL_8.4.13\python\Scripts\python.exe" set "PY=D:\ChargingPlatform_MySQL_8.4.13\python\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=%CD%\.venv\Scripts\python.exe"
if exist ".demo-local\env\Scripts\python.exe" set "PY=%CD%\.demo-local\env\Scripts\python.exe"
"%PY%" -c "import fastapi,uvicorn,pymysql,cryptography,dotenv,sqlalchemy" >nul 2>&1
if errorlevel 1 (
    python -m venv .demo-local\env || goto failed
    ".demo-local\env\Scripts\python.exe" -m pip install -r requirements-web.txt || goto failed
    set "PY=%CD%\.demo-local\env\Scripts\python.exe"
)
"%PY%" -m scripts.screenshot_demo %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.12, MySQL 8.4, Node.js and pnpm.
pause
exit /b 1
