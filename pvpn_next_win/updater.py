"""Self-update from GitHub Releases (https://github.com/7EnKo/pvpn-next-win)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.request

from .version import REPO, VERSION

API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"


def _parse(v: str) -> tuple[int, ...]:
    out = []
    for part in (v or "").strip().lstrip("vV").split("."):
        num = ""
        for ch in part:
            if ch.isdigit():
                num += ch
            else:
                break
        out.append(int(num) if num else 0)
    return tuple(out[:4]) if out else (0,)


def is_newer(remote: str, current: str = VERSION) -> bool:
    return _parse(remote) > _parse(current)


def check_for_update(current: str = VERSION, timeout: int = 15) -> dict | None:
    """Return {'version', 'url', 'notes', 'page'} when a newer release exists."""
    req = urllib.request.Request(API_LATEST, headers={
        "User-Agent": f"pvpn-next-win/{current}",
        "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    tag = data.get("tag_name") or ""
    if not is_newer(tag, current):
        return None
    assets = data.get("assets") or []
    url = ""
    for a in assets:
        name = (a.get("name") or "").lower()
        if name.endswith(".exe") and ("pvpn-next" in name or not url):
            url = a.get("browser_download_url") or url
    return {
        "version": tag.lstrip("vV"),
        "url": url,
        "notes": data.get("body") or "",
        "page": data.get("html_url") or "",
    }


def download(url: str, dest: str, progress=None) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": f"pvpn-next-win/{VERSION}"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return dest


def apply_update(new_exe: str) -> bool:
    """Swap the running exe with `new_exe` after exit and restart the app."""
    if not getattr(sys, "frozen", False):
        return False
    cur = sys.executable
    script = os.path.join(tempfile.gettempdir(), "pvpn-next-update.cmd")
    with open(script, "w", encoding="ascii", errors="ignore") as f:
        f.write("@echo off\r\n")
        f.write("ping -n 3 127.0.0.1 >nul\r\n")
        f.write("for /l %%i in (1,1,30) do (\r\n")
        f.write("  copy /Y \"%s\" \"%s\" >nul 2>&1 && goto done\r\n" % (new_exe, cur))
        f.write("  ping -n 2 127.0.0.1 >nul\r\n")
        f.write(")\r\n")
        f.write(":done\r\n")
        f.write("start \"\" \"%s\"\r\n" % cur)
    subprocess.Popen(["cmd.exe", "/c", "start", "", script], close_fds=True)
    return True
