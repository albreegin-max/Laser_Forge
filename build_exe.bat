@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Building LaserForge.exe ...
pip install -r requirements.txt pyinstaller -q

pyinstaller --noconfirm --clean ^
  --name LaserForge ^
  --windowed ^
  --onefile ^
  --add-data "profiles;profiles" ^
  --add-data "assets;assets" ^
  --hidden-import=serial.tools.list_ports ^
  --hidden-import=PIL ^
  --hidden-import=svgpathtools ^
  run.py

echo.
echo Готово: dist\LaserForge.exe
pause
