package ru.protonmod.next.desktop.data.remote

import org.bouncycastle.crypto.params.Ed25519PrivateKeyParameters
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64

/**
 * WireGuard key generation, ported from Ed25519KeyPairGenerator.kt (GPL-3.0).
 *
 * Proton registers an Ed25519 public key (PKIX PEM) and derives the WireGuard
 * X25519 private key from the Ed25519 seed via SHA-512 clamping.
 */
object CryptoKeys {
    data class VpnKeyPair(
        val publicKeyPem: String,
        val privateKeyX25519B64: String,
    )

    fun generateVpnKeypair(seed: ByteArray? = null): VpnKeyPair {
        val s = seed ?: ByteArray(32).also { SecureRandom().nextBytes(it) }
        val priv = Ed25519PrivateKeyParameters(s, 0)
        val der = priv.generatePublicKey().encoded // X.509 SubjectPublicKeyInfo
        val h = MessageDigest.getInstance("SHA-512").digest(s)
        h[0] = (h[0].toInt() and 0xF8).toByte()
        h[31] = ((h[31].toInt() and 0x7F) or 0x40).toByte()
        val x25519 = h.copyOfRange(0, 32)
        return VpnKeyPair(
            publicKeyPem = toPem(der),
            privateKeyX25519B64 = Base64.getEncoder().encodeToString(x25519),
        )
    }

    private fun toPem(der: ByteArray): String {
        val b64 = Base64.getEncoder().encodeToString(der)
        val body = b64.chunked(64).joinToString("\n")
        return "-----BEGIN PUBLIC KEY-----\n$body\n-----END PUBLIC KEY-----\n"
    }
}
