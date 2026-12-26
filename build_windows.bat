@echo off
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pip
python -m pip install pyinstaller bcrypt Pillow
if exist pvpn-next-windows.spec del /q pvpn-next-windows.spec
python -m PyInstaller --noconfirm --clean --onefile --console --name pvpn-next-windows --add-data "pvpn_next_win/assets;pvpn_next_win/assets" main.py
echo.
echo Done: dist\pvpn-next-windows.exe
pause
