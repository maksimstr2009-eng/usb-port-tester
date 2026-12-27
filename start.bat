@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo [ПОМИЛКА] Python не встановлено або не додано до PATH.
    echo Please run dist\USBPortTester.exe instead, or install Python 3.
    pause
    exit /b 1
)

python "%~dp0pc\main.py"
if errorlevel 1 (
    echo.
    echo Application exited with an error / Програма завершилась з помилкою.
    pause
)
