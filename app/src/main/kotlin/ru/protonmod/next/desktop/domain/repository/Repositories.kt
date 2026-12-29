package ru.protonmod.next.desktop.domain.repository

import ru.protonmod.next.desktop.domain.model.OperationResult
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings
import ru.protonmod.next.desktop.domain.model.SplitTunnelPlan

/** Хранилище пользовательских настроек. */
interface SettingsRepository {
    fun load(): Settings
    fun save(settings: Settings)
}

/** Хранилище сессии и сертификата. */
interface SessionRepository {
    fun load(): Session
    fun save(session: Session)
}

/** Авторизация в Proton (гостевой вход) и VPN-сертификат. */
interface AuthRepository {
    fun loginGuest(log: (String) -> Unit): Session
    fun registerCertificate(session: Session, extended: Boolean): Session
    fun logout(session: Session)
}

/** Список серверов Proton. */
interface ServerRepository {
    fun fetch(session: Session, log: (String) -> Unit): List<Server>
    fun cached(): List<Server>
}

/** Системный VPN-туннель (WireGuard / AmneziaWG). */
interface TunnelRepository {
    fun writeConfig(text: String): String
    fun install(configPath: String): OperationResult
    fun uninstall(): OperationResult
    fun status(): String
    /** Служба туннеля есть (в любом состоянии) — значит перед установкой её надо снять. */
    fun exists(): Boolean = status() != "unknown"
    /** Сколько байт пришло из туннеля: >0 значит рукопожатие состоялось. */
    fun rxBytes(): Long = 0
    /** Дождаться трафика в туннеле (0 — не дождались за отведённое время). */
    fun awaitRx(timeoutMs: Long): Long = rxBytes()
    /** Привязать DNS к туннелю (защита от утечки DNS). */
    fun lockDns(dnsServers: List<String>): String = ""
    /** Снять DNS-блокировку. */
    fun unlockDns(): String = ""
    fun supportsAwg(): Boolean
}

/** Расчёт исключений раздельного туннелирования. */
interface SplitTunnelRepository {
    fun plan(settings: Settings): SplitTunnelPlan
}
