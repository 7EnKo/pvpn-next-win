package ru.protonmod.next.desktop.domain.usecase

import ru.protonmod.next.desktop.domain.model.OperationResult
import ru.protonmod.next.desktop.domain.model.PhysicalServer
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings
import ru.protonmod.next.desktop.domain.model.SplitTunnelPlan
import ru.protonmod.next.desktop.domain.repository.AuthRepository
import ru.protonmod.next.desktop.domain.repository.ServerRepository
import ru.protonmod.next.desktop.domain.repository.SessionRepository
import ru.protonmod.next.desktop.domain.repository.SettingsRepository
import ru.protonmod.next.desktop.domain.repository.SplitTunnelRepository
import ru.protonmod.next.desktop.domain.repository.TunnelRepository

class FakeSettingsRepo(var current: Settings = Settings()) : SettingsRepository {
    override fun load(): Settings = current
    override fun save(settings: Settings) { current = settings }
}

class FakeSessionRepo(var current: Session = Session()) : SessionRepository {
    override fun load(): Session = current
    override fun save(session: Session) { current = session }
}

class FakeAuthRepo : AuthRepository {
    var certCalls = 0
    override fun loginGuest(log: (String) -> Unit): Session = Session(accessToken = "t", sessionId = "s")
    override fun registerCertificate(session: Session, extended: Boolean): Session { certCalls++; return session }
    override fun logout(session: Session) {}
}

class FakeServerRepo(var list: List<Server> = emptyList()) : ServerRepository {
    override fun fetch(session: Session, log: (String) -> Unit): List<Server> = list
    override fun cached(): List<Server> = list
}

class FakeSplitRepo : SplitTunnelRepository {
    override fun plan(settings: Settings): SplitTunnelPlan = SplitTunnelPlan("0.0.0.0/0, ::/0", emptyList(), emptyList())
}

class FakeTunnelRepo(var rx: Long = 0) : TunnelRepository {
    var installs = 0
    var uninstalls = 0
    var lastConf = ""
    var installOk = true
    var state = "up"
    /** Если задано — status() отдаёт значения из очереди, затем state. */
    var statusQueue: ArrayDeque<String>? = null
    override fun writeConfig(text: String): String { lastConf = text; return "test.conf" }
    override fun install(configPath: String): OperationResult { installs++; return OperationResult(installOk, "installed") }
    override fun uninstall(): OperationResult { uninstalls++; return OperationResult(true, "removed") }
    override fun status(): String = statusQueue?.removeFirstOrNull() ?: state
    override fun rxBytes(): Long = rx
    override fun supportsAwg(): Boolean = true
}

fun server(
    name: String,
    country: String,
    tier: Int = 0,
    load: Int = 10,
    nodes: List<PhysicalServer> = listOf(PhysicalServer("KEY=$name", "1.2.3.4", "node.example")),
) = Server(id = name, name = name, country = country, tier = tier, load = load, physical = nodes)

fun loggedSession() = Session(
    accessToken = "token", sessionId = "sid", wgPrivateKey = "PRIV=",
    certExpiresAt = 0, vpnIpv4 = "10.2.0.2", vpnDns = "1.1.1.1",
)
