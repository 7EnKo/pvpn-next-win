# Build pvpn-next-windows.exe on Windows (run in PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --upgrade pip
python -m pip install pyinstaller bcrypt Pillow

# One-file console build: CLI prints output, GUI hides its console itself.
python -m PyInstaller --noconfirm --clean --onefile --console `
    --name pvpn-next-windows `
    --add-data "pvpn_next_win/assets;pvpn_next_win/assets" `
    main.py

Write-Host ""
Write-Host "Done: .\dist\pvpn-next-windows.exe"
Write-Host "Optional: copy amneziavpn.exe / wireguard.exe next to the exe (or install AmneziaWG/WireGuard)."
