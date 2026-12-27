# PVPN-Next for Windows

Windows client on **Kotlin + Compose Multiplatform (JVM)** — the same UI stack as the original Android app (Jetpack Compose).
Theme (ProtonNextTheme: Cinder #0C0C14, BalticSea #1C1B24, Bastille #292733, CornflowerBlue #6D4AFF, PuertoRico #4AB89A),
screens and API flow are ported from Proton VPN-Next (Android, GPL-3.0).

Unofficial client, not affiliated with Proton AG.

## Run

Needs Java 17+ (https://adoptium.net).

    java -jar pvpn-next.jar        # GUI
    java -jar pvpn-next.jar --version

Tunnel needs WireGuard or AmneziaWG installed (admin rights for tunnel install).

## UI

Home (big connect button, status, server, recents) / Countries (search, tap to connect) /
Settings (split tunnelling, API bypass, AmneziaWG, DNS, certificate, logout) + bottom navigation.

## CLI

guest, servers, list-servers, connect <name>, disconnect, status,
split|ru-direct|lan|keep-ssh on|off, exclude add|remove|list, version.

Data: %LOCALAPPDATA%\PVPN-Next

## Build

    set JAVA_HOME=C:\Program Files\Java\jdk-17
    gradlew.bat :app:fatJar     # app\build\libs\pvpn-next.jar

## License

GPL-3.0-or-later (LICENSE). Ported from Proton VPN-Next (C) SMH01.
