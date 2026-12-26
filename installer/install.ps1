# PVPN-Next Windows installer (per-user, no admin rights needed)
# Usage: powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"

$Repo = "7EnKo/pvpn-next-win"
$AppName = "PVPN-Next"
$ExeName = "pvpn-next-windows.exe"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\PVPN-Next"
$Url = "https://github.com/$Repo/releases/latest/download/$ExeName"

Write-Host "Downloading $ExeName ..."
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
$Target = Join-Path $Dest $ExeName
$Tmp = "$Target.download"

$ProgressPreference = "SilentlyContinue"
Invoke-WebRequest -Uri $Url -OutFile $Tmp -UseBasicParsing
Move-Item -Force $Tmp $Target

Write-Host "Installed to $Dest"

function New-Shortcut($LinkPath, $TargetPath, $WorkDir) {
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($LinkPath)
    $lnk.TargetPath = $TargetPath
    $lnk.WorkingDirectory = $WorkDir
    $lnk.IconLocation = $TargetPath + ",0"
    $lnk.Save()
}

$Desktop = [Environment]::GetFolderPath("Desktop")
$StartMenu = Join-Path ([Environment]::GetFolderPath("Programs")) $AppName
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
New-Shortcut (Join-Path $Desktop "$AppName.lnk") $Target $Dest
New-Shortcut (Join-Path $StartMenu "$AppName.lnk") $Target $Dest

Write-Host "Shortcuts created: Desktop and Start Menu."

$wg = "$env:ProgramFiles\WireGuard\wireguard.exe"
$awg = "$env:ProgramFiles\AmneziaWG\amneziawg.exe"
if ((Test-Path $wg) -or (Test-Path $awg)) {
    Write-Host "WireGuard engine found."
} else {
    Write-Host "NOTE: WireGuard or AmneziaWG is not installed yet."
    Write-Host "      Install one of them to bring the tunnel up:"
    Write-Host "      https://www.wireguard.com/install/"
    Write-Host "      https://github.com/amnezia-vpn/amneziawg-windows-client/releases"
}

Write-Host ""
Write-Host "Done. Launch $AppName from the Desktop shortcut."
Write-Host "CLI: `"$Target`" --help"
