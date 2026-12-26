"""WireGuard / AmneziaWG config generation for Windows.

The Android client builds its tunnel config natively (ThroneCore/sing-box).
On Windows the equivalent, well-supported path is:

  * plain WireGuard  -> wireguard.exe /installtunnelservice
  * AmneziaWG        -> amneziavpn.exe /installtunnelservice (same .conf format
                        plus Jc/Jmin/Jmax/S1/S2/H1..H4/I1..I5 junk parameters)

This module renders that .conf from a Proton physical server + our keypair.
Defaults mirror the Android AWG settings (Jc=3, Jmin=1, Jmax=3, rest empty).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AwgParams:
    jc: int = 0
    jmin: int = 0
    jmax: int = 0
    s1: int = 0
    s2: int = 0
    s3: int = 0
    s4: int = 0
    h1: str = ""
    h2: str = ""
    h3: str = ""
    h4: str = ""
    i1: str = ""
    i2: str = ""
    i3: str = ""
    i4: str = ""
    i5: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.jc or self.jmin or self.jmax or self.s1 or self.s2
                    or self.h1 or self.h2 or self.h3 or self.h4
                    or self.i1 or self.i2 or self.i3 or self.i4 or self.i5)

    def to_conf_lines(self) -> list[str]:
        lines = []
        if self.jc:
            lines.append(f"Jc = {self.jc}")
        if self.jmin:
            lines.append(f"Jmin = {self.jmin}")
        if self.jmax:
            lines.append(f"Jmax = {self.jmax}")
        if self.s1:
            lines.append(f"S1 = {self.s1}")
        if self.s2:
            lines.append(f"S2 = {self.s2}")
        if self.s3:
            lines.append(f"S3 = {self.s3}")
        if self.s4:
            lines.append(f"S4 = {self.s4}")
        for name, val in (("H1", self.h1), ("H2", self.h2), ("H3", self.h3), ("H4", self.h4),
                          ("I1", self.i1), ("I2", self.i2), ("I3", self.i3),
                          ("I4", self.i4), ("I5", self.i5)):
            if val:
                lines.append(f"{name} = {val}")
        return lines


def build_wireguard_conf(
    *,
    private_key_b64: str,
    server_public_key_b64: str,
    endpoint_ip: str,
    endpoint_port: int = 51820,
    local_ipv4: str = "10.2.0.2",
    local_ipv6: str = "",
    dns_servers: list[str] | None = None,
    allowed_ips: str = "0.0.0.0/0, ::/0",
    awg: AwgParams | None = None,
    persistent_keepalive: int = 25,
) -> str:
    address = local_ipv4 + "/32"
    if local_ipv6:
        address += f", {local_ipv6}/128"
    dns = ", ".join(dns_servers) if dns_servers else "10.2.0.1"
    lines = [
        "[Interface]",
        f"PrivateKey = {private_key_b64}",
        f"Address = {address}",
        f"DNS = {dns}",
    ]
    if awg and awg.enabled:
        lines += awg.to_conf_lines()
    lines += [
        "",
        "[Peer]",
        f"PublicKey = {server_public_key_b64}",
        f"Endpoint = {endpoint_ip}:{endpoint_port}",
        f"AllowedIPs = {allowed_ips}",
        f"PersistentKeepalive = {persistent_keepalive}",
    ]
    return "\n".join(lines) + "\n"


def parse_awg_string(text: str) -> AwgParams:
    """Parse 'Jc=3,Jmin=1,Jmax=3,S1=...,H1=...' style strings."""
    p = AwgParams()
    for part in text.replace("\n", ",").split(","):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k, v = k.strip().lower(), v.strip()
        try:
            if k == "jc":
                p.jc = int(v)
            elif k == "jmin":
                p.jmin = int(v)
            elif k == "jmax":
                p.jmax = int(v)
            elif k == "s1":
                p.s1 = int(v)
            elif k == "s2":
                p.s2 = int(v)
            elif k == "s3":
                p.s3 = int(v)
            elif k == "s4":
                p.s4 = int(v)
            elif k == "h1":
                p.h1 = v
            elif k == "h2":
                p.h2 = v
            elif k == "h3":
                p.h3 = v
            elif k == "h4":
                p.h4 = v
            elif k == "i1":
                p.i1 = v
            elif k == "i2":
                p.i2 = v
            elif k == "i3":
                p.i3 = v
            elif k == "i4":
                p.i4 = v
            elif k == "i5":
                p.i5 = v
        except ValueError:
            continue
    return p
