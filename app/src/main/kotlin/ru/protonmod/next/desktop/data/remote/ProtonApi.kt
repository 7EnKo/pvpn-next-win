package ru.protonmod.next.desktop.data.remote

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Proton API client: guest login, certificate, servers.
 * Ported from ProtonAuthApi.kt / ProtonVpnApi.kt / AuthRepository.kt (GPL-3.0).
 */
class ProtonApi(private val t: ApiTransport) {
    private var pendingAnonToken: String? = null
    private var pendingAnonUid: String? = null
    private val challenge: JsonObject = Device.challengePayload()

    private fun captchaHeaders(token: String?): Map<String, String> =
        if (token.isNullOrBlank()) emptyMap()
        else mapOf(
            "x-pm-human-verification-token" to token,
            "x-pm-human-verification-token-type" to "captcha",
        )

    fun createAnonymousSession(captchaToken: String? = null): JsonObject {
        val resp = t.requestJson(
            "POST", "/auth/v4/sessions",
            payload = challenge,
            extraHeaders = captchaHeaders(captchaToken),
        )
        if (resp.int("Code") != 1000) throw ProtonApiException(400, resp.int("Code"), "Failed to create anonymous session. Code: ${resp.int("Code")}")
        pendingAnonToken = resp.str("AccessToken")
        pendingAnonUid = resp.str("UID")
        return resp
    }

    fun loginGuest(captchaToken: String? = null, log: (String) -> Unit = {}): JsonObject {
        var usedInPhase0 = false
        if (pendingAnonToken == null) {
            log("Запрос анонимной сессии…")
            createAnonymousSession(captchaToken)
            if (!captchaToken.isNullOrBlank()) usedInPhase0 = true
        }
        val anonToken = pendingAnonToken ?: throw IllegalStateException("Failed to get anonymous session")
        val anonUid = pendingAnonUid ?: throw IllegalStateException("Failed to get anonymous session")
        log("Гостевая сессия: ${anonUid.take(8)}…")
        val phase1Token = if (usedInPhase0) null else captchaToken
        val resp = t.requestJson(
            "POST", "/auth/v4/credentialless",
            payload = challenge,
            accessToken = anonToken,
            sessionId = anonUid,
            extraHeaders = captchaHeaders(phase1Token),
        )
        if (resp.int("Code") != 1000) throw ProtonApiException(400, resp.int("Code"), "Guest login rejected. Code: ${resp.int("Code")}")
        val finalToken = resp.str("AccessToken").ifBlank { anonToken }
        val finalUid = resp.str("UID").ifBlank { anonUid }
        pendingAnonToken = null
        pendingAnonUid = null
        return buildJsonObject {
            put("access_token", finalToken)
            put("refresh_token", resp.str("RefreshToken"))
            put("session_id", finalUid)
            put("user_id", resp.str("UserID"))
        }
    }

    fun maxTier(accessToken: String, sessionId: String): Int {
        return try {
            val info = t.requestJson("GET", "/vpn/v2", accessToken = accessToken, sessionId = sessionId)
            val vpn = (info["VpnInfo"] as? JsonObject) ?: info
            vpn.int("MaxTier")
        } catch (e: Exception) {
            0
        }
    }

    fun registerCertificate(
        accessToken: String,
        sessionId: String,
        mode: String? = null,
        kp: CryptoKeys.VpnKeyPair,
    ): JsonObject {
        val payload = buildJsonObject {
            put("ClientPublicKey", kp.publicKeyPem)
            if (!mode.isNullOrBlank()) put("Mode", mode)
        }
        val resp = t.requestJson("POST", "/vpn/v1/certificate", payload = payload, accessToken = accessToken, sessionId = sessionId)
        if (resp.int("Code") != 1000) throw ProtonApiException(400, resp.int("Code"), "Proton Cert Error: ${resp.int("Code")}")
        return resp
    }

    fun fetchServers(accessToken: String, sessionId: String): JsonArray {
        val resp = t.requestJson(
            "GET", "/vpn/v2/logicals?WithEntriesForProtocols=wireguard&WithState=true",
            accessToken = accessToken, sessionId = sessionId,
        )
        return (resp["LogicalServers"] as? JsonArray) ?: JsonArray(emptyList())
    }

    fun logout(accessToken: String, sessionId: String) {
        if (accessToken.isBlank() || sessionId.isBlank()) return
        runCatching { t.requestJson("DELETE", "/auth/v4", accessToken = accessToken, sessionId = sessionId) }
    }
}
