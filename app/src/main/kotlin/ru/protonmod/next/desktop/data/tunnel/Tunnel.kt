package ru.protonmod.next.desktop.data.tunnel

import java.io.File

/**
 * Windows tunnel management via the official WireGuard / AmneziaWG tools:
 *   <tool>.exe /installtunnelservice <config.conf>
 *   <tool>.exe /uninstalltunnelservice <name>
 * Service name = config file basename without extension.
 */
object Tunnel {
    const val TUNNEL_NAME = "pvpn-next"

    data class Tool(val kind: String, val path: String)

    // Найденный инструмент кешируем: поиск каждый раз перебирал каталоги и PATH.
    // Отрицательный результат не кешируем — WireGuard могли поставить уже после запуска.
    @Volatile
    private var cachedTool: Tool? = null

    fun findTool(): Tool? {
        cachedTool?.let { return it }
        val found = detectTool() ?: return null
        cachedTool = found
        return found
    }

    private fun detectTool(): Tool? {
        System.getenv("PVPN_WIREGUARD_EXE")?.let { v ->
            if (File(v).isFile) return Tool(if (v.lowercase().contains("amnezia")) "amneziawg" else "wireguard", v)
        }
        System.getenv("PVPN_AMNEZIAWG_EXE")?.let { v ->
            if (File(v).isFile) return Tool(if (v.lowercase().contains("amnezia")) "amneziawg" else "wireguard", v)
        }
        val here = File(System.getProperty("user.dir", "."))
        for (sub in listOf("engine", ".", "tools")) {
            val d = File(here, sub)
            for (n in listOf("amneziavpn.exe", "amneziawg.exe")) {
                val f = File(d, n); if (f.isFile) return Tool("amneziawg", f.absolutePath)
            }
            val wg = File(d, "wireguard.exe"); if (wg.isFile) return Tool("wireguard", wg.absolutePath)
        }
        for ((kind, dir, names) in listOf(
            Triple("amneziawg", "C:\\Program Files\\AmneziaWG", listOf("amneziavpn.exe", "amneziawg.exe")),
            Triple("wireguard", "C:\\Program Files\\WireGuard", listOf("wireguard.exe")),
        )) {
            for (n in names) {
                val f = File(dir, n); if (f.isFile) return Tool(kind, f.absolutePath)
            }
        }
        val pathEnv = System.getenv("PATH") ?: ""
        for ((name, kind) in listOf("amneziavpn.exe" to "amneziawg", "amneziawg.exe" to "amneziawg", "wireguard.exe" to "wireguard")) {
            for (dir in pathEnv.split(';')) {
                if (dir.isBlank()) continue
                val f = File(dir, name); if (f.isFile) return Tool(kind, f.absolutePath)
            }
        }
        return null
    }

    private fun run(tool: String, args: List<String>): Pair<Int, String> {
        return try {
            val p = ProcessBuilder(listOf(tool) + args).redirectErrorStream(true).start()
            val out = p.inputStream.bufferedReader().readText()
            p.waitFor()
            p.exitValue() to out
        } catch (e: Exception) {
            -1 to (e.message ?: "error")
        }
    }

    fun install(configPath: String): Pair<Boolean, String> {
        val tool = findTool() ?: return false to
            "Не найден wireguard.exe / amneziavpn.exe. Установите WireGuard (https://www.wireguard.com/install/) или AmneziaWG и повторите. Конфиг уже сохранён рядом с программой."
        val (code, out) = run(tool.path, listOf("/installtunnelservice", File(configPath).absolutePath))
        if (code == 0) return true to (out.trim().ifEmpty { "Туннель установлен." })
        val text = out.trim().ifBlank { "нет подробностей" }
        // Совет про администратора — только когда дело действительно в правах:
        // при «Tunnel already installed and running» он сбивает с толку.
        val denied = code == 5 || text.contains("access is denied", ignoreCase = true) ||
            text.contains("отказано", ignoreCase = true) || text.contains("requires elevation", ignoreCase = true)
        val hint = if (denied) " Запустите приложение от имени администратора." else ""
        return false to "Ошибка установки туннеля (код $code): $text.$hint"
    }

    fun uninstall(name: String = TUNNEL_NAME): Pair<Boolean, String> {
        val tool = findTool() ?: return false to "wireguard.exe / amneziavpn.exe не найден."
        val (code, out) = run(tool.path, listOf("/uninstalltunnelservice", name))
        if (code == 0) return true to out.trim()
        return false to "Не удалось отключить туннель (код $code): ${out.trim().ifBlank { "нет прав администратора" }}"
    }

    /** Выполнить PowerShell-скрипт и вернуть вывод. */
    fun ps(script: String): String {
        return try {
            val p = ProcessBuilder("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script)
                .redirectErrorStream(true).start()
            val out = p.inputStream.bufferedReader().readText()
            p.waitFor()
            out.trim()
        } catch (e: Exception) {
            e.message ?: "error"
        }
    }

    /**
     * Привязывает DNS к туннелю, чтобы запросы не уходили провайдеру:
     *  - NRPT-правило для всех имён → DNS туннеля (идёт только через VPN);
     *  - поднимает приоритет интерфейса туннеля.
     *
     * Раньше здесь ещё перезапускалась служба DNS-клиента (Restart-Service Dnscache -Force)
     * и правились глобальные ключи реестра Dnscache. Перезапуск с -Force останавливает
     * и зависимые службы (в том числе Network Location Awareness), то есть на пару секунд
     * перезагружается сетевая подсистема всей системы: все приложения разом получают
     * «сеть изменилась», проводник и браузеры подвисают, хотя процессор простаивает.
     * NRPT-правило применяется сразу, без перезапуска служб, и снимается в unlockDns().
     */
    fun lockDns(dnsServers: List<String>, name: String = TUNNEL_NAME): String {
        val servers = dnsServers.filter { it.isNotBlank() }
        if (servers.isEmpty()) return "no dns servers"
        val list = servers.joinToString(",")
        val script = listOf(
            "Get-DnsClientNrptRule -ErrorAction SilentlyContinue | Where-Object { \$_.Comment -eq 'PVPN-Next' } | Remove-DnsClientNrptRule -Force -ErrorAction SilentlyContinue",
            "Add-DnsClientNrptRule -Namespace '.' -NameServers $list -Comment 'PVPN-Next' -ErrorAction Stop | Out-Null",
            "Set-NetIPInterface -InterfaceAlias '$name' -InterfaceMetric 1 -ErrorAction SilentlyContinue",
            "'dns-locked: $list'",
        ).joinToString("; ")
        return ps(script)
    }

    /** Снимает DNS-блокировку туннеля. */
    fun unlockDns(): String {
        val script = listOf(
            "Get-DnsClientNrptRule -ErrorAction SilentlyContinue | Where-Object { \$_.Comment -eq 'PVPN-Next' } | Remove-DnsClientNrptRule -Force -ErrorAction SilentlyContinue",
            // Чистим глобальные ключи, которые ставили версии 2.3.4 и старше (без перезапуска служб).
            "Remove-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Dnscache\\Parameters' -Name 'DisableSmartNameResolution' -ErrorAction SilentlyContinue",
            "Remove-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Dnscache\\Parameters' -Name 'DisableParallelAandAAAA' -ErrorAction SilentlyContinue",
            "'dns-unlocked'",
        ).joinToString("; ")
        return ps(script)
    }

    /**
     * Ждёт рукопожатие одним процессом PowerShell: сам опрашивает счётчик адаптера
     * и печатает первое ненулевое значение (или 0 по таймауту).
     *
     * Раньше счётчик читался новым процессом PowerShell каждые полсекунды, а холодный
     * старт PowerShell на Windows — это сотни миллисекунд CPU, десятки мегабайт памяти
     * и проверка антивирусом на каждый запуск. За 3 попытки подключения набегало до
     * ~90 таких запусков, и всё это время машина была занята фоновой работой.
     */
    fun awaitRx(name: String = TUNNEL_NAME, timeoutMs: Long): Long {
        // На Windows ждём молча, опрашивая счётчик адаптера через iphlpapi: ни PowerShell,
        // ни других процессов при этом не запускается.
        if (Win32.hasInterfaceApi) {
            val deadline = System.currentTimeMillis() + timeoutMs
            while (true) {
                val iface = Win32.interfaces()?.firstOrNull { it.alias.equals(name, ignoreCase = true) }
                if (iface != null && iface.inOctets > 0) return iface.inOctets
                if (System.currentTimeMillis() >= deadline) return 0L
                try {
                    Thread.sleep(200)
                } catch (_: InterruptedException) {
                    return 0L
                }
            }
        }
        val script = "\$n='$name'; \$end=(Get-Date).AddMilliseconds($timeoutMs); \$v=0; " +
            "while ((Get-Date) -lt \$end) { " +
            "\$x=(Get-NetAdapterStatistics -Name \$n -ErrorAction SilentlyContinue).ReceivedBytes; " +
            "if (\$x -ne \$null -and [int64]\$x -gt 0) { \$v=[int64]\$x; break }; " +
            "Start-Sleep -Milliseconds 300 }; " +
            "Write-Output \$v"
        val out = ps(script)
        return out.lineSequence().mapNotNull { it.trim().toLongOrNull() }.firstOrNull() ?: 0L
    }

    /** Байты, принятые из туннеля (0 = рукопожатие не состоялось). */
    fun rxBytes(name: String = TUNNEL_NAME): Long {
        // На Windows читаем счётчик адаптера напрямую из таблицы интерфейсов — без процессов.
        if (Win32.hasInterfaceApi) {
            return Win32.interfaces()?.firstOrNull { it.alias.equals(name, ignoreCase = true) }?.inOctets ?: 0L
        }
        return try {
            val p = ProcessBuilder(
                "powershell.exe", "-NoProfile", "-Command",
                "(Get-NetAdapterStatistics -Name '$name' -ErrorAction SilentlyContinue).ReceivedBytes",
            ).redirectErrorStream(true).start()
            val out = p.inputStream.bufferedReader().readText()
            p.waitFor()
            out.lineSequence().map { it.trim().toLongOrNull() }.firstOrNull { it != null } ?: 0L
        } catch (_: Exception) {
            0L
        }
    }

    /** Имя службы туннеля для установленного инструмента (WireGuard / AmneziaWG). */
    private fun serviceNames(name: String): List<String> {
        val first = if (findTool()?.kind == "amneziawg") "AmneziaWGTunnel\$$name" else "WireGuardTunnel\$$name"
        val second = if (first.startsWith("Amnezia")) "WireGuardTunnel\$$name" else "AmneziaWGTunnel\$$name"
        return listOf(first, second, name)
    }

    /**
     * Есть ли служба туннеля вообще — в любом состоянии, включая переходные
     * (запускается / останавливается / помечена к удалению). По ней решаем, нужно ли
     * снимать старый туннель перед установкой: status() переходные состояния не различает
     * и отвечает "unknown", из-за чего в 2.3.6 снятие пропускалось и установка падала
     * с «Tunnel already installed and running».
     */
    fun exists(name: String = TUNNEL_NAME): Boolean {
        val names = serviceNames(name)
        if (Win32.hasServiceApi) return names.any { Win32.serviceState(it) != null }
        for (svc in names) {
            try {
                val p = ProcessBuilder("sc.exe", "query", svc).redirectErrorStream(true).start()
                p.inputStream.bufferedReader().readText()
                p.waitFor()
                if (p.exitValue() == 0) return true
            } catch (_: Exception) {
            }
        }
        return false
    }

    /** Best-effort status: "up", "down" or "unknown". */
    fun status(name: String = TUNNEL_NAME): String {
        val names = serviceNames(name)
        // На Windows состояние службы спрашиваем у диспетчера служб (JNA) — без sc.exe.
        if (Win32.hasServiceApi) {
            for (svc in names) {
                when (Win32.serviceState(svc)) {
                    Win32.SERVICE_RUNNING -> return "up"
                    Win32.SERVICE_STOPPED -> return "down"
                }
            }
            return "unknown"
        }
        for (svc in names) {
            try {
                val p = ProcessBuilder("sc.exe", "query", svc).redirectErrorStream(true).start()
                val out = p.inputStream.bufferedReader().readText().lowercase()
                p.waitFor()
                if (out.contains("running")) return "up"
                if (out.contains("stopped")) return "down"
            } catch (_: Exception) {
            }
        }
        return "unknown"
    }
}
