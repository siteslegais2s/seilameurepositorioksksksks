@echo off
REM Gera o .exe no Windows (precisa do Python 3.10+ instalado: python.org)
python -m pip install --upgrade pyinstaller pillow certifi
python -m PyInstaller --noconfirm --onefile --windowed --name imporblox --icon assets/icon.ico --add-data "assets;assets" --collect-data certifi desktop_app.py
echo.
echo Pronto: dist\imporblox.exe
pause
