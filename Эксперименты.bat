@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" src\experiments.py
if errorlevel 1 goto fail
"%PY%" src\demo.py
if errorlevel 1 goto fail
"%PY%" src\make_report.py
if errorlevel 1 goto fail
echo Отчёт и программа готовы.
pause
exit /b 0
:fail
echo Остановка из-за ошибки.
pause
exit /b 1
