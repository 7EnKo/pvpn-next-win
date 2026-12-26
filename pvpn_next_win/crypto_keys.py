"""WireGuard key generation, ported from Ed25519KeyPairGenerator.kt (GPL-3.0).

Proton registers an Ed25519 public key (PKIX PEM) and derives the WireGuard
X25519 private key from the Ed25519 seed via SHA-512 clamping. We reproduce
exactly that, using only the stdlib (no cryptography dependency): Ed25519
public key derivation is implemented with pure-Python point multiplication,
fast enough for a one-off key generation at login time.
"""
from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass

# --- Ed25519 field arithmetic (RFC 8032 reference, minimal) ---
_Q = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * pow(5, _Q - 2, _Q)) % _Q
_BX = _xrecover(_BY)
_B = (_BX, _BY)


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    denom = pow(1 + _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    x3 = (x1 * y2 + x2 * y1) * denom % _Q
    denom2 = pow(1 - _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    y3 = (y1 * y2 + x1 * x2) * denom2 % _Q
    return (x3, y3)


def _scalarmult(P, e: int):
    if e == 0:
        return (0, 1)
    Q = _scalarmult(P, e // 2)
    Q = _edwards(Q, Q)
    if e & 1:
        Q = _edwards(Q, P)
    return Q


def _encodepoint(P) -> bytes:
    x, y = P
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


def ed25519_public_from_seed(seed: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= (1 << 254)
    return _encodepoint(_scalarmult(_B, a))


def derive_x25519_private(seed: bytes) -> bytes:
    h = bytearray(hashlib.sha512(seed).digest())
    h[0] &= 0xF8
    h[31] &= 0x7F
    h[31] |= 0x40
    return bytes(h[:32])


_ED25519_PKIX_PREFIX = bytes(
    [0x30, 0x2A, 0x30, 0x05, 0x06, 0x03, 0x2B, 0x65, 0x70, 0x03, 0x21, 0x00]
)


def to_pkix_pem(pub_bytes: bytes) -> str:
    pkix = _ED25519_PKIX_PREFIX + pub_bytes
    b64 = base64.b64encode(pkix).decode()
    lines = "\n".join(b64[i : i + 64] for i in range(0, len(b64), 64))
    return f"-----BEGIN PUBLIC KEY-----\n{lines}\n-----END PUBLIC KEY-----\n"


@dataclass
class VpnKeyPair:
    public_key_pem: str
    private_key_x25519_b64: str


def generate_vpn_keypair(seed: bytes | None = None) -> VpnKeyPair:
    if seed is None:
        seed = os.urandom(32)
    pub = ed25519_public_from_seed(seed)
    x_priv = derive_x25519_private(seed)
    return VpnKeyPair(
        public_key_pem=to_pkix_pem(pub),
        private_key_x25519_b64=base64.b64encode(x_priv).decode(),
    )
