@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Запуск интернет-магазина...
start "" http://127.0.0.1:5000
".venv\Scripts\python.exe" app.py
pause
