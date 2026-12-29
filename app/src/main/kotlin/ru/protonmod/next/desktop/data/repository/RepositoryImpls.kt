package ru.protonmod.next.desktop.data.repository

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.jsonPrimitive
import ru.protonmod.next.desktop.data.local.JsonServerCache
import ru.protonmod.next.desktop.data.remote.CryptoKeys
import ru.protonmod.next.desktop.data.remote.str
import ru.protonmod.next.desktop.data.system.NetUtil
import ru.protonmod.next.desktop.data.tunnel.Tunnel
import ru.protonmod.next.desktop.domain.model.OperationResult
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings
import ru.protonmod.next.desktop.domain.model.SplitTunnelPlan
import ru.protonmod.next.desktop.domain.repository.AuthRepository
import ru.protonmod.next.desktop.domain.repository.ServerRepository
import ru.protonmod.next.desktop.domain.repository.SplitTunnelRepository
import ru.protonmod.next.desktop.domain.repository.TunnelRepository
import java.io.File

class ProtonAuthRepositoryImpl(private val api: ProtonApiProvider) : AuthRepository {
    override fun loginGuest(log: (String) -> Unit): Session {
        val client = api.create()
        val res = client.loginGuest(log = log)
        val token = res.str("access_token")
        val sid = res.str("session_id")
        val tier = client.maxTier(token, sid)
        return Session(
            accessToken = token,
            refreshToken = res.str("refresh_token"),
            sessionId = sid,
            userId = res.str("user_id"),
            userTier = tier,
        )
    }

    override fun registerCertificate(session: Session, extended: Boolean): Session {
        val kp = CryptoKeys.generateVpnKeypair()
        val resp = api.create().registerCertificate(
            session.accessToken,
            session.sessionId,
            if (extended) "persistent" else null,
            kp,
        )
        val dns = (resp["DNS"] as? JsonArray)?.joinToString(",") { it.jsonPrimitive.content } ?: ""
        return session.copy(
            wgPrivateKey = kp.privateKeyX25519B64,
            wgPublicKeyPem = kp.publicKeyPem,
            wgCertificate = resp.str("Certificate"),
            certExpiresAt = resp.str("ExpirationTime").toLongOrNull() ?: 0,
            certRefreshAt = resp.str("RefreshTime").toLongOrNull() ?: 0,
            vpnIpv4 = resp.str("IPv4"),
            vpnIpv6 = resp.str("IPv6"),
            vpnDns = dns,
        )
    }

    override fun logout(session: Session) {
        runCatching { api.create().logout(session.accessToken, session.sessionId) }
    }
}

class ProtonServerRepositoryImpl(
    private val api: ProtonApiProvider,
    private val cache: JsonServerCache,
) : ServerRepository {
    override fun fetch(session: Session, log: (String) -> Unit): List<Server> {
        log("Загрузка списка серверов…")
        val arr = api.create().fetchServers(session.accessToken, session.sessionId)
        cache.saveRaw(arr)
        val list = arr.mapNotNull { it as? kotlinx.serialization.json.JsonObject }.map { Server.fromJson(it) }
        cache.remember(list)
        return list
    }

    override fun cached(): List<Server> = cache.load()
}

class WireGuardTunnelRepositoryImpl(private val confFile: File) : TunnelRepository {
    override fun writeConfig(text: String): String {
        confFile.parentFile?.mkdirs()
        confFile.writeText(text)
        return confFile.absolutePath
    }

    override fun install(configPath: String): OperationResult {
        val (ok, msg) = Tunnel.install(configPath)
        return OperationResult(ok, msg)
    }

    override fun uninstall(): OperationResult {
        val (ok, msg) = Tunnel.uninstall()
        return OperationResult(ok, msg)
    }

    override fun status(): String = Tunnel.status()
    override fun exists(): Boolean = Tunnel.exists()

    override fun rxBytes(): Long = Tunnel.rxBytes()
    override fun awaitRx(timeoutMs: Long): Long = Tunnel.awaitRx(timeoutMs = timeoutMs)

    override fun lockDns(dnsServers: List<String>): String = Tunnel.lockDns(dnsServers)

    override fun unlockDns(): String = Tunnel.unlockDns()

    override fun supportsAwg(): Boolean {
        val tool = Tunnel.findTool() ?: return true
        return tool.kind != "wireguard"
    }
}

class SplitTunnelRepositoryImpl(private val ruListFile: File) : SplitTunnelRepository {
    override fun plan(settings: Settings): SplitTunnelPlan {
        val excluded = ArrayList<String>()
        val notes = ArrayList<String>()
        if (settings.allowLan) excluded += NetUtil.LAN_V4
        if (settings.splitTunnelEnabled) {
            settings.excludedIps.forEach { e -> NetUtil.normalizeCidr(e)?.let { excluded += it } }
            settings.excludedDomains.forEach { d ->
                val ips = NetUtil.resolveIpv4(d)
                if (ips.isEmpty()) notes += "домен $d: не разрешён"
                else {
                    excluded += ips
                    notes += "домен $d → ${ips.size} адр."
                }
            }
        }
        if (settings.ruDirect) {
            val ru = NetUtil.loadRuCidrs(ruListFile)
            if (ru.isNotEmpty()) {
                excluded += ru
                notes += "RU напрямую: ${ru.size} префиксов"
            } else {
                notes += "RU напрямую: список недоступен"
            }
        }
        if (settings.keepSsh) {
            val peers = NetUtil.establishedPeers(settings.sshPorts.toSet())
            if (peers.isNotEmpty()) {
                excluded += peers
                notes += "SSH: " + peers.joinToString(", ")
            }
        }
        val allowed = if (excluded.isEmpty()) "0.0.0.0/0, ::/0"
        else NetUtil.complementOfDefault(excluded).joinToString(", ")
        return SplitTunnelPlan(allowedIps = allowed, excluded = excluded, notes = notes)
    }
}
