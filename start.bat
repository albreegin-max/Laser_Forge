@echo off
chcp 65001 >nul
title LaserForge
cd /d "%~dp0"

echo ========================================
echo   LaserForge - запуск
echo ========================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ОШИБКА] Python не найден.
    echo Установите Python 3.10+ с https://www.python.org/downloads/
    echo При установке отметьте "Add Python to PATH"
    pause
    exit /b 1
)

echo Проверка зависимостей...
pip install -r requirements.txt -q
if errorlevel 1 (
    echo [ОШИБКА] Не удалось установить зависимости
    pause
    exit /b 1
)

echo.
echo Запуск LaserForge...
python run.py

if errorlevel 1 (
    echo.
    echo Программа завершилась с ошибкой.
    pause
)
