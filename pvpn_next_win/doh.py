"""DoH alternative-host discovery, ported from DohClient.kt (GPL-3.0).

Queries TXT records under protonpro.xyz via IP-literal DoH endpoints
(Cloudflare / Google), so no system DNS and no SNI hostname is involved.
"""
from __future__ import annotations

import base64
import json
import urllib.request
import urllib.error
import urllib.parse

DOH_PROVIDERS = [
    "https://1.1.1.1/dns-query",
    "https://8.8.8.8/resolve",
    "https://1.0.0.1/dns-query",
    "https://8.8.4.4/resolve",
]


def _base32_nopad(data: bytes) -> str:
    return base64.b32encode(data).decode().rstrip("=")


def query_domain(session_id: str | None, original_host: str) -> str:
    b32 = _base32_nopad(original_host.encode())
    prefix = f"{session_id}." if session_id else ""
    return f"{prefix}d{b32}.protonpro.xyz"


def get_alternative_hosts(session_id: str | None, original_host: str, timeout: float = 10.0) -> list[str]:
    qname = query_domain(session_id, original_host)
    for provider in DOH_PROVIDERS:
        try:
            url = provider + "?" + urllib.parse.urlencode({"name": qname, "type": "TXT"})
            req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
            data = json.loads(body)
            if data.get("Status") != 0:
                continue
            answers = data.get("Answer") or []
            hosts = []
            for ans in answers:
                if ans.get("type") == 16:
                    val = (ans.get("data") or "").strip().strip('"')
                    if val:
                        hosts.append(val)
            if hosts:
                # IPv4 first, like DohFallbackStore.
                hosts.sort(key=lambda h: 0 if ":" not in h else 1)
                return hosts
        except Exception:
            continue
    return []
