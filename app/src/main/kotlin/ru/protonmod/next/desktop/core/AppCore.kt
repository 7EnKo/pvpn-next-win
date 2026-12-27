package ru.protonmod.next.desktop.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import java.time.Instant

@Serializable
data class Settings(
    val strategy: String = "auto",
    @SerialName("proxy_type") val proxyType: String = "socks",
    @SerialName("proxy_host") val proxyHost: String = "",
    @SerialName("proxy_port") val proxyPort: Int = 1080,
    @SerialName("proxy_username") val proxyUsername: String = "",
    @SerialName("proxy_password") val proxyPassword: String = "",
    @SerialName("custom_base") val customBase: String = "",
    @SerialName("event_url") val eventUrl: String = "",
    @SerialName("spoof_country") val spoofCountry: String = "",
    val awg: String = Defaults.AWG,
    @SerialName("use_awg") val useAwg: Boolean = true,
    val dns: String = Defaults.DNS,
    val locale: String = "ru",
    @SerialName("extended_cert") val extendedCert: Boolean = true,
    @SerialName("split_tunnel_enabled") val splitTunnelEnabled: Boolean = false,
    @SerialName("excluded_ips") val excludedIps: List<String> = emptyList(),
    @SerialName("excluded_domains") val excludedDomains: List<String> = emptyList(),
    @SerialName("ru_direct") val ruDirect: Boolean = false,
    @SerialName("allow_lan") val allowLan: Boolean = true,
    @SerialName("keep_ssh") val keepSsh: Boolean = true,
    @SerialName("ssh_ports") val sshPorts: List<Int> = listOf(22, 7777),
    @SerialName("last_server") val lastServer: String = "",
    @SerialName("recent_servers") val recentServers: List<String> = emptyList(),
    @SerialName("check_updates") val checkUpdates: Boolean = true,
)

@Serializable
data class Session(
    @SerialName("access_token") val accessToken: String = "",
    @SerialName("refresh_token") val refreshToken: String = "",
    @SerialName("session_id") val sessionId: String = "",
    @SerialName("user_id") val userId: String = "",
    @SerialName("user_tier") val userTier: Int = 0,
    @SerialName("wg_private_key") val wgPrivateKey: String = "",
    @SerialName("wg_public_key_pem") val wgPublicKeyPem: String = "",
    @SerialName("wg_certificate") val wgCertificate: String = "",
    @SerialName("cert_expires_at") val certExpiresAt: Long = 0,
    @SerialName("cert_refresh_at") val certRefreshAt: Long = 0,
    @SerialName("vpn_ipv4") val vpnIpv4: String = "",
    @SerialName("vpn_ipv6") val vpnIpv6: String = "",
    @SerialName("vpn_dns") val vpnDns: String = "",
)

/** Application core: session, login, servers, connect. */
class AppCore(val dataDir: File = defaultDataDir()) {
    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true; prettyPrint = true }
    private val settingsFile = File(dataDir, "settings.json")
    private val sessionFile = File(dataDir, "session.json")
    private val serversFile = File(dataDir, "servers.json")
    val confFile = File(dataDir, "pvpn-next.conf")
    val ruListFile = File(dataDir, "ru-ipv4.txt")

    var settings: Settings = Settings()
        private set
    var session: Session = Session()
        private set

    private var transport: ApiTransport = buildTransport()
    private var api: ProtonApi = ProtonApi(transport)

    init {
        dataDir.mkdirs()
        runCatching { json.decodeFromString(Settings.serializer(), settingsFile.readText()) }
            .onSuccess { settings = it }
        runCatching { json.decodeFromString(Session.serializer(), sessionFile.readText()) }
            .onSuccess { session = it }
    }

    companion object {
        fun defaultDataDir(): File {
            System.getenv("PVPN_NEXT_HOME")?.let { if (it.isNotBlank()) return File(it) }
            val local = System.getenv("LOCALAPPDATA")
            if (!local.isNullOrBlank()) return File(local, "PVPN-Next")
            return File(System.getProperty("user.home", "."), ".pvpn-next")
        }
    }

    private fun buildTransport() = ApiTransport(
        TransportConfig(
            strategy = settings.strategy,
            proxyType = settings.proxyType,
            proxyHost = settings.proxyHost,
            proxyPort = settings.proxyPort,
            proxyUsername = settings.proxyUsername,
            proxyPassword = settings.proxyPassword,
            customBase = settings.customBase,
            spoofCountry = settings.spoofCountry,
        ),
    )

    fun updateSettings(block: (Settings) -> Settings) {
        settings = block(settings)
        runCatching { settingsFile.writeText(json.encodeToString(Settings.serializer(), settings)) }
        transport = buildTransport()
        api = ProtonApi(transport)
    }

    private fun saveSession() {
        runCatching { sessionFile.writeText(json.encodeToString(Session.serializer(), session)) }
    }

    val loggedIn: Boolean get() = session.accessToken.isNotBlank() && session.sessionId.isNotBlank()

    // -- auth -------------------------------------------------------------
    fun guestLogin(log: (String) -> Unit = {}): Session {
        val res = api.loginGuest(log = log)
        val token = res.str("access_token")
        val sid = res.str("session_id")
        val tier = api.maxTier(token, sid)
        session = session.copy(
            accessToken = token,
            refreshToken = res.str("refresh_token"),
            sessionId = sid,
            userId = res.str("user_id"),
            userTier = tier,
        )
        saveSession()
        ensureCertificate(log)
        return session
    }

    fun ensureCertificate(log: (String) -> Unit = {}) {
        val now = Instant.now().epochSecond
        if (session.wgPrivateKey.isNotBlank() && session.wgCertificate.isNotBlank() &&
            (session.certExpiresAt == 0L || session.certExpiresAt > now)
        ) return
        log("Регистрация VPN-сертификата…")
        refreshCertificate(settings.extendedCert)
    }

    fun refreshCertificate(extended: Boolean = settings.extendedCert): JsonObject {
        val kp = CryptoKeys.generateVpnKeypair()
        val mode = if (extended) "persistent" else null
        val resp = api.registerCertificate(session.accessToken, session.sessionId, mode, kp)
        val dns = (resp["DNS"] as? JsonArray)?.joinToString(",") { it.jsonPrimitive.content } ?: ""
        session = session.copy(
            wgPrivateKey = kp.privateKeyX25519B64,
            wgPublicKeyPem = kp.publicKeyPem,
            wgCertificate = resp.str("Certificate"),
            certExpiresAt = resp.str("ExpirationTime").toLongOrNull() ?: 0,
            certRefreshAt = resp.str("RefreshTime").toLongOrNull() ?: 0,
            vpnIpv4 = resp.str("IPv4"),
            vpnIpv6 = resp.str("IPv6"),
            vpnDns = dns,
        )
        saveSession()
        return resp
    }

    fun logout() {
        runCatching { Tunnel.uninstall() }
        runCatching { api.logout(session.accessToken, session.sessionId) }
        session = Session()
        saveSession()
    }

    // -- servers ----------------------------------------------------------
    fun fetchServers(log: (String) -> Unit = {}): List<JsonObject> {
        log("Загрузка списка серверов…")
        val arr = api.fetchServers(session.accessToken, session.sessionId)
        runCatching { serversFile.writeText(arr.toString()) }
        return arr.mapNotNull { it as? JsonObject }
    }

    fun loadServers(): List<JsonObject> {
        if (!serversFile.isFile) return emptyList()
        return runCatching {
            (json.parseToJsonElement(serversFile.readText()) as JsonArray).mapNotNull { it as? JsonObject }
        }.getOrElse { emptyList() }
    }

    fun findServer(name: String): JsonObject? {
        val servers = loadServers()
        servers.firstOrNull { it.str("Name").equals(name, ignoreCase = true) }?.let { return it }
        return servers.firstOrNull { it.str("Name").contains(name, ignoreCase = true) }
    }

    // -- split tunnelling --------------------------------------------------
    fun splitExclusions(): Pair<List<String>, List<String>> {
        val s = settings
        val excluded = ArrayList<String>()
        val notes = ArrayList<String>()
        if (s.allowLan) excluded += NetUtil.LAN_V4
        if (s.splitTunnelEnabled) {
            s.excludedIps.forEach { e -> NetUtil.normalizeCidr(e)?.let { excluded += it } }
            s.excludedDomains.forEach { d ->
                val ips = NetUtil.resolveIpv4(d)
                if (ips.isEmpty()) notes += "домен $d: не разрешён"
                else {
                    excluded += ips
                    notes += "домен $d → ${ips.size} адр."
                }
            }
        }
        if (s.ruDirect) {
            val ru = NetUtil.loadRuCidrs(ruListFile)
            if (ru.isNotEmpty()) {
                excluded += ru
                notes += "RU напрямую: ${ru.size} префиксов"
            } else {
                notes += "RU напрямую: список недоступен"
            }
        }
        if (s.keepSsh) {
            val peers = NetUtil.establishedPeers(s.sshPorts.toSet())
            if (peers.isNotEmpty()) {
                excluded += peers
                notes += "SSH: " + peers.joinToString(", ")
            }
        }
        return excluded to notes
    }

    fun allowedIpsForConnect(): Pair<String, List<String>> {
        val (excluded, notes) = splitExclusions()
        if (excluded.isEmpty()) return "0.0.0.0/0, ::/0" to notes
        return NetUtil.complementOfDefault(excluded).joinToString(", ") to notes
    }

    // -- connect ------------------------------------------------------------
    fun buildConf(logical: JsonObject, awgOverride: String? = null, allowedIps: String): Pair<String, JsonObject> {
        val servers = (logical["Servers"] as? JsonArray)?.mapNotNull { it as? JsonObject } ?: emptyList()
        val physical = servers.firstOrNull {
            it.str("X25519PublicKey").isNotBlank() && (it.str("ExitIP").isNotBlank() || it.str("Domain").isNotBlank())
        } ?: throw IllegalStateException("Нет физических узлов для ${logical.str("Name")}")
        val pub = physical.str("X25519PublicKey")
        val endpointIp = physical.str("ExitIP").ifBlank { physical.str("Domain") }
        val priv = session.wgPrivateKey
        if (priv.isBlank()) throw IllegalStateException("Нет ключа WireGuard — выполните гостевой вход.")
        val local4 = session.vpnIpv4.ifBlank { "10.2.0.2" }
        val dnsList = session.vpnDns.split(",").filter { it.isNotBlank() }.ifEmpty { listOf(settings.dns) }
        val awg = when {
            awgOverride != null -> parseAwgString(awgOverride)
            settings.useAwg -> parseAwgString(settings.awg)
            else -> AwgParams()
        }
        val conf = buildWireguardConf(
            privateKeyB64 = priv,
            serverPublicKeyB64 = pub,
            endpointIp = endpointIp,
            endpointPort = 51820,
            localIpv4 = local4,
            localIpv6 = session.vpnIpv6,
            dnsServers = dnsList,
            allowedIps = allowedIps,
            awg = awg,
        )
        return conf to physical
    }

    fun connect(serverName: String, log: (String) -> Unit = {}): Pair<Boolean, String> {
        if (!loggedIn) return false to "Нет активной сессии. Выполните гостевой вход."
        if (session.wgPrivateKey.isBlank()) return false to "Нет ключа WireGuard. Зарегистрируйте сертификат."
        val logical = findServer(serverName) ?: return false to
            "Сервер '$serverName' не найден в кэше. Обновите список серверов."
        val now = Instant.now().epochSecond
        if (session.certExpiresAt > 0 && session.certExpiresAt - now < 3600) {
            runCatching { refreshCertificate() }
        }
        var awgOverride: String? = null
        val tool = Tunnel.findTool()
        if (tool != null && tool.kind == "wireguard") awgOverride = ""
        val (allowedIps, notes) = allowedIpsForConnect()
        notes.forEach { log("Split tunnel: $it") }
        val (conf, physical) = buildConf(logical, awgOverride, allowedIps)
        confFile.parentFile?.mkdirs()
        confFile.writeText(conf)
        log("Подключение к ${logical.str("Name")} через ${physical.str("Domain").ifBlank { physical.str("ExitIP") }}…")
        Tunnel.uninstall()
        val (ok, msg) = Tunnel.install(confFile.absolutePath)
        if (ok) {
            val rec = (listOf(serverName) + settings.recentServers.filter { it != serverName }).take(8)
            updateSettings { it.copy(lastServer = serverName, recentServers = rec) }
            return true to "Туннель установлен (${logical.str("Name")}). Служба: ${Tunnel.status()}. $msg"
        }
        return false to msg
    }

    fun disconnect(): Pair<Boolean, String> {
        val (ok, msg) = Tunnel.uninstall()
        return ok to msg.ifBlank { "Туннель отключён." }
    }

    fun serversJson(): String = buildJsonArray { }.toString()

    fun statusText(): String = if (Tunnel.status() == "up") "Подключено" else "Отключено"
}
