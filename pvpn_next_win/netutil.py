"""IPv4 helpers + Windows network probes used by split tunnelling.

The Windows tunnel runs as the official WireGuard/AmneziaWG service, which
only understands an explicit AllowedIPs list.  "Split tunnelling" (Android:
"Раздельное туннелирование") is therefore implemented by giving the peer the
*complement* of the excluded ranges: 0.0.0.0/0 minus what must stay outside
(И LAN, российские адреса, свои IP/домены, текущие SSH-сессии).
"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
import subprocess
import urllib.request

LAN_V4 = [
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
    "127.0.0.0/8", "100.64.0.0/10", "224.0.0.0/4", "255.255.255.255/32",
]

# Ready-made country prefix list (RIR data, aggregated).
RU_LIST_URL = ("https://raw.githubusercontent.com/ipverse/rir-ip/master/"
               "country/ru/ipv4-aggregated.txt")

_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def normalize_cidr(text: str) -> str | None:
    t = (text or "").strip()
    if _IPV4.match(t):
        t += "/32"
    try:
        return str(ipaddress.IPv4Network(t, strict=False))
    except Exception:
        return None


def is_ipv4_cidr(text: str) -> bool:
    return normalize_cidr(text) is not None


def complement_of_default(excluded: list[str]) -> list[str]:
    """Prefixes covering 0.0.0.0/0 minus `excluded` (collapsed, minimal)."""
    nets = []
    for e in excluded:
        n = normalize_cidr(e)
        if n:
            nets.append(ipaddress.IPv4Network(n))
    if not nets:
        return ["0.0.0.0/0"]
    merged = list(ipaddress.collapse_addresses(nets))
    out = []
    cur = 0
    last = 2 ** 32 - 1
    for n in merged:
        s = int(n.network_address)
        e = int(n.broadcast_address)
        if s > cur:
            out += ipaddress.summarize_address_range(
                ipaddress.IPv4Address(cur), ipaddress.IPv4Address(s - 1))
        cur = e + 1
    if cur <= last:
        out += ipaddress.summarize_address_range(
            ipaddress.IPv4Address(cur), ipaddress.IPv4Address(last))
    return [str(n) for n in out]


def established_peers(ports: set[int]) -> list[str]:
    """Remote IPv4 of established TCP sessions whose local port is in `ports`."""
    peers: set[str] = set()
    try:
        out = subprocess.run(["netstat", "-no", "-p", "tcp"], capture_output=True,
                             text=True, timeout=15).stdout or ""
    except Exception:
        return []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].upper() == "TCP" and parts[3].upper() == "ESTABLISHED":
            local, foreign = parts[1], parts[2]
            try:
                lport = int(local.rsplit(":", 1)[1])
            except Exception:
                continue
            if lport in ports:
                host = foreign.rsplit(":", 1)[0]
                if _IPV4.match(host):
                    peers.add(host + "/32")
    return sorted(peers)


def resolve_ipv4(domain: str) -> list[str]:
    out: set[str] = set()
    try:
        for info in socket.getaddrinfo(domain.strip(), None, socket.AF_INET):
            out.add(info[4][0] + "/32")
    except Exception:
        pass
    return sorted(out)


def load_ru_cidrs(cache_path: str, download: bool = True, timeout: int = 25) -> list[str]:
    """Russian IPv4 prefixes: cached file if present, otherwise download once."""
    def read_file(path: str) -> list[str]:
        nets = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if is_ipv4_cidr(line):
                        nets.append(line)
        except Exception:
            pass
        return nets

    nets = read_file(cache_path)
    if nets or not download:
        return nets
    try:
        req = urllib.request.Request(RU_LIST_URL, headers={
            "User-Agent": "pvpn-next-win/" + _version()})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read().decode("utf-8", "ignore")
        tmp = cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, cache_path)
        nets = read_file(cache_path)
    except Exception:
        nets = []
    return nets


def _version() -> str:
    try:
        from .version import VERSION
        return VERSION
    except Exception:
        return "0"
