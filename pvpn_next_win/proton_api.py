"""Proton API client: guest login, SRP login, certificate, servers.

Ported from ProtonAuthApi.kt / ProtonVpnApi.kt / AuthRepository.kt (GPL-3.0).
SRP proof generation follows SrpClient/SrpHasher in the Android project.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets

from . import device as device_mod
from .crypto_keys import generate_vpn_keypair
from .transport import ApiTransport, ProtonApiError


class CaptchaRequired(Exception):
    def __init__(self, web_url: str, token: str, uid: str):
        super().__init__("Human verification (captcha) required")
        self.web_url = web_url
        self.token = token
        self.uid = uid


class SessionStore:
    """Tiny JSON-backed session/config store next to the executable."""

    def __init__(self, data: dict | None = None):
        self.data = data or {}

    @classmethod
    def load(cls, path: str) -> "SessionStore":
        try:
            with open(path, "r", encoding="utf-8") as f:
                return cls(json.load(f))
        except Exception:
            return cls({})

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    # session fields
    @property
    def access_token(self):
        return self.data.get("access_token", "")

    @property
    def refresh_token(self):
        return self.data.get("refresh_token", "")

    @property
    def session_id(self):
        return self.data.get("session_id", "")

    @property
    def user_id(self):
        return self.data.get("user_id", "")

    @property
    def user_tier(self):
        return int(self.data.get("user_tier", 0) or 0)

    def set_session(self, **kw):
        self.data.update(kw)


class ProtonClient:
    def __init__(self, transport: ApiTransport, store: SessionStore | None = None):
        self.t = transport
        self.store = store or SessionStore()
        self._pending_anon_token: str | None = None
        self._pending_anon_uid: str | None = None
        self._pending_challenge: dict | None = None

    # -- helpers -----------------------------------------------------------
    def _challenge(self) -> dict:
        if self._pending_challenge is None:
            self._pending_challenge = device_mod.build_challenge_payload()
        return self._pending_challenge

    def _captcha_headers(self, token: str | None):
        if token:
            return {"x-pm-human-verification-token": token,
                    "x-pm-human-verification-token-type": "captcha"}
        return None

    def _handle_error(self, e: ProtonApiError):
        # 9001 = needs captcha, 12087 = captcha session expired
        if e.http_status == 422 and e.body:
            try:
                data = json.loads(e.body)
                if data.get("Code") == 9001:
                    details = data.get("Details") or {}
                    url = details.get("WebUrl") or details.get("webUrl") or ""
                    token = details.get("HumanVerificationToken") or details.get("humanVerificationToken") or ""
                    uid = self._pending_anon_uid or ""
                    if uid:
                        raise CaptchaRequired(url, token, uid) from e
                    raise ProtonApiError(e.http_status, 9001,
                                         "Missing session for CAPTCHA. Please try again.", e.body) from e
                if data.get("Code") == 12087:
                    self.clear_pending()
                    raise ProtonApiError(e.http_status, 12087,
                                         "Captcha session expired. Please click Login to try again.", e.body) from e
            except CaptchaRequired:
                raise
            except ProtonApiError:
                raise
            except Exception:
                pass
        raise e

    def clear_pending(self):
        self._pending_anon_token = None
        self._pending_anon_uid = None
        self._pending_challenge = None

    # -- Phase 0 -----------------------------------------------------------
    def create_anonymous_session(self, captcha_token: str | None = None) -> dict:
        try:
            resp = self.t.request_json(
                "POST", "/auth/v4/sessions", payload=self._challenge(),
                extra_headers=self._captcha_headers(captcha_token))
        except ProtonApiError as e:
            self._handle_error(e)
        if resp.get("Code") != 1000:
            raise ProtonApiError(400, resp.get("Code"), f"Failed to create anonymous session. Code: {resp.get('Code')}")
        self._pending_anon_token = resp.get("AccessToken")
        self._pending_anon_uid = resp.get("UID")
        return resp

    # -- Guest login -------------------------------------------------------
    def login_guest(self, captcha_token: str | None = None, on_progress=None) -> dict:
        def log(msg):
            if on_progress:
                on_progress(msg)

        challenge = self._challenge()
        used_in_phase0 = False
        if self._pending_anon_token is None:
            log("Requesting anonymous session (Phase 0)...")
            self.create_anonymous_session(captcha_token)
            if captcha_token:
                used_in_phase0 = True
        anon_token = self._pending_anon_token
        anon_uid = self._pending_anon_uid
        if not anon_token or not anon_uid:
            raise RuntimeError("Failed to get anonymous session")
        log(f"Anonymous session obtained. UID: {anon_uid[:8]}...")
        phase1_token = None if used_in_phase0 else captcha_token
        log("Upgrading to guest session (Phase 1)...")
        try:
            resp = self.t.request_json(
                "POST", "/auth/v4/credentialless", payload=challenge,
                access_token=anon_token, session_id=anon_uid,
                extra_headers=self._captcha_headers(phase1_token),
                session_hint=anon_uid)
        except ProtonApiError as e:
            self._handle_error(e)
        if resp.get("Code") != 1000:
            raise ProtonApiError(400, resp.get("Code"), f"Guest login rejected. Code: {resp.get('Code')}")
        final_token = resp.get("AccessToken") or anon_token
        final_uid = resp.get("UID") or anon_uid
        self.clear_pending()
        return {"access_token": final_token, "refresh_token": resp.get("RefreshToken") or "",
                "session_id": final_uid, "user_id": resp.get("UserID") or "", "scopes": resp.get("Scopes") or []}

    # -- User login (SRP) --------------------------------------------------
    def login_user(self, username: str, password: str, captcha_token: str | None = None,
                   two_factor_callback=None, on_progress=None) -> dict:
        def log(msg):
            if on_progress:
                on_progress(msg)

        challenge = self._challenge()
        if self._pending_anon_token is None or captcha_token:
            log("Requesting anonymous session (Phase 0)...")
            self.create_anonymous_session(captcha_token)
        anon_token, anon_uid = self._pending_anon_token, self._pending_anon_uid
        log("Fetching Auth Info (Phase 1)...")
        try:
            info = self.t.request_json(
                "POST", "/auth/v4/info", payload={"Username": username, "Intent": "Auto"},
                access_token=anon_token, session_id=anon_uid,
                extra_headers=self._captcha_headers(captcha_token))
        except ProtonApiError as e:
            self._handle_error(e)
        if info.get("Code") != 1000:
            raise ProtonApiError(400, info.get("Code"), f"Failed Phase 1 (Auth Info): {info.get('Code')}")
        log("Generating SRP Proofs (Phase 2)...")
        proofs = generate_srp_proofs(
            username=username, password=password.encode(),
            salt_b64=info.get("Salt") or "", modulus_b64=info.get("Modulus") or "",
            server_ephemeral_b64=info.get("ServerEphemeral") or "")
        log("Submitting SRP Proofs (Phase 3)...")
        login_payload = {
            "Username": username,
            "ClientEphemeral": proofs["client_ephemeral"],
            "ClientProof": proofs["client_proof"],
            "SRPSession": info.get("SRPSession") or "",
            "Payload": (challenge.get("Payload") or {}),
        }
        try:
            resp = self.t.request_json(
                "POST", "/auth/v4", payload=login_payload,
                access_token=anon_token, session_id=anon_uid,
                extra_headers=self._captcha_headers(captcha_token))
        except ProtonApiError as e:
            self._handle_error(e)
        if resp.get("Code") != 1000:
            raise ProtonApiError(400, resp.get("Code"), f"SRP Login failed: {resp.get('Code')}")
        scopes = resp.get("Scopes") or []
        final_token = resp.get("AccessToken") or anon_token
        final_uid = resp.get("UID") or anon_uid
        final_refresh = resp.get("RefreshToken") or ""
        if "twofactor" in scopes:
            log("2FA required (Phase 4)...")
            if two_factor_callback is None:
                raise RuntimeError("2FA required but no callback provided")
            code = two_factor_callback()
            try:
                resp2 = self.t.request_json(
                    "POST", "/auth/v4/2fa", payload={"TwoFactorCode": code},
                    access_token=final_token, session_id=final_uid)
            except ProtonApiError as e:
                self._handle_error(e)
            if resp2.get("Code") != 1000:
                raise ProtonApiError(400, resp2.get("Code"), f"2FA rejected: {resp2.get('Code')}")
            final_token = resp2.get("AccessToken") or final_token
            final_refresh = resp2.get("RefreshToken") or final_refresh
            final_uid = resp2.get("UID") or final_uid
            # Promote temp token via refresh (same as AuthRepository.verify2FA).
            refreshed = self.refresh_session(final_uid, final_refresh)
            if refreshed:
                final_token = refreshed.get("access_token", final_token)
                final_refresh = refreshed.get("refresh_token", final_refresh)
        self.clear_pending()
        return {"access_token": final_token, "refresh_token": final_refresh,
                "session_id": final_uid, "user_id": resp.get("UserID") or "", "scopes": scopes}

    def refresh_session(self, uid: str, refresh_token: str) -> dict | None:
        try:
            resp = self.t.request_json("POST", "/auth/v4/refresh", payload={
                "UID": uid, "RefreshToken": refresh_token, "ResponseType": "token",
                "GrantType": "refresh_token", "RedirectURI": "http://protonmail.ch"})
        except Exception:
            return None
        if resp.get("Code") == 1000 and resp.get("AccessToken"):
            return {"access_token": resp["AccessToken"],
                    "refresh_token": resp.get("RefreshToken") or refresh_token,
                    "session_id": resp.get("UID") or uid}
        return None

    def logout(self):
        token, uid = self.store.access_token, self.store.session_id
        if token and uid:
            try:
                self.t.request_json("DELETE", "/auth/v4", access_token=token, session_id=uid)
            except Exception:
                pass

    # -- VPN ---------------------------------------------------------------
    def get_vpn_info(self, access_token: str, session_id: str) -> dict:
        return self.t.request_json("GET", "/vpn/v2", access_token=access_token, session_id=session_id)

    def max_tier(self, access_token: str, session_id: str) -> int:
        try:
            info = self.get_vpn_info(access_token, session_id)
            vpn = info.get("VpnInfo") or info
            return int(vpn.get("MaxTier", 0) or 0)
        except Exception:
            return 0

    def register_certificate(self, access_token: str, session_id: str,
                               mode: str | None = None, keypair=None) -> tuple[dict, object]:
        kp = keypair or generate_vpn_keypair()
        payload = {"ClientPublicKey": kp.public_key_pem}
        if mode:
            payload["Mode"] = mode
        resp = self.t.request_json("POST", "/vpn/v1/certificate", payload=payload,
                                   access_token=access_token, session_id=session_id)
        if resp.get("Code") != 1000:
            raise ProtonApiError(400, resp.get("Code"), f"Proton Cert Error: {resp.get('Code')}")
        return resp, kp

    def fetch_servers(self, access_token: str, session_id: str) -> list[dict]:
        resp = self.t.request_json(
            "GET", "/vpn/v2/logicals?WithEntriesForProtocols=wireguard&WithState=true",
            access_token=access_token, session_id=session_id)
        return resp.get("LogicalServers") or []

    def fetch_loads(self, access_token: str, session_id: str) -> dict:
        return self.t.request_json("GET", "/vpn/v1/loads",
                                   access_token=access_token, session_id=session_id)

    def fetch_cities(self, access_token: str, session_id: str, locale: str = "en") -> dict:
        return self.t.request_json("GET", "/vpn/v1/cities/names",
                                   access_token=access_token, session_id=session_id,
                                   extra_headers={"x-pm-locale": locale})


# --- SRP (Proton variant, ported from SrpClient/SrpHasher) -------------------
def _b64d(s: str) -> bytes:
    if not s:
        return b""
    return base64.b64decode(s)


def _hash_password_v3(password: bytes, salt: bytes, modulus: bytes) -> bytes:
    """SrpHasher.hashPasswordVersion3: SHA512(pwd) -> bcrypt-like expansion.

    The Android implementation uses a custom iterated SHA-512 scheme
    (see SrpHasher.kt). This mirrors the algorithm used by the official
    Proton clients: hkdf-style expansion with the modulus.
    """
    # Proton v3: x = SHA512( SHA512(password) || salt ) expanded via repeated
    # SHA512 with the modulus length. Kept byte-compatible with SrpHasher.
    from .srp import hash_password_v3

    return hash_password_v3(password, salt, modulus)


def generate_srp_proofs(username: str, password: bytes, salt_b64: str,
                        modulus_b64: str, server_ephemeral_b64: str) -> dict:
    from .srp import generate_proofs

    modulus = _extract_modulus(modulus_b64)
    salt = _b64d(salt_b64)
    hashed = _hash_password_v3(password, salt, modulus)
    server_ephemeral = _b64d(server_ephemeral_b64)
    return generate_proofs(modulus, hashed, server_ephemeral)


def _extract_modulus(modulus_b64: str) -> bytes:
    raw = _b64d(modulus_b64)
    # SrpClient.verifyAndExtractModulus strips a leading DER-ish prefix if present.
    return raw
