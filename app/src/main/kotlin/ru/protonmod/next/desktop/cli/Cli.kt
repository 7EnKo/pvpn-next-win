package ru.protonmod.next.desktop.cli

import ru.protonmod.next.desktop.data.system.NetUtil
import ru.protonmod.next.desktop.di.AppContainer
import ru.protonmod.next.desktop.domain.model.AppInfo

/** Консольный режим: pvpn-next --version | guest | servers | connect <имя> | ... */
object Cli {
    fun run(args: Array<String>) {
        val app = AppContainer()
        val cmd = args[0].lowercase()
        try {
            when (cmd) {
                "--version", "version" -> println("PVPN-Next Windows ${AppInfo.VERSION} (Kotlin / Compose)")
                "guest" -> {
                    val session = app.guestLogin { println(it) }
                    println("Гостевой вход выполнен. UID: ${session.sessionId}")
                }
                "servers", "fetch-servers" -> {
                    val list = app.fetchServers(app.sessionRepository.load()) { println(it) }
                    println("Серверов: ${list.size}")
                }
                "list-servers" -> {
                    app.serversCached().filter { it.tier == 0 }.take(30).forEach {
                        println("${it.name}  ${it.country}  load=${it.load}")
                    }
                }
                "connect" -> {
                    val name = args.getOrNull(1) ?: error("Укажите имя сервера")
                    val res = app.connect(app.sessionRepository.load(), name) { println(it) }
                    println(res.message)
                    if (!res.ok) kotlin.system.exitProcess(1)
                }
                "disconnect" -> println(app.disconnect().message)
                "status" -> {
                    val s = app.settingsRepository.load()
                    println("Tunnel: ${app.checkTunnel.status()}")
                    println("Logged in: ${app.sessionRepository.load().loggedIn}")
                    println("Server: ${s.lastServer}")
                }
                "split" -> toggle(app, args, "splitTunnelEnabled")
                "ru-direct" -> toggle(app, args, "ruDirect")
                "lan" -> toggle(app, args, "allowLan")
                "keep-ssh" -> toggle(app, args, "keepSsh")
                "exclude" -> exclude(app, args)
                "update" -> println("Обновления: https://github.com/${AppInfo.REPO}/releases")
                else -> help()
            }
        } catch (e: Exception) {
            println("Ошибка: ${e.message ?: e}")
            kotlin.system.exitProcess(1)
        }
    }

    private fun exclude(app: AppContainer, args: Array<String>) {
        when (args.getOrNull(1) ?: "list") {
            "add" -> {
                val v = args.getOrNull(2) ?: error("Укажите IP или CIDR")
                val n = NetUtil.normalizeCidr(v) ?: error("Некорректный адрес: $v")
                app.updateSettings { it.copy(splitTunnelEnabled = true, excludedIps = it.excludedIps + n) }
                println("Добавлено: $v")
            }
            "remove" -> {
                val v = args.getOrNull(2) ?: error("Укажите IP или CIDR")
                val n = NetUtil.normalizeCidr(v) ?: v
                app.updateSettings { it.copy(excludedIps = it.excludedIps.filter { e -> NetUtil.normalizeCidr(e) != n }) }
                println("Удалено: $v")
            }
            else -> {
                val s = app.settingsRepository.load()
                println("Исключённые IP: ${s.excludedIps.joinToString(", ").ifBlank { "—" }}")
                println("split=${s.splitTunnelEnabled} ru_direct=${s.ruDirect} lan=${s.allowLan} keep_ssh=${s.keepSsh}")
            }
        }
    }

    private fun toggle(app: AppContainer, args: Array<String>, field: String) {
        val value = args.getOrNull(1)?.lowercase()
        val cur = app.settingsRepository.load().let {
            when (field) {
                "splitTunnelEnabled" -> it.splitTunnelEnabled
                "ruDirect" -> it.ruDirect
                "allowLan" -> it.allowLan
                else -> it.keepSsh
            }
        }
        val new = when (value) { "on" -> true; "off" -> false; else -> cur }
        app.updateSettings {
            when (field) {
                "splitTunnelEnabled" -> it.copy(splitTunnelEnabled = new)
                "ruDirect" -> it.copy(ruDirect = new)
                "allowLan" -> it.copy(allowLan = new)
                else -> it.copy(keepSsh = new)
            }
        }
        println("$field = $new")
    }

    private fun help() {
        println("PVPN-Next Windows ${AppInfo.VERSION}")
        println("Команды: guest, servers, list-servers, connect <server>, disconnect, status,")
        println("          split|ru-direct|lan|keep-ssh on|off, exclude add|remove|list, version")
    }
}
