"""Windows tunnel management via the official WireGuard / AmneziaWG tools.

Both tools expose the same service interface:
  <tool>.exe /installtunnelservice <config.conf>
  <tool>.exe /uninstalltunnelservice <name>
The service name is the config file basename without extension.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

TUNNEL_NAME = "pvpn-next"

CANDIDATES = [
    # (env override, [relative search dirs], exe names in priority order)
    ("PVPN_WIREGUARD_EXE", [r"C:\Program Files\WireGuard"], ["wireguard.exe"]),
    ("PVPN_AMNEZIAWG_EXE", [r"C:\Program Files\AmneziaWG"], ["amneziavpn.exe", "amneziawg.exe"]),
]


def find_tunnel_tool() -> tuple[str, str] | None:
    """Returns (kind, path) where kind is 'amneziawg' or 'wireguard'."""
    # explicit env overrides first
    for env_name, _dirs, _names in CANDIDATES:
        val = os.environ.get(env_name, "")
        if val and os.path.isfile(val):
            kind = "amneziawg" if "amnezia" in val.lower() else "wireguard"
            return kind, val
    # bundled next to our exe / cwd: engine\amneziavpn.exe etc.
    here = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd()
    for sub in ("engine", ".", "tools"):
        d = os.path.join(here, sub)
        for name in ("amneziavpn.exe", "amneziawg.exe"):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return "amneziawg", p
        for name in ("wireguard.exe",):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return "wireguard", p
    # Program Files, AmneziaWG preferred (supports junk params)
    for kind, dirs, names in (
        ("amneziawg", [r"C:\Program Files\AmneziaWG"], ["amneziavpn.exe", "amneziawg.exe"]),
        ("wireguard", [r"C:\Program Files\WireGuard"], ["wireguard.exe"]),
    ):
        for d in dirs:
            for n in names:
                p = os.path.join(d, n)
                if os.path.isfile(p):
                    return kind, p
    # PATH
    for name, kind in (("amneziavpn.exe", "amneziawg"), ("amneziawg.exe", "amneziawg"),
                       ("wireguard.exe", "wireguard")):
        p = shutil.which(name)
        if p:
            return kind, p
    return None


def _run(tool: str, args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run([tool] + args, capture_output=True, text=True, timeout=60)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except Exception as e:
        return -1, str(e)


def install_tunnel(config_path: str) -> tuple[bool, str]:
    found = find_tunnel_tool()
    if not found:
        return False, (
            "Не найден wireguard.exe / amneziavpn.exe. Установите WireGuard "
            "(https://www.wireguard.com/install/) или AmneziaWG "
            "(https://github.com/amnezia-vpn/amneziawg-windows-client/releases) "
            "и повторите. Конфиг уже сохранён рядом с программой."
        )
    _kind, tool = found
    code, out = _run(tool, ["/installtunnelservice", os.path.abspath(config_path)])
    if code == 0:
        return True, out.strip() or "Туннель установлен."
    return False, f"Ошибка установки туннеля (код {code}): {out.strip()}"


def uninstall_tunnel(name: str = TUNNEL_NAME) -> tuple[bool, str]:
    found = find_tunnel_tool()
    if not found:
        return False, "wireguard.exe / amneziavpn.exe не найден."
    _kind, tool = found
    code, out = _run(tool, ["/uninstalltunnelservice", name])
    return code == 0, out.strip()


def tunnel_status(name: str = TUNNEL_NAME) -> str:
    """Best-effort status via sc.exe. Returns 'up', 'down' or 'unknown'."""
    for svc in (f"WireGuardTunnel${name}", f"AmneziaWGTunnel${name}", name):
        try:
            proc = subprocess.run(["sc.exe", "query", svc], capture_output=True, text=True, timeout=15)
            out = (proc.stdout or "").lower()
            if "running" in out:
                return "up"
            if "stopped" in out:
                return "down"
        except Exception:
            pass
    return "unknown"
