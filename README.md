# Proton VPN-Next для Windows (неофициальный порт)

Windows-версия мобильного клиента **Proton VPN-Next** (Android, GPL-3.0):
<https://gitlab.com/vpn-next-group/proton-vpn-next>

Это **неофициальный** клиент. Он не аффилирован с Proton AG и не является
официальным продуктом Proton. Используйте на свой страх и риск.

## Установка (готовый exe)

1. Скачайте последний `pvpn-next-windows.exe` со страницы
   [Releases](https://github.com/7EnKo/pvpn-next-win/releases/latest).
2. Либо запустите установщик из папки `installer` (`install.cmd`): он скачает
   последний релиз в `%LOCALAPPDATA%\Programs\PVPN-Next` и создаст ярлыки
   на рабочем столе и в меню «Пуск» (права администратора не нужны).
3. Для туннеля нужен установленный **WireGuard**
   (<https://www.wireguard.com/install/>) или **AmneziaWG**
   (<https://github.com/amnezia-vpn/amneziawg-windows-client/releases>).
   Программа сама ищет их в `C:\Program Files\...`, рядом с exe (`engine\`)
   и в PATH. Установка туннеля требует прав администратора.

## Что умеет (как мобильное приложение)

- **Гостевой вход без аккаунта** — анонимная сессия (`/auth/v4/sessions`)
  + апгрейд в гостевую (`/auth/v4/credentialless`), с эмуляцией Android-устройства.
- **Вход по аккаунту Proton** — SRP + 2FA (нужен пакет `bcrypt`).
- **API Bypass стратегии**:
  - `auto` — direct → DoH-зеркала Proton → Cloudflare → Deno (первый ответивший);
  - `direct` — `https://vpn-api.proton.me`;
  - `mirrors` — альтернативные IP Proton API через DoH;
  - `cloudflare` — `https://pkvnext.smh01.workers.dev/api`;
  - `deno` — `https://protonvpn-next-web--main.smh01-mirrors.deno.net/api/`;
  - `custom_proxy` — свой HTTP/SOCKS5-прокси только для API-запросов;
  - `event` — ротируемый bypass-URL из удалённого JSON-конфига.
- **Регистрация WireGuard-сертификата** (`/vpn/v1/certificate`).
- **Список серверов** Proton (`/vpn/v2/logicals`), кэш, FREE-подсветка.
- **Подключение** — генерация `.conf` для WireGuard / AmneziaWG
  (Jc/Jmin/Jmax/S1/S2/H1–H4/I1–I5) и установка туннеля через
  `wireguard.exe` / `amneziavpn.exe`.
- **GUI в стиле мобильного приложения** (Tkinter): вкладки
  «Главная» / «Страны» / «Настройки», большая кнопка подключения,
  экраны Split Tunneling, API Bypass, AmneziaWG, DNS, сертификат.
  Состояние общее с CLI (одни и те же файлы настроек и сессии).
- **CLI** с командами: `guest`, `login`, `autosetup`, `fetch-servers`,
  `list-servers`, `connect`, `disconnect`, `status`, `register-cert`,
  `cert-info`, `set-bypass`, `set-awg`, `whoami`, `logout`, `update`,
  `exclude`, `split`, `ru-direct`, `lan`, `keep-ssh`, `version`.

## Раздельное туннелирование (Split Tunneling)

Аналог «Split Tunneling» из Android-приложения: указанные адреса идут
мимо VPN, остальной трафик — через туннель (через `AllowedIPs`-комплемент).

```powershell
pvpn-next-windows.exe split on                 # включить
pvpn-next-windows.exe exclude add 1.2.3.4      # IP или CIDR
pvpn-next-windows.exe exclude add example.com  # домен (резолвится при подключении)
pvpn-next-windows.exe exclude remove 1.2.3.4
pvpn-next-windows.exe exclude list
pvpn-next-windows.exe ru-direct on             # все российские IPv4 напрямую
pvpn-next-windows.exe lan on                   # локальная сеть мимо VPN
pvpn-next-windows.exe keep-ssh on              # не рвать текущие SSH-сессии
```

`ru-direct` использует список российских префиксов
(ipverse/rir-ip, ~8700 префиксов), кэшируется в файле `.ru-cidrs.txt`.
`keep-ssh` автоматически добавляет в исключения IP ваших активных SSH-соединений
(порты 22 и 7777 по умолчанию) — туннель не обрывает удалённый доступ.

## Обновления

`pvpn-next-windows.exe update` (или кнопка «Проверить обновления» в GUI)
сверяется с GitHub Releases и, если есть новая версия, скачивает и
подменяет exe.

## Сборка exe

Нужны Python 3.11+ и интернет. В папке проекта:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

или двойной клик по `build_windows.bat`. Результат: `dist\pvpn-next-windows.exe`.
Сборка в CI: GitHub Actions (`.github/workflows/build.yml`) собирает exe на
каждый push и прикладывает его к релизу на тег `v*`.

## Запуск без сборки (из исходников)

```powershell
python -m pip install bcrypt
python main.py            # GUI
python -m pvpn_next_win guest
python -m pvpn_next_win list-servers
python -m pvpn_next_win connect NL-FREE#79
```

## Быстрый старт (exe)

```powershell
.\pvpn-next-windows.exe autosetup            # гость + сертификат + серверы
.\pvpn-next-windows.exe list-servers
.\pvpn-next-windows.exe connect NL-FREE#79   # от администратора
.\pvpn-next-windows.exe disconnect
```

Настройки лежат рядом с exe: `pvpn-next-settings.json`,
сессия — `pvpn-next-session.json`, конфиг туннеля — `pvpn-next.conf`.

## Капча

Если Proton попросит Human Verification, CLI/GUI подскажет URL и команду
повтора с `--captcha-token <TOKEN>`.

## English (short)

Unofficial Windows port of the Proton VPN-Next Android client (GPL-3.0).
Grab `pvpn-next-windows.exe` from Releases, or run `installer\install.cmd`.
Requires WireGuard or AmneziaWG for the tunnel. GUI mirrors the mobile app
(Home / Countries / Settings, split tunnelling, API bypass, AmneziaWG, DNS,
certificate). CLI: `guest`, `connect <server>`, `disconnect`, `status`,
`exclude add <ip|domain>`, `split on|off`, `ru-direct on|off`, `lan on|off`,
`keep-ssh on|off`, `update`, `version`.

## Лицензия

GPL-3.0-or-later (см. `LICENSE`). Код API перенесён из Android-проекта
Proton VPN-Next (Copyright © SMH01). Сохраняйте заголовки лицензий при
распространении.
