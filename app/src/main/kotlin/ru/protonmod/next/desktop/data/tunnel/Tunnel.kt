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

    fun findTool(): Tool? {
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
        return if (code == 0) true to (out.trim().ifEmpty { "Туннель установлен." })
        else false to "Ошибка установки туннеля (код $code): ${out.trim().ifBlank { "нет прав администратора" }}. Запустите приложение от имени администратора."
    }

    fun uninstall(name: String = TUNNEL_NAME): Pair<Boolean, String> {
        val tool = findTool() ?: return false to "wireguard.exe / amneziavpn.exe не найден."
        val (code, out) = run(tool.path, listOf("/uninstalltunnelservice", name))
        if (code == 0) return true to out.trim()
        return false to "Не удалось отключить туннель (код $code): ${out.trim().ifBlank { "нет прав администратора" }}"
    }

    /** Байты, принятые из туннеля (0 = рукопожатие не состоялось). */
    fun rxBytes(name: String = TUNNEL_NAME): Long {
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

    /** Best-effort status via sc.exe: "up", "down" or "unknown". */
    fun status(name: String = TUNNEL_NAME): String {
        for (svc in listOf("WireGuardTunnel\$$name", "AmneziaWGTunnel\$$name", name)) {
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
