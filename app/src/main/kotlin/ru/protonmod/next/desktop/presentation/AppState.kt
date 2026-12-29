package ru.protonmod.next.desktop.presentation

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import ru.protonmod.next.desktop.di.AppContainer
import ru.protonmod.next.desktop.domain.model.AppInfo
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings

/** Состояние экранов; вся работа с сетью/системой идёт через use cases. */
class AppState(val container: AppContainer, val scope: CoroutineScope) {
    var settings by mutableStateOf(container.settingsRepository.load())
    var session by mutableStateOf(container.sessionRepository.load())
    var screen by mutableStateOf("home")
    var busy by mutableStateOf(false)
    var log by mutableStateOf("")
    var error by mutableStateOf("")
    var servers by mutableStateOf<List<Server>>(container.serversCached())
    // Статус службы проверяем в фоне (isUp() запускает sc.exe): в конструкторе, который
    // вызывается из композиции, это подвешивало окно на старте.
    var connected by mutableStateOf(false)
    var version by mutableStateOf(AppInfo.VERSION)
    var selected by mutableStateOf(settings.lastServer)
    var tick by mutableStateOf(0)

    val loggedIn: Boolean get() = session.loggedIn

    init {
        scope.launch(Dispatchers.IO) { refreshTunnel() }
    }

    fun refreshTunnel() {
        connected = container.checkTunnel.isUp()
        UiLog.w("refreshTunnel connected=$connected")
        tick++
    }

    fun go(target: String) {
        UiLog.w("go($target) from ${screen}")
        screen = target
        error = ""
    }

    fun back() {
        screen = when (screen) {
            "split", "api", "awg", "dns", "cert", "about" -> "settings"
            "countries", "settings" -> "home"
            else -> "home"
        }
        error = ""
    }

    fun run(block: suspend () -> Unit) {
        if (busy) return
        scope.launch(Dispatchers.IO) {
            busy = true
            error = ""
            try {
                block()
            } catch (e: Exception) {
                error = e.message ?: e.toString()
            } finally {
                busy = false
            }
        }
    }

    fun log(msg: String) {
        if (log != msg) {
            log = msg
            // Метка фазы в ui.log: по ней видно, на каком шаге случилось замирание интерфейса.
            UiWatchdog.note = msg
            UiLog.w("log: $msg")
        }
    }

    // --- use case wrappers -------------------------------------------------
    fun updateSettings(block: (Settings) -> Settings) {
        UiLog.w("updateSettings")
        settings = container.updateSettings(block)
    }

    fun guestLogin(onLog: (String) -> Unit = {}) {
        session = container.guestLogin(onLog)
    }

    fun fetchServers(onLog: (String) -> Unit = {}): List<Server> {
        val list = container.fetchServers(session, onLog)
        servers = list
        return list
    }

    fun refreshCertificate() {
        session = container.refreshCertificate(session)
    }

    fun logout() {
        container.logout(session)
        session = container.sessionRepository.load()
        servers = emptyList()
        connected = false
        tick++
    }

    fun ensureLoginThenConnect(server: String? = null) {
        UiLog.w("ensureLoginThenConnect($server) busy=$busy connected=$connected")
        run {
            if (!session.loggedIn) {
                log("Гостевой вход…")
                guestLogin { m -> log(m) }
            }
            if (servers.isEmpty()) {
                log("Загрузка списка серверов…")
                fetchServers { m -> log(m) }
            }
            // Выбор пользователя → последний сервер → быстрый бесплатный.
            // Платные (PRO) серверы не подключаются: для них нет трафика на гостевом тарифе.
            val preferred = server ?: selected.ifBlank { settings.lastServer }
            val known = servers.firstOrNull { it.name.equals(preferred, ignoreCase = true) }
            val target = if (known != null && known.free) preferred else pickQuickServer()
            if (target == null) {
                error = "Нет доступных бесплатных серверов. Обновите список серверов."
                return@run
            }
            if (preferred.isNotBlank() && target != preferred) {
                log("Сервер $preferred недоступен на бесплатном тарифе — подключаемся к $target")
            }
            log("Подключение…")
            val res = container.connect(session, target) { m -> log(m) }
            session = container.sessionRepository.load()
            settings = container.settingsRepository.load()
            if (res.ok) {
                selected = target
                log("")
            } else {
                error = res.message
            }
            refreshTunnel()
        }
    }

    fun disconnect() {
        UiLog.w("disconnect() busy=$busy")
        run {
            log("Отключение…")
            val res = container.disconnect()
            log("")
            if (!res.ok) error = res.message
            refreshTunnel()
        }
    }

    fun pickQuickServer(): String? = container.pickServer.quick()

    fun serverByCountry(cc: String): String? = container.pickServer.byCountry(cc)
}
