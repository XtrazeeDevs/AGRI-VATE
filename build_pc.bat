@echo off
setlocal
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onefile --name TodorokiMarket run_pc.py
echo.
echo Build finished. Look in the dist folder for TodorokiMarket.exe
pause
