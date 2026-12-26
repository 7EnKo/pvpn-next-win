"""CLI entry point. Commands mirror the previous Windows CLI + Android flows."""
from __future__ import annotations

import argparse
import getpass
import json
import sys

from .core import AppCore
from .netutil import is_ipv4_cidr, normalize_cidr
from .proton_api import CaptchaRequired
from .transport import ProtonApiError
from .version import VERSION


def _progress(msg):
    print(msg, flush=True)


def _err(e: Exception) -> int:
    if isinstance(e, CaptchaRequired):
        print(f"[CAPTCHA] Требуется проверка (Human Verification).")
        print(f"URL: {e.web_url}")
        print("Откройте URL, пройдите проверку и передайте токен:")
        print("  pvpn-next-windows.exe guest --captcha-token <TOKEN>")
        print("  pvpn-next-windows.exe login --captcha-token <TOKEN>")
        return 2
    if isinstance(e, ProtonApiError):
        print(f"[ERROR] HTTP {e.http_status} Code={e.code}: {e.message}")
        return 1
    print(f"[ERROR] {e}")
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pvpn-next-windows", description="PVPN Next CLI (Unofficial, Windows port)")
    p.add_argument("--version", action="store_true", help="Show version")
    p.add_argument("--proxy-cf", action="store_true", help="Use Cloudflare mirror")
    p.add_argument("--proxy-deno", action="store_true", help="Use Deno mirror")
    p.add_argument("--proxy-mirrors", action="store_true", help="Use DoH alternative IPs")
    p.add_argument("--proxy-custom", action="store_true", help="Use custom proxy from settings")
    p.add_argument("--proxy-event", action="store_true", help="Use event bypass config")
    p.add_argument("--no-proxy", action="store_true", help="Direct connection only")
    p.add_argument("--strategy", choices=["auto", "direct", "cloudflare", "deno", "mirrors", "custom_proxy", "event"],
                   help="API bypass strategy (overrides flags)")
    sub = p.add_subparsers(dest="command")

    sub.add_parser("guest", help="Log in via guest access (Android emulation)").add_argument(
        "--captcha-token", default=None)
    lg = sub.add_parser("login", help="Log in with username and password (SRP & 2FA)")
    lg.add_argument("username", nargs="?", default="")
    lg.add_argument("--captcha-token", default=None)
    sub.add_parser("autosetup", help="Interactive auto-setup wizard")
    sub.add_parser("fetch-servers", help="Fetch and cache VPN servers list")
    sub.add_parser("fetch-loads", help="Update cached server loads")
    sub.add_parser("list-servers", help="List cached VPN servers")
    sub.add_parser("status", help="Show status")
    cn = sub.add_parser("connect", help="Connect to a server")
    cn.add_argument("server")
    cn.add_argument("--awg", default=None, help='AWG params, e.g. "Jc=3,Jmin=1,Jmax=3"')
    sub.add_parser("disconnect", help="Disconnect VPN")
    rc = sub.add_parser("register-cert", help="Register WireGuard certificate")
    rc.add_argument("--extended", action="store_true", help="Extended certificate (1 year, Mode=persistent)")
    rc.add_argument("--short", action="store_true", help="Short-lived certificate (Mode omitted)")
    sub.add_parser("cert-info", help="Show WireGuard certificate details")
    sub.add_parser("logout", help="Log out and clear session")
    st = sub.add_parser("set-bypass", help="Set API bypass strategy")
    st.add_argument("strategy", choices=["auto", "direct", "cloudflare", "deno", "mirrors", "custom_proxy", "event"])
    aw = sub.add_parser("set-awg", help="Set AmneziaWG parameters")
    aw.add_argument("params")
    sub.add_parser("whoami", help="Show current session info")
    sub.add_parser("version", help="Show app version")
    ex = sub.add_parser("exclude", help="Split tunnelling list (IP/CIDR or domain)")
    ex.add_argument("action", choices=["list", "add", "remove"], nargs="?", default="list")
    ex.add_argument("value", nargs="?", default=None)
    for name, what in (("split", "Split tunnelling master switch"),
                       ("ru-direct", "Direct access to Russian addresses"),
                       ("lan", "Allow LAN (bypass VPN for local network)"),
                       ("keep-ssh", "Keep SSH sessions alive while connected")):
        sp = sub.add_parser(name, help=what)
        sp.add_argument("value", choices=["on", "off"], nargs="?", default=None)
    sub.add_parser("update", help="Check GitHub for a new release")
    return p


def _apply_strategy_flags(core: AppCore, args):
    if args.strategy:
        core.settings["strategy"] = args.strategy
    elif args.proxy_cf:
        core.settings["strategy"] = "cloudflare"
    elif args.proxy_deno:
        core.settings["strategy"] = "deno"
    elif args.proxy_mirrors:
        core.settings["strategy"] = "mirrors"
    elif args.proxy_custom:
        core.settings["strategy"] = "custom_proxy"
    elif args.proxy_event:
        core.settings["strategy"] = "event"
    elif args.no_proxy:
        core.settings["strategy"] = "direct"
    core.save_settings()


def _interactive(core: AppCore) -> int:
    print("========================================")
    print("        Welcome to VPN-Next CLI (Windows port)")
    print("========================================")
    print("Interactive shell mode activated.")
    print("For example, type 'list-servers' or 'autosetup'.")
    print("Type 'help' to see available commands, or 'exit' to quit.\n")
    while True:
        try:
            line = input("VPN-Next> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in ("exit", "quit"):
            break
        if line == "help":
            print("guest | login <user> | autosetup | fetch-servers | list-servers | "
                  "connect <server> | disconnect | status | register-cert | cert-info | logout")
            continue
        argv = line.split()
        try:
            rc = run(argv, core=core, interactive=True)
        except SystemExit as e:
            rc = int(e.code or 0)
        except Exception as e:
            rc = _err(e)
    return 0


def run(argv=None, core: AppCore | None = None, interactive: bool = False) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"PVPN-Next Windows port {VERSION}")
        return 0
    core = core or AppCore()
    _apply_strategy_flags(core, args)
    cmd = args.command
    if cmd is None:
        return _interactive(core) if not interactive else 0

    try:
        if cmd == "guest":
            print("Initiating PVPN Guest Login...")
            core.guest_login(captcha_token=args.captcha_token, on_progress=_progress)
            print("\n=== Guest Login Successful ===")
            print(f"UID: {core.store.session_id}  Tier: {core.store.user_tier}")
            core.fetch_servers(on_progress=_progress)
        elif cmd == "login":
            username = args.username or input("Username: ").strip()
            password = getpass.getpass("Password: ")
            print("Initiating PVPN User Login...")
            core.user_login(username, password, captcha_token=args.captcha_token,
                            two_factor_callback=lambda: input("2FA code: ").strip(),
                            on_progress=_progress)
            print("\n=== Login Successful ===")
            core.fetch_servers(on_progress=_progress)
        elif cmd == "autosetup":
            return _autosetup(core)
        elif cmd == "fetch-servers":
            servers = core.fetch_servers(on_progress=_progress)
            print(f"Fetched {len(servers)} logical servers.")
        elif cmd == "fetch-loads":
            loads = core.client.fetch_loads(core.store.access_token, core.store.session_id)
            print(json.dumps(loads, ensure_ascii=False)[:2000])
        elif cmd == "list-servers":
            servers = core.load_servers()
            if not servers:
                print("No cached servers. Run 'fetch-servers' first.")
                return 1
            for s in servers:
                tier = s.get("Tier", "?")
                mark = "FREE" if tier == 0 else f"T{tier}"
                print(f"{s.get('Name','?'):28s} [{mark}] {s.get('EntryCountry','')}->{s.get('ExitCountry','')} {s.get('City','')}")
        elif cmd == "status":
            return _status(core)
        elif cmd == "connect":
            ok, msg = core.connect(args.server, awg_override=args.awg, on_progress=_progress)
            print(msg)
            return 0 if ok else 1
        elif cmd == "disconnect":
            ok, msg = core.disconnect()
            print(msg)
            return 0 if ok else 1
        elif cmd == "register-cert":
            ext = True if getattr(args, "extended", False) else (False if getattr(args, "short", False) else None)
            resp = core.refresh_certificate(extended=ext)
            ci = core.certificate_info()
            print("\n=== Certificate Registered ===")
            print(f"Subject: {ci.get('subject')}  Serial: {ci.get('serial')}")
            print(f"Issued:  {ci.get('issued')}   Expires: {ci.get('expires')}")
            print(f"IPv4: {resp.get('IPv4')}  Expires: {resp.get('ExpirationTime')}")
            bk = getattr(core, "last_cert_backup", "")
            if bk:
                print("Previous session backed up as: " + bk.replace("\\", "/").split("/")[-1])
            print("Note: a new WireGuard key was issued. If the tunnel stops working, "
                  "restore the backed-up session file.")
        elif cmd == "cert-info":
            ci = core.certificate_info()
            if not ci.get("has_cert"):
                print("No certificate stored. Run 'register-cert'.")
                return 1
            print(f"Subject: {ci.get('subject')}  Serial: {ci.get('serial')}")
            print(f"Issued:  {ci.get('issued')}   Expires: {ci.get('expires')}")
            print(f"Extended certificate: {ci.get('extended')}")
        elif cmd == "logout":
            core.logout()
            print("Logged out.")
        elif cmd == "set-bypass":
            core.settings["strategy"] = args.strategy
            core.save_settings()
            print(f"API bypass strategy: {args.strategy}")
        elif cmd == "set-awg":
            if args.params.strip().lower() in ("off", "none", "-", ""):
                core.settings["use_awg"] = False
                core.save_settings()
                print("AmneziaWG junk params: OFF (plain WireGuard config)")
            else:
                core.settings["awg"] = args.params
                core.settings["use_awg"] = True
                core.save_settings()
                print(f"AWG params: {args.params}")
        elif cmd == "whoami":
            print(json.dumps({k: v for k, v in core.store.data.items()
                              if k not in ("wg_private_key",)}, ensure_ascii=False, indent=2))
        elif cmd == "version":
            print(f"PVPN-Next Windows port {VERSION}")
        elif cmd == "exclude":
            s = core.settings
            ips = list(s.get("excluded_ips") or [])
            doms = list(s.get("excluded_domains") or [])
            val = (args.value or "").strip()
            if args.action == "add" and val:
                if is_ipv4_cidr(val):
                    n = normalize_cidr(val)
                    if n and n not in ips:
                        ips.append(n)
                    print(f"Excluded IP: {n}")
                else:
                    if val not in doms:
                        doms.append(val)
                    print(f"Excluded domain: {val}")
                s["excluded_ips"], s["excluded_domains"] = ips, doms
                s["split_tunnel_enabled"] = True
                core.save_settings()
            elif args.action == "remove" and val:
                n = normalize_cidr(val)
                if n and n in ips:
                    ips.remove(n)
                    print(f"Removed IP: {n}")
                elif val in doms:
                    doms.remove(val)
                    print(f"Removed domain: {val}")
                else:
                    print("Not in the list.")
                s["excluded_ips"], s["excluded_domains"] = ips, doms
                core.save_settings()
            else:
                print(f"split_tunnel_enabled: {s.get('split_tunnel_enabled')}")
                print(f"ru_direct: {s.get('ru_direct')}   allow_lan: {s.get('allow_lan')}   keep_ssh: {s.get('keep_ssh')}")
                print("Excluded IPs: " + (", ".join(ips) if ips else "—"))
                print("Excluded domains: " + (", ".join(doms) if doms else "—"))
        elif cmd in ("split", "ru-direct", "lan", "keep-ssh"):
            key = {"split": "split_tunnel_enabled", "ru-direct": "ru_direct",
                   "lan": "allow_lan", "keep-ssh": "keep_ssh"}[cmd]
            if args.value == "on":
                core.settings[key] = True
                core.save_settings()
            elif args.value == "off":
                core.settings[key] = False
                core.save_settings()
            print(f"{key}: {core.settings.get(key)}")
        elif cmd == "update":
            from .updater import check_for_update
            info = check_for_update(VERSION)
            if info:
                print(f"New version available: {info['version']} (current {VERSION})")
                print(f"Release page: {info['page']}")
                if info.get("url"):
                    print(f"Download: {info['url']}")
            else:
                print(f"You are up to date ({VERSION}).")
    except CaptchaRequired as e:
        return _err(e)
    except ProtonApiError as e:
        return _err(e)
    except Exception as e:
        return _err(e)
    return 0


def _status(core: AppCore) -> int:
    from .tunnel import tunnel_status

    print("=== PVPN CLI Status ===")
    print(f"[Auth]   Status: {'LOGGED IN' if core.logged_in else 'LOGGED OUT'}")
    if core.logged_in:
        print(f"[Auth]   UID:    {core.store.session_id}")
        print(f"[Auth]   Tier:   {core.store.user_tier} (0=Free, 1=Basic, 2=Plus/Visionary)")
    print(f"[API]    Strategy: {core.settings.get('strategy')}")
    print(f"[VPN]    Tunnel: {tunnel_status()} (pvpn-next)")
    servers = core.load_servers()
    print(f"[Cache]  Servers: {len(servers)} cached")
    return 0


def _autosetup(core: AppCore) -> int:
    print("=== PVPN-Next Auto-Setup (Windows) ===\n")
    print("Is access to Proton API blocked in your network?")
    print("Select an API bypass strategy:")
    print("0. Auto (direct -> DoH mirrors -> Cloudflare -> Deno)")
    print("1. None (Direct Connection)")
    print("2. Proton Mirrors (DoH alternative IPs)")
    print("3. Cloudflare Proxy")
    print("4. Deno Proxy")
    print("5. Custom proxy (from settings file)")
    choice = input("\nEnter your choice (0-5) [0]: ").strip() or "0"
    mapping = {"0": "auto", "1": "direct", "2": "mirrors", "3": "cloudflare", "4": "deno", "5": "custom_proxy"}
    strategy = mapping.get(choice, "auto")
    core.settings["strategy"] = strategy
    core.save_settings()
    print(f"API Block Bypass set to: {strategy}\n")
    print("Select Login Method:")
    print("1. Guest Login (Anonymous)")
    print("2. User Login (Proton Account)")
    m = input("   Enter your choice (1-2) [1]: ").strip() or "1"
    if m == "2":
        username = input("Username: ").strip()
        password = getpass.getpass("Password: ")
        core.autosetup(strategy, "user", username, password, on_progress=_progress)
    else:
        core.autosetup(strategy, "guest", on_progress=_progress)
    print("\nNext: .\\pvpn-next-windows.exe list-servers")
    print("Then: .\\pvpn-next-windows.exe connect <server_name>")
    return 0


def main():
    sys.exit(run())


if __name__ == "__main__":
    main()
