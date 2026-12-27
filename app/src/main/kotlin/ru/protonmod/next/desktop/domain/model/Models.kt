package ru.protonmod.next.desktop.domain.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import ru.protonmod.next.desktop.data.remote.int
import ru.protonmod.next.desktop.data.remote.str

/** Настройки приложения (хранятся в settings.json). */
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

/** Сессия Proton + выданный WireGuard-сертификат (session.json). */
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
) {
    val loggedIn: Boolean get() = accessToken.isNotBlank() && sessionId.isNotBlank()
}

/** Физический узел (ExitIP + ключ X25519). */
data class PhysicalServer(
    val publicKey: String,
    val exitIp: String,
    val domain: String,
    val status: Int = 1,
    val servicesDown: Int = 0,
) {
    val endpoint: String get() = exitIp.ifBlank { domain }

    /** Узел принимает трафик: Status=1 и нет упавших сервисов (ServicesDown=0). */
    val healthy: Boolean get() = status == 1 && servicesDown == 0

    /** Годен для подключения: здоров и заполнены ключ/адрес. */
    val usable: Boolean get() = healthy && publicKey.isNotBlank() && endpoint.isNotBlank()
}

/** Логический сервер Proton (то, что видит пользователь в списке стран). */
data class Server(
    val id: String,
    val name: String,
    val country: String,
    val tier: Int,
    val load: Int,
    val physical: List<PhysicalServer>,
) {
    /** Бесплатный сервер (Tier=0): доступен гостевому тарифу. */
    val free: Boolean get() = tier == 0

    /** Физические узлы, готовые принимать трафик. */
    val usablePhysical: List<PhysicalServer> get() = physical.filter { it.usable }

    companion object {
        fun fromJson(o: JsonObject): Server = Server(
            id = o.str("ID"),
            name = o.str("Name"),
            country = o.str("ExitCountry").uppercase(),
            tier = o.int("Tier", 99),
            load = o.int("Load", 0),
            physical = (o["Servers"] as? JsonArray)?.mapNotNull { it as? JsonObject }?.map {
                PhysicalServer(
                    publicKey = it.str("X25519PublicKey"),
                    exitIp = it.str("ExitIP"),
                    domain = it.str("Domain"),
                    status = it.int("Status", 1),
                    servicesDown = it.int("ServicesDown", 0),
                )
            } ?: emptyList(),
        )
    }
}

/** Результат расчёта раздельного туннелирования. */
data class SplitTunnelPlan(
    val allowedIps: String,
    val excluded: List<String>,
    val notes: List<String>,
)

data class OperationResult(val ok: Boolean, val message: String)
