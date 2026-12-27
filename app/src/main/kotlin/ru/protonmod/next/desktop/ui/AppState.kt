package ru.protonmod.next.desktop.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import ru.protonmod.next.desktop.core.AppCore
import ru.protonmod.next.desktop.core.Tunnel
import ru.protonmod.next.desktop.core.int
import ru.protonmod.next.desktop.core.str

class AppState(val core: AppCore, val scope: CoroutineScope) {
    var screen by mutableStateOf("home")
    var busy by mutableStateOf(false)
    var log by mutableStateOf("")
    var error by mutableStateOf("")
    var servers by mutableStateOf<List<JsonObject>>(emptyList())
    var connected by mutableStateOf(Tunnel.status() == "up")
    var loggedIn by mutableStateOf(core.loggedIn)
    var version by mutableStateOf(ru.protonmod.next.desktop.core.AppVersion.VERSION)
    var selected by mutableStateOf(core.settings.lastServer)
    var tick by mutableStateOf(0)

    init {
        servers = core.loadServers()
        refreshTunnel()
    }

    fun refreshTunnel() {
        connected = Tunnel.status() == "up"
        tick++
    }

    fun go(target: String) {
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
        log = msg
    }

    fun ensureLoginThenConnect(server: String? = null) {
        run {
            if (!core.loggedIn) {
                log("Гостевой вход…")
                core.guestLogin { m -> log(m) }
                loggedIn = true
            }
            if (servers.isEmpty()) {
                log("Загрузка списка серверов…")
                servers = core.fetchServers { m -> log(m) }
            }
            val target = server ?: pickQuickServer()
            if (target == null) {
                error = "Нет доступных серверов"
                return@run
            }
            log("Подключение…")
            val (ok, msg) = core.connect(target) { m -> log(m) }
            if (ok) {
                selected = target
                log("")
            } else {
                error = msg
            }
            refreshTunnel()
        }
    }

    fun disconnect() {
        run {
            log("Отключение…")
            core.disconnect()
            log("")
            refreshTunnel()
        }
    }

    fun pickQuickServer(): String? {
        val s = servers
        if (s.isEmpty()) return null
        val free = s.filter { it.int("Tier", 99) == 0 }.ifEmpty { s }
        return free.minByOrNull { it.int("Load", 100) }?.str("Name")
    }

    fun serverByCountry(cc: String): String? {
        val list = servers.filter { it.str("ExitCountry").equals(cc, true) }
        val free = list.filter { it.int("Tier", 99) == 0 }.ifEmpty { list }
        return free.minByOrNull { it.int("Load", 100) }?.str("Name")
    }
}
