"""API transport with bypass strategies, ported from NetworkModule.kt /
ProxyEndpoints.kt / DohFallbackInterceptor.kt (GPL-3.0).

Strategies:
  direct          https://vpn-api.proton.me
  cloudflare      https://pkvnext.smh01.workers.dev/api  (path routing)
  deno            https://protonvpn-next-web--main.smh01-mirrors.deno.net/api/
  mirrors         direct host, but on failure retry via DoH-discovered IPs
                  (Host header + SNI stay vpn-api.proton.me)
  custom_proxy    HTTP or SOCKS5 proxy for API requests only
  event           rotating bypass URL fetched from a remote JSON config
  auto            try direct -> mirrors-IP -> cloudflare -> deno (first success wins)

Implemented with stdlib urllib so the frozen exe needs no extra wheels.
SOCKS5 is implemented minimally (no-auth and user/pass).
"""
from __future__ import annotations

import json
import socket
import ssl
import struct
import urllib.request
import urllib.error
import urllib.parse
from dataclasses import dataclass, field

from . import doh as doh_mod

DIRECT_BASE = "https://vpn-api.proton.me"
CLOUDFLARE_BASE = "https://pkvnext.smh01.workers.dev/api"
DENO_BASE = "https://protonvpn-next-web--main.smh01-mirrors.deno.net/api/"

# Fallback event-bypass config locations (same idea as the Android client:
# website-published JSON). The first reachable one wins.
EVENT_CONFIG_URLS = [
    "https://home.smh01.net.eu.org/event-bypass.json",
    "https://pkvnext.smh01.workers.dev/event-bypass.json",
]

STRATEGIES = ("auto", "direct", "cloudflare", "deno", "mirrors", "custom_proxy", "event")


@dataclass
class ProxyConfig:
    type: str = "socks"  # http | socks
    host: str = ""
    port: int = 1080
    username: str = ""
    password: str = ""

    def as_url(self) -> str:
        auth = ""
        if self.username:
            auth = urllib.parse.quote(self.username, safe="")
            if self.password:
                auth += ":" + urllib.parse.quote(self.password, safe="")
            auth += "@"
        scheme = "socks5" if self.type == "socks" else "http"
        return f"{scheme}://{auth}{self.host}:{self.port}"


@dataclass
class TransportConfig:
    strategy: str = "auto"
    proxy: ProxyConfig = field(default_factory=ProxyConfig)
    custom_base: str = ""  # user-supplied mirror base, e.g. https://.../api
    event_url: str = ""    # explicit event-bypass.json URL override
    timeout: float = 30.0
    spoof_country: str = ""  # 2-letter code or ""


class ProtonApiError(Exception):
    def __init__(self, http_status: int, code: int | None, message: str, body: str = ""):
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.message = message
        self.body = body


def proxy_url_for_path(base: str, path: str) -> str:
    """ProxyEndpoints.apiUrl() path-routing variant."""
    base = base.rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return base + path


class _Socks5Handler(urllib.request.BaseHandler):
    """Minimal SOCKS5 handler (no-auth / user-pass, remote DNS)."""

    def __init__(self, proxy: ProxyConfig):
        self.proxy = proxy

    def socks5_open(self, req):
        host = urllib.parse.urlparse(req.full_url).hostname
        port = urllib.parse.urlparse(req.full_url).port or 443
        sock = socket.create_connection((self.proxy.host, self.proxy.port), timeout=30)
        try:
            # greeting
            if self.proxy.username:
                sock.sendall(b"\x05\x02\x00\x02")
            else:
                sock.sendall(b"\x05\x01\x00")
            resp = _recv_exact(sock, 2)
            if resp[1] == 2:
                u = self.proxy.username.encode()
                p = self.proxy.password.encode()
                sock.sendall(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
                _recv_exact(sock, 2)
            elif resp[1] != 0:
                raise OSError("SOCKS5 auth failed")
            # CONNECT with remote DNS (ATYP=3)
            h = host.encode()
            sock.sendall(b"\x05\x01\x00\x03" + bytes([len(h)]) + h + struct.pack("!H", port))
            head = _recv_exact(sock, 4)
            atyp = head[3]
            if atyp == 1:
                _recv_exact(sock, 6)
            elif atyp == 3:
                ln = _recv_exact(sock, 1)[0]
                _recv_exact(sock, ln + 2)
            elif atyp == 4:
                _recv_exact(sock, 18)
            if head[1] != 0:
                raise OSError(f"SOCKS5 connect failed code {head[1]}")
            ctx = ssl.create_default_context()
            ssock = ctx.wrap_socket(sock, server_hostname=host)
            return self._request_over(ssock, req)
        except Exception:
            try:
                sock.close()
            except Exception:
                pass
            raise

    def _request_over(self, ssock, req):
        parsed = urllib.parse.urlparse(req.full_url)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        headers = dict(req.header_items())
        lines = [f"{req.get_method()} {path} HTTP/1.1", f"Host: {parsed.netloc}"]
        for k, v in headers.items():
            if k.lower() == "host":
                continue
            lines.append(f"{k}: {v}")
        data = req.data
        if data is not None:
            lines.append(f"Content-Length: {len(data)}")
        lines.append("Connection: close")
        raw = ("\r\n".join(lines) + "\r\n\r\n").encode()
        if data:
            raw += data
        ssock.sendall(raw)
        # Read status line + headers, then body (close-delimited).
        f = ssock.makefile("rb")
        status_line = f.readline().decode("iso-8859-1").strip()
        parts = status_line.split(" ", 2)
        status = int(parts[1]) if len(parts) > 1 else 0
        hdrs = {}
        while True:
            line = f.readline().decode("iso-8859-1").strip()
            if not line:
                break
            if ":" in line:
                k, v = line.split(":", 1)
                hdrs[k.strip()] = v.strip()
        body = f.read()
        if hdrs.get("Transfer-Encoding", "").lower() == "chunked":
            body = _decode_chunked(body)
        resp = urllib.request.addinfourl(f, hdrs, req.full_url)
        resp.code = status
        resp.msg = status_line
        # Wrap body bytes into a readable file-like via BytesIO response.
        import io

        out = urllib.request.addinfourl(io.BytesIO(body), hdrs, req.full_url)
        out.code = status
        out.msg = status_line
        return out


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise OSError("connection closed")
        buf += chunk
    return buf


def _decode_chunked(data: bytes) -> bytes:
    out = b""
    i = 0
    while i < len(data):
        j = data.find(b"\r\n", i)
        if j < 0:
            break
        size = int(data[i:j].split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out += data[j + 2 : j + 2 + size]
        i = j + 2 + size + 2
    return out


def _looks_chunked(data: bytes) -> bool:
    """Heuristic: body starts with a hex chunk-size line."""
    if not data:
        return False
    first = data.split(b"\r\n", 1)[0].strip()
    try:
        int(first.split(b";")[0], 16)
    except Exception:
        return False
    return all(c in b"0123456789abcdefABCDEF" for c in first.split(b";")[0])


class ApiTransport:
    def __init__(self, config: TransportConfig, user_agent: str, app_version_header: str):
        self.cfg = config
        self.user_agent = user_agent
        self.app_version_header = app_version_header
        self._alt_ip_cache: dict[str, list[str]] = {}
        self._event_base: str | None = None
        self._event_tried = False

    # -- public ------------------------------------------------------------
    def request_json(self, method: str, path: str, payload: dict | None = None,
                     access_token: str | None = None, session_id: str | None = None,
                     extra_headers: dict | None = None, session_hint: str | None = None) -> dict:
        """Returns parsed JSON. Raises ProtonApiError on HTTP/API errors,
        or OSError/urllib.error.URLError on transport failure."""
        strategy = self.cfg.strategy or "auto"
        attempts: list[tuple[str, str]] = []  # (label, base_url or special)
        if strategy == "auto":
            attempts = [("direct", DIRECT_BASE), ("mirrors", "mirrors"),
                        ("cloudflare", CLOUDFLARE_BASE), ("deno", DENO_BASE)]
        elif strategy == "direct":
            attempts = [("direct", DIRECT_BASE)]
        elif strategy == "cloudflare":
            attempts = [("cloudflare", CLOUDFLARE_BASE)]
        elif strategy == "deno":
            attempts = [("deno", DENO_BASE)]
        elif strategy == "mirrors":
            attempts = [("mirrors", "mirrors")]
        elif strategy == "custom_proxy":
            attempts = [("custom_proxy", DIRECT_BASE)]
        elif strategy == "event":
            attempts = [("event", "event")]
        else:
            attempts = [("direct", DIRECT_BASE)]

        last_exc: Exception | None = None
        for label, base in attempts:
            try:
                return self._attempt(label, base, method, path, payload,
                                     access_token, session_id, extra_headers, session_hint)
            except ProtonApiError:
                raise  # server answered; do not fall through to next mirror
            except Exception as e:  # transport failure -> try next strategy
                last_exc = e
                continue
        raise last_exc if last_exc else OSError("all strategies failed")

    # -- internals ---------------------------------------------------------
    def _headers(self, access_token, session_id, extra_headers):
        h = {
            "User-Agent": self.user_agent,
            "x-pm-appversion": self.app_version_header,
            "x-pm-apiversion": "4",
            "Accept": "application/vnd.protonmail.v1+json",
            "Content-Type": "application/json",
        }
        if access_token:
            h["Authorization"] = f"Bearer {access_token}"
        if session_id:
            h["x-pm-uid"] = session_id
        if self.cfg.spoof_country and len(self.cfg.spoof_country) == 2:
            h["x-pm-country"] = self.cfg.spoof_country.upper()
        if extra_headers:
            h.update(extra_headers)
        return h

    def _attempt(self, label, base, method, path, payload, access_token, session_id, extra_headers, session_hint):
        headers = self._headers(access_token, session_id, extra_headers)
        body = json.dumps(payload).encode() if payload is not None else None

        if label == "mirrors":
            return self._attempt_mirrors(method, path, body, headers, session_hint or session_id)
        if label == "event":
            ev = self._resolve_event_base()
            if not ev:
                raise OSError("event bypass config unavailable")
            base = ev
        if label == "custom_proxy":
            return self._attempt_custom(method, path, body, headers)

        url = proxy_url_for_path(base, path) if base != DIRECT_BASE else DIRECT_BASE.rstrip("/") + path
        return self._do_http(method, url, body, headers, opener=None)

    def _attempt_mirrors(self, method, path, body, headers, session_hint):
        host = urllib.parse.urlparse(DIRECT_BASE).hostname
        ips = self._alt_ip_cache.get(host)
        if not ips:
            ips = doh_mod.get_alternative_hosts(session_hint, host)
            if ips:
                self._alt_ip_cache[host] = ips
        if not ips:
            raise OSError("no alternative hosts discovered via DoH")
        last_exc = None
        for ip in ips:
            try:
                return self._do_http_ip(method, ip, host, path, body, headers)
            except ProtonApiError:
                raise
            except Exception as e:
                last_exc = e
        raise last_exc or OSError("mirrors failed")

    def _attempt_custom(self, method, path, body, headers):
        p = self.cfg.proxy
        url = DIRECT_BASE.rstrip("/") + path
        if p.type == "http" and p.host:
            proxy_url = p.as_url()
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"https": proxy_url, "http": proxy_url}))
            return self._do_http(method, url, body, headers, opener=opener)
        if p.type == "socks" and p.host:
            opener = urllib.request.build_opener(_Socks5Handler(p))
            return self._do_http(method, url, body, headers, opener=opener)
        if self.cfg.custom_base:
            url = proxy_url_for_path(self.cfg.custom_base, path)
            return self._do_http(method, url, body, headers, opener=None)
        raise OSError("custom proxy not configured")

    def _resolve_event_base(self) -> str | None:
        if self._event_tried:
            return self._event_base
        self._event_tried = True
        urls = ([self.cfg.event_url] if self.cfg.event_url else []) + EVENT_CONFIG_URLS
        for u in urls:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": self.user_agent})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8", "replace"))
                base = _event_base_from_config(data)
                if base:
                    self._event_base = base
                    return base
            except Exception:
                continue
        return None

    def _do_http(self, method, url, body, headers, opener):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        open_fn = opener.open if opener else urllib.request.urlopen
        try:
            with open_fn(req, timeout=self.cfg.timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return _parse_api_json(raw, resp.status)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace") if e.fp else ""
            raise _api_error(e.code, raw) from e

    def _do_http_ip(self, method, ip, hostname, path, body, headers):
        # Connect to the IP, but keep SNI + certificate verification against the
        # real hostname (what OkHttp does with the Host-header rewrite). urllib
        # would verify against the IP literal, so do this over a raw socket.
        ctx = ssl.create_default_context()
        raw_sock = socket.create_connection((ip, 443), timeout=self.cfg.timeout)
        try:
            ssock = ctx.wrap_socket(raw_sock, server_hostname=hostname)
        except Exception:
            try:
                raw_sock.close()
            except Exception:
                pass
            raise
        try:
            lines = [f"{method} {path} HTTP/1.1", f"Host: {hostname}"]
            for k, v in headers.items():
                if k.lower() == "host":
                    continue
                lines.append(f"{k}: {v}")
            if body is not None:
                lines.append(f"Content-Length: {len(body)}")
            lines.append("Connection: close")
            payload_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode()
            if body:
                payload_bytes += body
            ssock.sendall(payload_bytes)
            f = ssock.makefile("rb")
            status_line = f.readline().decode("iso-8859-1").strip()
            parts = status_line.split(" ", 2)
            status = int(parts[1]) if len(parts) > 1 else 0
            hdrs = {}
            while True:
                line = f.readline().decode("iso-8859-1").strip()
                if not line:
                    break
                if ":" in line:
                    k, v = line.split(":", 1)
                    hdrs[k.strip()] = v.strip()
            resp_body = f.read()
            # Proton's alternative-IP frontend sends chunked bodies without a
            # Transfer-Encoding header; detect the chunk framing by shape.
            if hdrs.get("Transfer-Encoding", "").lower() == "chunked" or _looks_chunked(resp_body):
                resp_body = _decode_chunked(resp_body)
            raw = resp_body.decode("utf-8", "replace")
            if status >= 400:
                raise _api_error(status, raw)
            return _parse_api_json(raw, status)
        finally:
            try:
                ssock.close()
            except Exception:
                pass


def _parse_api_json(raw: str, status: int) -> dict:
    try:
        data = json.loads(raw) if raw else {}
    except Exception:
        data = {}
    return data


def _api_error(status: int, raw: str) -> ProtonApiError:
    code = None
    msg = raw[:500]
    try:
        data = json.loads(raw)
        code = data.get("Code")
        msg = data.get("Error") or msg
    except Exception:
        pass
    return ProtonApiError(status, code, f"HTTP {status} (Code={code}): {msg}", raw)


def _event_base_from_config(data) -> str | None:
    """Accept several plausible event-bypass.json shapes; first https base wins."""
    candidates = []
    if isinstance(data, dict):
        for key in ("url", "base", "baseUrl", "apiBase", "proxy"):
            if isinstance(data.get(key), str):
                candidates.append(data[key])
        for key in ("routes", "entries", "bypasses", "events", "mirrors"):
            v = data.get(key)
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        for k in ("url", "base", "baseUrl", "apiBase"):
                            if isinstance(item.get(k), str):
                                candidates.append(item[k])
                    elif isinstance(item, str):
                        candidates.append(item)
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                for k in ("url", "base", "baseUrl", "apiBase"):
                    if isinstance(item.get(k), str):
                        candidates.append(item[k])
            elif isinstance(item, str):
                candidates.append(item)
    for c in candidates:
        c = c.strip()
        if c.startswith("https://"):
            return c.rstrip("/")
    return None
