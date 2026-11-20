@echo off
REM Compila Agente Enaap a un .exe (Windows)
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --onefile --windowed --name AgenteEnaap ^
  --icon enaap\assets\enaap.ico ^
  --add-data "enaap\assets;enaap\assets" ^
  --hidden-import win32timezone ^
  run.py
echo.
echo Listo: dist\AgenteEnaap.exe
pause
