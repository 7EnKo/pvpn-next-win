package ru.protonmod.next.desktop.data.remote

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import java.net.InetSocketAddress
import java.net.ProxySelector
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration

const val DIRECT_BASE = "https://vpn-api.proton.me"
const val CLOUDFLARE_BASE = "https://pkvnext.smh01.workers.dev/api"
const val DENO_BASE = "https://protonvpn-next-web--main.smh01-mirrors.deno.net/api/"

val STRATEGIES = listOf("auto", "direct", "cloudflare", "deno", "custom_proxy")

class ProtonApiException(
    val httpStatus: Int,
    val code: Int?,
    message: String,
    val body: String = "",
) : Exception(message)

data class TransportConfig(
    val strategy: String = "auto",
    val proxyType: String = "socks",
    val proxyHost: String = "",
    val proxyPort: Int = 1080,
    val proxyUsername: String = "",
    val proxyPassword: String = "",
    val customBase: String = "",
    val spoofCountry: String = "",
    val timeoutSeconds: Long = 30,
)

/**
 * API transport with bypass strategies, ported from NetworkModule.kt /
 * ProxyEndpoints.kt (GPL-3.0).
 */
class ApiTransport(private val cfg: TransportConfig) {
    private val json = Json { ignoreUnknownKeys = true }

    private val client: HttpClient = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(15))
        .version(HttpClient.Version.HTTP_1_1)
        .apply {
            if (cfg.strategy == "custom_proxy" && cfg.proxyHost.isNotBlank()) {
                val type = if (cfg.proxyType == "socks") java.net.Proxy.Type.SOCKS else java.net.Proxy.Type.HTTP
                proxy(ProxySelector.of(InetSocketAddress(cfg.proxyHost.trim(), cfg.proxyPort)))
            }
        }
        .build()

    fun requestJson(
        method: String,
        path: String,
        payload: JsonObject? = null,
        accessToken: String? = null,
        sessionId: String? = null,
        extraHeaders: Map<String, String> = emptyMap(),
    ): JsonObject {
        val attempts: List<Pair<String, String>> = when (cfg.strategy) {
            "direct" -> listOf("direct" to DIRECT_BASE)
            "cloudflare" -> listOf("cloudflare" to CLOUDFLARE_BASE)
            "deno" -> listOf("deno" to DENO_BASE)
            "custom_proxy" -> listOf("custom_proxy" to DIRECT_BASE)
            else -> listOf(
                "direct" to DIRECT_BASE,
                "cloudflare" to CLOUDFLARE_BASE,
                "deno" to DENO_BASE,
            )
        }
        var last: Exception? = null
        for ((label, base) in attempts) {
            try {
                val url = when (label) {
                    "custom_proxy" -> if (cfg.customBase.isNotBlank()) base.rstrip() + path else base.rstrip() + path
                    else -> base.rstrip() + path
                }
                return doHttp(method, url, payload, accessToken, sessionId, extraHeaders)
            } catch (e: ProtonApiException) {
                throw e
            } catch (e: Exception) {
                last = e
            }
        }
        throw last ?: java.io.IOException("all strategies failed")
    }

    private fun String.rstrip(): String = trimEnd('/')

    private fun headers(accessToken: String?, sessionId: String?, extra: Map<String, String>): Map<String, String> {
        val h = LinkedHashMap<String, String>()
        h["User-Agent"] = Device.userAgent()
        h["x-pm-appversion"] = Device.appVersionHeader()
        h["x-pm-apiversion"] = "4"
        h["Accept"] = "application/vnd.protonmail.v1+json"
        h["Content-Type"] = "application/json"
        if (!accessToken.isNullOrBlank()) h["Authorization"] = "Bearer $accessToken"
        if (!sessionId.isNullOrBlank()) h["x-pm-uid"] = sessionId
        if (cfg.spoofCountry.length == 2) h["x-pm-country"] = cfg.spoofCountry.uppercase()
        h.putAll(extra)
        return h
    }

    private fun doHttp(
        method: String,
        url: String,
        payload: JsonObject?,
        accessToken: String?,
        sessionId: String?,
        extra: Map<String, String>,
    ): JsonObject {
        val builder = HttpRequest.newBuilder(URI.create(url))
            .timeout(Duration.ofSeconds(cfg.timeoutSeconds))
        headers(accessToken, sessionId, extra).forEach { (k, v) -> builder.header(k, v) }
        val body = payload?.toString() ?: ""
        builder.method(method, if (payload != null) HttpRequest.BodyPublishers.ofString(body) else HttpRequest.BodyPublishers.noBody())
        val resp: HttpResponse<String> = client.send(builder.build(), HttpResponse.BodyHandlers.ofString())
        val raw = resp.body() ?: ""
        if (resp.statusCode() >= 400) {
            val code = runCatching { json.parseToJsonElement(raw).let { (it as JsonObject)["Code"]?.jsonPrimitive?.intOrNull } }.getOrNull()
            throw ProtonApiException(resp.statusCode(), code, "HTTP ${resp.statusCode()} (Code=$code)", raw)
        }
        return runCatching { json.parseToJsonElement(raw) as JsonObject }.getOrElse { JsonObject(emptyMap()) }
    }
}

fun JsonObject.int(key: String, default: Int = 0): Int =
    (this[key] as? JsonPrimitive)?.intOrNull ?: default

fun JsonObject.str(key: String, default: String = ""): String {
    val v = this[key] as? JsonPrimitive ?: return default
    return if (v.isString) v.content else v.toString().trim('"')
}

fun JsonObject.bool(key: String, default: Boolean = false): Boolean {
    val v = this[key] as? JsonPrimitive ?: return default
    return v.content.equals("true", ignoreCase = true)
}
