"""Application core: session, login, servers, connect. Platform-neutral
except for the Windows tunnel step in tunnel.py."""
from __future__ import annotations

import json
import os
import sys
import time

from . import device as device_mod
from .crypto_keys import generate_vpn_keypair
from .proton_api import ProtonClient, SessionStore
from .transport import ApiTransport, ProtonApiError, ProxyConfig, TransportConfig
from .wg_config import AwgParams, build_wireguard_conf, parse_awg_string


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_path(name: str) -> str:
    return os.path.join(app_dir(), name)


DEFAULT_SETTINGS = {
    "strategy": "auto",
    "proxy_type": "socks",
    "proxy_host": "",
    "proxy_port": 1080,
    "proxy_username": "",
    "proxy_password": "",
    "custom_base": "",
    "event_url": "",
    "spoof_country": "",
    "awg": "Jc=3,Jmin=1,Jmax=3",
    "use_awg": True,
    "dns": "10.2.0.1",
    "locale": "en",
    # -- certificate management (Android "Управление сертификатом") ------
    "extended_cert": True,
    # -- split tunnelling (Android "Раздельное туннелирование") -----------
    "split_tunnel_enabled": False,
    "excluded_ips": [],
    "excluded_domains": [],
    "ru_direct": False,
    "allow_lan": True,
    "keep_ssh": True,
    "ssh_ports": [22, 7777],
    # -- misc ---------------------------------------------------------------
    "last_server": "",
    "recent_servers": [],
    "check_updates": True,
}


class AppCore:
    def __init__(self):
        self.store_path = data_path("pvpn-next-session.json")
        self.settings_path = data_path("pvpn-next-settings.json")
        self.servers_path = data_path("pvpn-next-servers.json")
        self.conf_path = data_path("pvpn-next.conf")
        self.last_cert_backup = ""
        self.ru_list_path = data_path("ru-ipv4.txt")
        self.store = SessionStore.load(self.store_path)
        self.settings = dict(DEFAULT_SETTINGS)
        try:
            with open(self.settings_path, "r", encoding="utf-8") as f:
                self.settings.update(json.load(f))
        except Exception:
            pass
        self.transport = self._build_transport()
        self.client = ProtonClient(self.transport, self.store)

    # -- setup -------------------------------------------------------------
    def _build_transport(self) -> ApiTransport:
        s = self.settings
        cfg = TransportConfig(
            strategy=s.get("strategy", "auto"),
            proxy=ProxyConfig(
                type=s.get("proxy_type", "socks"), host=s.get("proxy_host", ""),
                port=int(s.get("proxy_port", 1080) or 1080),
                username=s.get("proxy_username", ""), password=s.get("proxy_password", "")),
            custom_base=s.get("custom_base", ""),
            event_url=s.get("event_url", ""),
            spoof_country=s.get("spoof_country", ""),
        )
        return ApiTransport(cfg, device_mod.spoofed_user_agent(), device_mod.app_version_header())

    def save_settings(self):
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2, ensure_ascii=False)
        self.transport = self._build_transport()
        self.client = ProtonClient(self.transport, self.store)

    def save_store(self):
        self.store.save(self.store_path)

    # -- auth --------------------------------------------------------------
    def guest_login(self, captcha_token=None, on_progress=None) -> dict:
        result = self.client.login_guest(captcha_token=captcha_token, on_progress=on_progress)
        tier = 0
        try:
            tier = self.client.max_tier(result["access_token"], result["session_id"])
        except Exception:
            pass
        self.store.set_session(
            access_token=result["access_token"], refresh_token=result["refresh_token"],
            session_id=result["session_id"], user_id=result.get("user_id", ""), user_tier=tier)
        self._ensure_certificate(on_progress=on_progress)
        self.save_store()
        return result

    def user_login(self, username, password, captcha_token=None,
                   two_factor_callback=None, on_progress=None) -> dict:
        result = self.client.login_user(username, password, captcha_token=captcha_token,
                                        two_factor_callback=two_factor_callback,
                                        on_progress=on_progress)
        tier = 0
        try:
            tier = self.client.max_tier(result["access_token"], result["session_id"])
        except Exception:
            pass
        self.store.set_session(
            access_token=result["access_token"], refresh_token=result["refresh_token"],
            session_id=result["session_id"], user_id=result.get("user_id", ""), user_tier=tier)
        self._ensure_certificate(on_progress=on_progress)
        self.save_store()
        return result

    def _ensure_certificate(self, on_progress=None):
        if on_progress:
            on_progress("Registering VPN certificate...")
        # Reuse a stored keypair if present so reconnects keep the same cert,
        # otherwise generate a fresh one (same as Android registerWireGuardKey).
        priv_b64 = self.store.data.get("wg_private_key", "")
        cert = self.store.data.get("wg_certificate", "")
        expires = int(self.store.data.get("cert_expires_at", 0) or 0)
        now = int(time.time())
        if priv_b64 and cert and (expires == 0 or expires > now):
            return
        resp, kp = self.client.register_certificate(
            self.store.access_token, self.store.session_id)
        self.store.set_session(
            wg_private_key=kp.private_key_x25519_b64,
            wg_public_key_pem=kp.public_key_pem,
            wg_certificate=resp.get("Certificate") or "",
            cert_expires_at=int(resp.get("ExpirationTime") or 0),
            cert_refresh_at=int(resp.get("RefreshTime") or 0),
            vpn_ipv4=resp.get("IPv4") or "",
            vpn_ipv6=resp.get("IPv6") or "",
            vpn_dns=",".join(resp.get("DNS") or []),
        )
        self.save_store()

    def certificate_info(self) -> dict:
        """Read-only view of the stored WireGuard certificate (Android "Управление сертификатом")."""
        import datetime

        pem = self.store.data.get("wg_certificate") or ""
        info = {
            "has_cert": bool(pem),
            "subject": "",
            "serial": "",
            "issued": "",
            "expires": "",
            "expires_at": int(self.store.data.get("cert_expires_at", 0) or 0),
            "refresh_at": int(self.store.data.get("cert_refresh_at", 0) or 0),
            "extended": bool(self.settings.get("extended_cert", True)),
        }
        try:
            from cryptography import x509
            c = x509.load_pem_x509_certificate(pem.encode())
            info["subject"] = c.subject.rfc4514_string()
            info["serial"] = format(c.serial_number, "x")
            info["issued"] = c.not_valid_before_utc.strftime("%d.%m.%Y %H:%M")
            info["expires"] = c.not_valid_after_utc.strftime("%d.%m.%Y %H:%M")
            info["expires_at"] = int(c.not_valid_after_utc.timestamp())
        except Exception:
            pass
        if not info["expires"] and info["expires_at"]:
            info["expires"] = datetime.datetime.fromtimestamp(info["expires_at"]).strftime("%d.%m.%Y %H:%M")
        return info

    def refresh_certificate(self, extended: bool | None = None):
        if extended is None:
            extended = bool(self.settings.get("extended_cert", True))
        mode = "persistent" if extended else None
        # Keep a copy of the old session (with the previous WireGuard key) so the
        # user can roll back if a freshly issued key does not work for them.
        self.last_cert_backup = ""
        try:
            if os.path.exists(self.store_path):
                self.last_cert_backup = self.store_path + ".bak_" + str(int(time.time()))
                with open(self.store_path, "rb") as src, open(self.last_cert_backup, "wb") as dst:
                    dst.write(src.read())
        except Exception:
            self.last_cert_backup = ""
        resp, kp = self.client.register_certificate(
            self.store.access_token, self.store.session_id, mode=mode)
        self.store.set_session(
            wg_private_key=kp.private_key_x25519_b64,
            wg_public_key_pem=kp.public_key_pem,
            wg_certificate=resp.get("Certificate") or "",
            cert_expires_at=int(resp.get("ExpirationTime") or 0),
            cert_refresh_at=int(resp.get("RefreshTime") or 0),
            vpn_ipv4=resp.get("IPv4") or "",
            vpn_ipv6=resp.get("IPv6") or "",
            vpn_dns=",".join(resp.get("DNS") or []),
        )
        self.save_store()
        return resp

    def refresh_access_token(self) -> bool:
        refreshed = self.client.refresh_session(self.store.session_id, self.store.refresh_token)
        if refreshed:
            self.store.set_session(access_token=refreshed["access_token"],
                                   refresh_token=refreshed["refresh_token"])
            self.save_store()
            return True
        return False

    def logout(self):
        try:
            from .tunnel import uninstall_tunnel

            uninstall_tunnel()
        except Exception:
            pass
        self.client.logout()
        self.store = SessionStore()
        self.client = ProtonClient(self.transport, self.store)
        self.save_store()

    @property
    def logged_in(self) -> bool:
        return bool(self.store.access_token and self.store.session_id)

    # -- servers -----------------------------------------------------------
    def fetch_servers(self, on_progress=None) -> list[dict]:
        if on_progress:
            on_progress("Fetching VPN servers from Proton API...")
        servers = self.client.fetch_servers(self.store.access_token, self.store.session_id)
        with open(self.servers_path, "w", encoding="utf-8") as f:
            json.dump(servers, f, ensure_ascii=False)
        return servers

    def load_servers(self) -> list[dict]:
        try:
            with open(self.servers_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def find_server(self, name: str) -> dict | None:
        servers = self.load_servers()
        for s in servers:
            if s.get("Name", "").lower() == name.lower():
                return s
        for s in servers:
            if name.lower() in s.get("Name", "").lower():
                return s
        return None

    def free_servers(self) -> list[dict]:
        return [s for s in self.load_servers() if int(s.get("Tier", 99)) == 0]

    # -- connect -----------------------------------------------------------
    # -- split tunnelling ---------------------------------------------------
    def split_exclusions(self) -> tuple[list[str], list[str]]:
        """Everything that must stay outside the tunnel. Returns (prefixes, notes)."""
        from . import netutil

        s = self.settings
        excluded: list[str] = []
        notes: list[str] = []
        if s.get("allow_lan", True):
            excluded += netutil.LAN_V4
        if s.get("split_tunnel_enabled"):
            for e in s.get("excluded_ips") or []:
                n = netutil.normalize_cidr(str(e))
                if n:
                    excluded.append(n)
            for d in s.get("excluded_domains") or []:
                ips = netutil.resolve_ipv4(str(d))
                if ips:
                    excluded += ips
                    notes.append(f"domain {d} -> {len(ips)} addr")
                else:
                    notes.append(f"domain {d}: not resolved")
        if s.get("ru_direct"):
            ru = netutil.load_ru_cidrs(self.ru_list_path)
            if ru:
                excluded += ru
                notes.append(f"RU direct: {len(ru)} prefixes")
            else:
                notes.append("RU direct: list unavailable")
        if s.get("keep_ssh", True):
            ports = {int(p) for p in (s.get("ssh_ports") or [22, 7777])}
            peers = netutil.established_peers(ports)
            if peers:
                excluded += peers
                notes.append("SSH keep: " + ", ".join(peers))
        return excluded, notes

    def allowed_ips_for_connect(self) -> tuple[str, list[str]]:
        """Peer AllowedIPs = 0.0.0.0/0 minus split-tunnel exclusions."""
        from . import netutil

        excluded, notes = self.split_exclusions()
        if not excluded:
            return "0.0.0.0/0, ::/0", notes
        allowed = netutil.complement_of_default(excluded)
        return ", ".join(allowed), notes

    def build_conf_for(self, logical: dict, awg_override: str | None = None,
                       allowed_ips: str | None = None) -> tuple[str, dict]:
        physical = None
        for p in logical.get("Servers") or []:
            if p.get("X25519PublicKey") and (p.get("ExitIP") or p.get("Domain")):
                physical = p
                break
        if not physical:
            raise RuntimeError(f"No physical nodes for {logical.get('Name')}")
        pub = physical.get("X25519PublicKey")
        endpoint_ip = physical.get("ExitIP") or physical.get("Domain")
        priv = self.store.data.get("wg_private_key", "")
        if not priv:
            raise RuntimeError("No WireGuard private key. Run guest login / register-cert first.")
        local4 = self.store.data.get("vpn_ipv4") or "10.2.0.2"
        local6 = self.store.data.get("vpn_ipv6") or ""
        dns_list = [d for d in (self.store.data.get("vpn_dns") or "").split(",") if d]
        if not dns_list:
            dns_list = [self.settings.get("dns", "10.2.0.1")]
        if awg_override is not None:
            awg = parse_awg_string(awg_override)
        elif self.settings.get("use_awg", True):
            awg = parse_awg_string(self.settings.get("awg", "Jc=3,Jmin=1,Jmax=3"))
        else:
            awg = AwgParams()
        conf = build_wireguard_conf(
            private_key_b64=priv, server_public_key_b64=pub,
            endpoint_ip=endpoint_ip, endpoint_port=51820,
            local_ipv4=local4, local_ipv6=local6, dns_servers=dns_list, awg=awg,
            allowed_ips=allowed_ips or "0.0.0.0/0, ::/0")
        return conf, physical

    def connect(self, server_name: str, awg_override: str | None = None, on_progress=None) -> tuple[bool, str]:
        if not self.logged_in:
            return False, "No active session. Run guest login first."
        if not self.store.data.get("wg_private_key"):
            return False, "No WireGuard private key found. Run register-cert first."
        logical = self.find_server(server_name)
        if not logical:
            return False, (f"Server '{server_name}' not found in local cache. "
                           "Run fetch-servers first.")
        # Refresh cert proactively if close to expiry.
        expires = int(self.store.data.get("cert_expires_at", 0) or 0)
        if expires and expires - int(time.time()) < 3600:
            try:
                self.refresh_certificate()
            except Exception:
                pass
        from .tunnel import find_tunnel_tool

        tool = find_tunnel_tool()
        if tool and tool[0] == "wireguard" and awg_override is None:
            # Plain wireguard.exe cannot parse AmneziaWG junk lines (Jc/Jmin/Jmax).
            awg_override = ""
        allowed_ips, notes = self.allowed_ips_for_connect()
        if on_progress and notes:
            for n in notes:
                on_progress("Split tunnel: " + n)
        conf, physical = self.build_conf_for(logical, awg_override, allowed_ips=allowed_ips)
        with open(self.conf_path, "w", encoding="utf-8") as f:
            f.write(conf)
        if on_progress:
            on_progress(f"Connecting to {logical.get('Name')} via {physical.get('Domain') or physical.get('ExitIP')}...")
        from .tunnel import install_tunnel, tunnel_status, uninstall_tunnel

        uninstall_tunnel()  # idempotent-ish: drop previous tunnel if any
        ok, msg = install_tunnel(self.conf_path)
        if ok:
            self.settings["last_server"] = server_name
            rec = [s for s in (self.settings.get("recent_servers") or []) if s != server_name]
            rec.insert(0, server_name)
            self.settings["recent_servers"] = rec[:8]
            try:
                self.save_settings()
            except Exception:
                pass
            status = tunnel_status()
            return True, f"Туннель установлен ({logical.get('Name')}). Статус службы: {status}. {msg}"
        return False, msg

    def disconnect(self) -> tuple[bool, str]:
        from .tunnel import uninstall_tunnel

        ok, msg = uninstall_tunnel()
        return ok, msg or "Туннель отключён."

    # -- autosetup ---------------------------------------------------------
    def autosetup(self, strategy: str, method: str, username="", password="",
                  on_progress=None, input_fn=input) -> dict:
        def log(msg):
            if on_progress:
                on_progress(msg)

        self.settings["strategy"] = strategy
        self.save_settings()
        log(f"API bypass strategy: {strategy}")
        if method == "guest":
            log("Executing guest login...")
            self.guest_login(on_progress=on_progress)
        else:
            log("Executing user login...")
            self.user_login(username, password, on_progress=on_progress,
                            two_factor_callback=lambda: input_fn("2FA code: ").strip())
        log("Registering VPN certificate...")
        if not self.store.data.get("wg_private_key"):
            self.refresh_certificate()
        log("Fetching servers list...")
        self.fetch_servers(on_progress=on_progress)
        log("Auto-Setup Complete. Connect with: connect <server_name>")
        return {"ok": True}
