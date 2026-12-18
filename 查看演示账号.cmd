@echo off
setlocal
set "F=%LOCALAPPDATA%\ChargeFlow\charging_platform_d_verify_20261219_88"
for %%i in ("%F%\*.txt") do if exist "%%~fi" (
    start "" notepad.exe "%%~fi"
    exit /b 0
)
echo Please start the demo first.
pause
