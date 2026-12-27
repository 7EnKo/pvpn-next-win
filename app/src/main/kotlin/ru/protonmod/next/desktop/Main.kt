package ru.protonmod.next.desktop

import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import androidx.compose.ui.window.rememberWindowState
import ru.protonmod.next.desktop.core.AppCore
import ru.protonmod.next.desktop.core.AppVersion
import ru.protonmod.next.desktop.core.NetUtil
import ru.protonmod.next.desktop.core.Tunnel
import ru.protonmod.next.desktop.core.str
import ru.protonmod.next.desktop.ui.App
import ru.protonmod.next.desktop.ui.AppState

fun main(args: Array<String>) {
    if (args.isNotEmpty()) {
        Cli.run(args)
        return
    }
    application {
        val core = remember { AppCore() }
        val scope = rememberCoroutineScope()
        val state = remember { AppState(core, scope) }
        val windowState = rememberWindowState(size = DpSize(430.dp, 840.dp))
        Window(
            onCloseRequest = ::exitApplication,
            title = "PVPN-Next",
            state = windowState,
        ) {
            App(state)
        }
    }
}

object Cli {
    fun run(args: Array<String>) {
        val core = AppCore()
        val cmd = args[0].lowercase()
        try {
            when (cmd) {
                "--version", "version" -> println("PVPN-Next Windows ${AppVersion.VERSION} (Kotlin / Compose)")
                "guest" -> {
                    core.guestLogin { println(it) }
                    println("Гостевой вход выполнен. UID: ${core.session.sessionId}")
                }
                "servers", "fetch-servers" -> {
                    val list = core.fetchServers { println(it) }
                    println("Серверов: ${list.size}")
                }
                "list-servers" -> {
                    core.loadServers().filter { it.str("Tier") == "0" }.take(30).forEach {
                        println("${it.str("Name")}  ${it.str("ExitCountry")}  load=${it.str("Load")}")
                    }
                }
                "connect" -> {
                    val name = args.getOrNull(1) ?: error("Укажите имя сервера")
                    val (ok, msg) = core.connect(name) { println(it) }
                    println(msg)
                    if (!ok) kotlin.system.exitProcess(1)
                }
                "disconnect" -> println(core.disconnect().second)
                "status" -> {
                    println("Tunnel: ${Tunnel.status()}")
                    println("Logged in: ${core.loggedIn}")
                    println("Server: ${core.settings.lastServer}")
                }
                "split" -> toggle(core, args, "splitTunnelEnabled")
                "ru-direct" -> toggle(core, args, "ruDirect")
                "lan" -> toggle(core, args, "allowLan")
                "keep-ssh" -> toggle(core, args, "keepSsh")
                "exclude" -> {
                    when (args.getOrNull(1) ?: "list") {
                        "add" -> {
                            val v = args.getOrNull(2) ?: error("Укажите IP или CIDR")
                            core.updateSettings { it.copy(splitTunnelEnabled = true, excludedIps = it.excludedIps + NetUtil.normalizeCidr(v)!!) }
                            println("Добавлено: $v")
                        }
                        "remove" -> {
                            val v = args.getOrNull(2) ?: error("Укажите IP или CIDR")
                            val n = NetUtil.normalizeCidr(v) ?: v
                            core.updateSettings { it.copy(excludedIps = it.excludedIps.filter { e -> NetUtil.normalizeCidr(e) != n }) }
                            println("Удалено: $v")
                        }
                        else -> {
                            println("Исключённые IP: ${core.settings.excludedIps.joinToString(", ").ifBlank { "—" }}")
                            println("split=${core.settings.splitTunnelEnabled} ru_direct=${core.settings.ruDirect} lan=${core.settings.allowLan} keep_ssh=${core.settings.keepSsh}")
                        }
                    }
                }
                "update" -> println("Обновления: https://github.com/${AppVersion.REPO}/releases")
                else -> {
                    println("PVPN-Next Windows ${AppVersion.VERSION}")
                    println("Команды: guest, servers, list-servers, connect <server>, disconnect, status,")
                    println("          split|ru-direct|lan|keep-ssh on|off, exclude add|remove|list, version")
                }
            }
        } catch (e: Exception) {
            println("Ошибка: ${e.message ?: e}")
            kotlin.system.exitProcess(1)
        }
    }

    private fun toggle(core: AppCore, args: Array<String>, field: String) {
        val value = args.getOrNull(1)?.lowercase()
        val cur = when (field) {
            "splitTunnelEnabled" -> core.settings.splitTunnelEnabled
            "ruDirect" -> core.settings.ruDirect
            "allowLan" -> core.settings.allowLan
            else -> core.settings.keepSsh
        }
        val new = when (value) { "on" -> true; "off" -> false; else -> cur }
        core.updateSettings {
            when (field) {
                "splitTunnelEnabled" -> it.copy(splitTunnelEnabled = new)
                "ruDirect" -> it.copy(ruDirect = new)
                "allowLan" -> it.copy(allowLan = new)
                else -> it.copy(keepSsh = new)
            }
        }
        println("$field = $new")
    }
}
