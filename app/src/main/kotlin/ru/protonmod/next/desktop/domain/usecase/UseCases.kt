package ru.protonmod.next.desktop.domain.usecase

import ru.protonmod.next.desktop.domain.model.AwgParams
import ru.protonmod.next.desktop.domain.model.OperationResult
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings
import ru.protonmod.next.desktop.domain.model.buildWireguardConf
import ru.protonmod.next.desktop.domain.model.parseAwgString
import ru.protonmod.next.desktop.domain.repository.AuthRepository
import ru.protonmod.next.desktop.domain.repository.ServerRepository
import ru.protonmod.next.desktop.domain.repository.SessionRepository
import ru.protonmod.next.desktop.domain.repository.SettingsRepository
import ru.protonmod.next.desktop.domain.repository.SplitTunnelRepository
import ru.protonmod.next.desktop.domain.repository.TunnelRepository
import java.time.Instant

/** Обновление настроек с сохранением. */
class UpdateSettingsUseCase(private val repository: SettingsRepository) {
    operator fun invoke(block: (Settings) -> Settings): Settings {
        val updated = block(repository.load())
        repository.save(updated)
        return updated
    }
}

/** Гарантирует наличие действующего VPN-сертификата. */
class EnsureCertificateUseCase(
    private val auth: AuthRepository,
    private val sessions: SessionRepository,
) {
    operator fun invoke(session: Session, extended: Boolean, log: (String) -> Unit = {}, force: Boolean = false): Session {
        val now = Instant.now().epochSecond
        val valid = session.wgPrivateKey.isNotBlank() && session.wgCertificate.isNotBlank() &&
            (session.certExpiresAt == 0L || session.certExpiresAt > now)
        if (valid && !force) return session
        log("Регистрация VPN-сертификата…")
        val updated = auth.registerCertificate(session, extended)
        sessions.save(updated)
        return updated
    }
}

/** Гостевой вход: сессия + сертификат. */
class GuestLoginUseCase(
    private val auth: AuthRepository,
    private val sessions: SessionRepository,
    private val settings: SettingsRepository,
    private val ensureCertificate: EnsureCertificateUseCase,
) {
    operator fun invoke(log: (String) -> Unit = {}): Session {
        val session = auth.loginGuest(log)
        sessions.save(session)
        return ensureCertificate(session, settings.load().extendedCert, log)
    }
}

/** Принудительное перевыпуск сертификата. */
class RefreshCertificateUseCase(
    private val settings: SettingsRepository,
    private val ensureCertificate: EnsureCertificateUseCase,
) {
    operator fun invoke(session: Session): Session =
        ensureCertificate(session, settings.load().extendedCert, force = true)
}

/** Загрузка списка серверов. */
class FetchServersUseCase(private val servers: ServerRepository) {
    operator fun invoke(session: Session, log: (String) -> Unit = {}): List<Server> = servers.fetch(session, log)
}

/** Подключение к серверу по имени: только бесплатные и только живые узлы. */
class ConnectUseCase(
    private val servers: ServerRepository,
    private val tunnel: TunnelRepository,
    private val split: SplitTunnelRepository,
    private val settings: SettingsRepository,
    private val sessions: SessionRepository,
    private val ensureCertificate: EnsureCertificateUseCase,
    private val attempts: Int = 3,
    private val handshakeTimeoutMs: Long = 8_000,
    private val pollMs: Long = 500,
) {
    operator fun invoke(session: Session, serverName: String, log: (String) -> Unit = {}): OperationResult {
        if (!session.loggedIn) return OperationResult(false, "Нет активной сессии. Выполните гостевой вход.")
        if (session.wgPrivateKey.isBlank()) return OperationResult(false, "Нет ключа WireGuard. Зарегистрируйте сертификат.")

        val all = servers.cached()
        val server = all.firstOrNull { it.name.equals(serverName, ignoreCase = true) }
            ?: all.firstOrNull { it.name.contains(serverName, ignoreCase = true) }
            ?: return OperationResult(false, "Сервер '$serverName' не найден в кэше. Обновите список серверов.")

        if (!server.free) {
            return OperationResult(false, "${server.name}: сервер только для подписки PRO. Выберите бесплатную страну.")
        }

        val candidates = server.usablePhysical
        if (candidates.isEmpty()) {
            return OperationResult(false, "У сервера ${server.name} нет доступных физических узлов (все нездоровы).")
        }

        val s = settings.load()
        var active = session
        val now = Instant.now().epochSecond
        if (session.certExpiresAt > 0 && session.certExpiresAt - now < 3600) {
            runCatching { active = ensureCertificate(session, s.extendedCert, force = true) }
        }

        val plan = split.plan(s)
        plan.notes.forEach { log("Split tunnel: $it") }

        val awg = if (s.useAwg && tunnel.supportsAwg()) parseAwgString(s.awg) else AwgParams()
        val dns = active.vpnDns.split(",").filter { it.isNotBlank() }.ifEmpty { listOf(s.dns) }

        var lastState = "unknown"
        for (attempt in 1..attempts.coerceAtLeast(1)) {
            val physical = candidates[(attempt - 1) % candidates.size]
            val conf = buildWireguardConf(
                privateKeyB64 = active.wgPrivateKey,
                serverPublicKeyB64 = physical.publicKey,
                endpointIp = physical.endpoint,
                endpointPort = 51820,
                localIpv4 = active.vpnIpv4.ifBlank { "10.2.0.2" },
                localIpv6 = active.vpnIpv6,
                dnsServers = dns,
                allowedIps = plan.allowedIps,
                awg = awg,
            )
            val path = tunnel.writeConfig(conf)
            log("Подключение к ${server.name} через ${physical.domain.ifBlank { physical.exitIp }} (попытка $attempt из $attempts)…")
            // Снимаем старый туннель, если служба вообще есть (в том числе в переходном
            // состоянии). Если её нет — лишний wireguard.exe не запускаем.
            val hadService = tunnel.exists()
            if (hadService) tunnel.uninstall()
            var result = tunnel.install(path)
            // Служба удаляется асинхронно: если установка снова видит старый туннель,
            // повторяем и снятие, и установку, а не только установку.
            var installTries = 0
            while (!result.ok && result.message.contains("already installed", ignoreCase = true) && installTries < 20) {
                Thread.sleep(pollMs)
                installTries++
                if (installTries % 4 == 0) tunnel.uninstall()
                result = tunnel.install(path)
            }
            if (!result.ok) {
                return if (result.message.contains("already installed", ignoreCase = true)) {
                    OperationResult(false, "Старый туннель не удалось снять: служба всё ещё занята. Подождите пару секунд и повторите подключение.")
                } else result
            }

            // Пока служба поднята, весь трафик системы идёт в туннель и без рукопожатия
            // просто теряется — поэтому ждём недолго: живой узел отвечает за доли секунды.
            var state = tunnel.status()
            var waited = 0L
            while (state != "up" && waited < 12_000) {
                Thread.sleep(pollMs)
                waited += pollMs
                state = tunnel.status()
            }
            lastState = state

            // Ждём подтверждения рукопожатия: служба может быть Running, а трафик не идти.
            // Один процесс на попытку вместо опроса счётчика каждые полсекунды.
            val rx = if (state == "up") tunnel.awaitRx(handshakeTimeoutMs) else 0L

            if (state == "up" && rx > 0) {
                // Закрываем утечку DNS: все запросы имён идут только через туннель.
                // Привязка DNS — это один вызов PowerShell (NRPT-правило), поэтому уводим его
                // с пути подключения: окно уже показывает «VPN активен», не дожидаясь его.
                Thread({ runCatching { tunnel.lockDns(dns) } }, "lock-dns").apply {
                    isDaemon = true
                    start()
                }
                val recent = (listOf(server.name) + s.recentServers.filter { it != server.name }).take(8)
                settings.save(s.copy(lastServer = server.name, recentServers = recent))
                return OperationResult(true, "Туннель установлен (${server.name}). Служба: $state, трафик пошёл.")
            }
            log("Рукопожатие не прошло (${server.name}, попытка $attempt из $attempts), пробуем снова…")
            tunnel.uninstall()
            Thread.sleep(pollMs)
        }
        runCatching { tunnel.unlockDns() }
        return OperationResult(
            false,
            "Туннель ${server.name} поднят (служба: $lastState), но трафик не пошёл за $attempts попыток. Попробуйте другую страну.",
        )
    }
}

/** Отключение туннеля. */
class DisconnectUseCase(private val tunnel: TunnelRepository) {
    operator fun invoke(): OperationResult {
        runCatching { tunnel.unlockDns() }
        val r = tunnel.uninstall()
        return if (r.ok) OperationResult(true, r.message.ifBlank { "Туннель отключён." }) else r
    }
}

/** Выход: удалить туннель и сессию. */
class LogoutUseCase(
    private val auth: AuthRepository,
    private val sessions: SessionRepository,
    private val tunnel: TunnelRepository,
) {
    operator fun invoke(session: Session) {
        runCatching { tunnel.uninstall() }
        runCatching { auth.logout(session) }
        sessions.save(Session())
    }
}

/** Состояние туннеля. */
class CheckTunnelUseCase(private val tunnel: TunnelRepository) {
    fun isUp(): Boolean = tunnel.status() == "up"
    fun status(): String = tunnel.status()
}

/** Выбор быстрого сервера: только бесплатные (Tier=0) серверы. */
class PickServerUseCase(private val servers: ServerRepository) {
    fun quick(): String? = pick(servers.cached())

    fun byCountry(country: String): String? {
        val list = servers.cached().filter { it.country.equals(country, ignoreCase = true) }
        return pick(list)
    }

    private fun pick(list: List<Server>): String? {
        val free = list.filter { it.free && it.usablePhysical.isNotEmpty() }
        if (free.isEmpty()) return null
        return free.minByOrNull { it.load }?.name
    }
}
