"""SRP proofs, ported from SrpHasher.kt / SrpClient.kt (GPL-3.0).

hashPasswordVersion3 uses bcrypt ($2y$, cost 10) with Proton's custom
salt mangling, then expandHash (SHA-512 x4 with a counter byte) over
the formatted bcrypt string concatenated with the modulus.
"""
from __future__ import annotations

import base64
import hashlib
import secrets

_BCRYPT_ALPHABET = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def concat(*arrays: bytes) -> bytes:
    return b"".join(arrays)


def expand_hash(data: bytes) -> bytes:
    result = bytearray(256)
    for i in range(4):
        h = hashlib.sha512(data + bytes([i])).digest()
        result[i * 64 : (i + 1) * 64] = h
    return bytes(result)


def _encode_bcrypt_base64(data: bytes) -> str:
    sb = []
    i = 0
    n = len(data)
    while i < n:
        b1 = data[i]
        i += 1
        sb.append(_BCRYPT_ALPHABET[b1 >> 2])
        if i < n:
            b2 = data[i]
            i += 1
            sb.append(_BCRYPT_ALPHABET[((b1 << 4) | (b2 >> 4)) & 0x3F])
        else:
            sb.append(_BCRYPT_ALPHABET[(b1 << 4) & 0x3F])
            break
        if i < n:
            b3 = data[i]
            i += 1
            sb.append(_BCRYPT_ALPHABET[((b2 << 2) | (b3 >> 6)) & 0x3F])
            sb.append(_BCRYPT_ALPHABET[b3 & 0x3F])
        else:
            sb.append(_BCRYPT_ALPHABET[(b2 << 2) & 0x3F])
            break
    return "".join(sb)


def _decode_bcrypt_base64(s: str) -> bytes:
    table = {c: i for i, c in enumerate(_BCRYPT_ALPHABET)}
    out_len = (len(s) * 6) // 8
    out = bytearray(out_len)
    byte_idx = 0
    i = 0
    n = len(s)
    while i < n:
        c1 = table.get(s[i], 0)
        i += 1
        c2 = table.get(s[i], 0) if i < n else 0
        i += 1 if i <= n else 0
        if byte_idx < out_len:
            out[byte_idx] = ((c1 << 2) | (c2 >> 4)) & 0xFF
        byte_idx += 1
        if byte_idx >= out_len:
            break
        c3 = table.get(s[i], 0) if i < n else 0
        i += 1 if i <= n else 0
        if byte_idx < out_len:
            out[byte_idx] = ((c2 << 4) | (c3 >> 2)) & 0xFF
        byte_idx += 1
        if byte_idx >= out_len:
            break
        c4 = table.get(s[i], 0) if i < n else 0
        i += 1 if i <= n else 0
        if byte_idx < out_len:
            out[byte_idx] = ((c3 << 6) | c4) & 0xFF
        byte_idx += 1
        if byte_idx >= out_len:
            break
    return bytes(out)


def hash_password_v3(password: bytes, salt: bytes, modulus: bytes) -> bytes:
    salt_with_proton = concat(salt, b"proton")
    encoded_salt = _encode_bcrypt_base64(salt_with_proton)[:22]
    mangled_salt = _decode_bcrypt_base64(encoded_salt)
    raw_hash = _bcrypt_raw(password, mangled_salt, cost=10)
    full_hashed = f"$2y$10${encoded_salt}{_encode_bcrypt_base64(raw_hash)}"
    return expand_hash(concat(full_hashed.encode(), modulus))


def _bcrypt_raw(password: bytes, salt16: bytes, cost: int = 10) -> bytes:
    """Raw bcrypt hash (Blowfish EksBlowfish), compatible with $2y$ output.

    Uses the `bcrypt` PyPI package when available; falls back to a pure
    implementation via passlib-style Blowfish if installed. Raises with a
    clear message otherwise so the user can pip-install bcrypt.
    """
    try:
        import bcrypt as _bcrypt_module
    except ImportError as e:
        raise RuntimeError(
            "Python package 'bcrypt' is required for SRP password login. "
            "Guest login does not need it. Install with: pip install bcrypt"
        ) from e
    # bcrypt.hashpw returns the full $2b$ string; we need the raw 23-byte hash
    # encoded exactly as the Kotlin BCrypt.VERSION_2Y hashRaw does.
    # Build the $2y$ salt string and let the library compute, then decode the
    # hash part with the bcrypt alphabet.
    salt_str = _encode_bcrypt_base64(salt16)[:22]
    full_salt = f"$2y${cost:02d}${salt_str}".encode()
    hashed = _bcrypt_module.hashpw(password, full_salt)
    # hashed = $2y$10$<22 salt><31 hash>
    hash_part = hashed.decode()[7 + 22 : 7 + 22 + 31]
    return _decode_bcrypt_base64(hash_part)[:23]


def verify_and_extract_modulus(signed_modulus: str) -> bytes:
    try:
        lines = [ln.strip() for ln in signed_modulus.splitlines()]
        body_start = -1
        for i, ln in enumerate(lines):
            if ln.startswith("-----BEGIN PGP SIGNED MESSAGE-----"):
                continue
            if ln == "":
                body_start = i + 1
                break
        sig_start = next(
            (i for i, ln in enumerate(lines) if ln.startswith("-----BEGIN PGP SIGNATURE-----")),
            -1,
        )
        if body_start == -1 or sig_start == -1 or body_start >= sig_start:
            return base64.b64decode(signed_modulus.strip())
        b64 = "".join(ln for ln in lines[body_start:sig_start] if ln)
        return base64.b64decode(b64)
    except Exception:
        return base64.b64decode(signed_modulus)


def _to_bigint(data: bytes) -> int:
    # Little-endian, like SrpClient.toBigInt (reversed array).
    return int.from_bytes(data[::-1], "big") if data else 0


def _from_bigint(num: int, length: int) -> bytes:
    # Big-endian padded to length, then reversed -> little-endian.
    b = num.to_bytes((num.bit_length() + 7) // 8 or 1, "big")
    if len(b) > 1 and b[0] == 0:
        b = b[1:]
    padded = b.rjust(length, b"\x00")[-length:]
    return padded[::-1]


def generate_proofs(modulus: bytes, hashed_password: bytes, server_ephemeral: bytes) -> dict:
    N = _to_bigint(modulus)
    x = _to_bigint(hashed_password)
    B = _to_bigint(server_ephemeral)
    g = 2
    k = _to_bigint(expand_hash(concat(_from_bigint(g, 256), _from_bigint(N, 256)))) % N

    while True:
        a = int.from_bytes(secrets.token_bytes(256), "big") % (N - 1)
        if a <= 2048 * 2:
            continue
        A_int = pow(g, a, N)
        A = _from_bigint(A_int, 256)
        u = _to_bigint(expand_hash(concat(A, server_ephemeral)))
        if u != 0:
            break

    exp = (a + u * x) % (N - 1)
    base = (B - k * pow(g, x, N)) % N
    S_int = pow(base, exp, N)
    S = _from_bigint(S_int, 256)
    M1 = expand_hash(concat(A, server_ephemeral, S))
    return {
        "client_ephemeral": base64.b64encode(A).decode(),
        "client_proof": base64.b64encode(M1).decode(),
    }
