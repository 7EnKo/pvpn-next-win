package ru.protonmod.next.desktop.core

import java.io.File
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.URL

/** IPv4 helpers for split tunnelling (complement of 0.0.0.0/0). */
object NetUtil {
    val LAN_V4 = listOf(
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
        "127.0.0.0/8", "100.64.0.0/10", "224.0.0.0/4", "255.255.255.255/32",
    )

    const val RU_LIST_URL =
        "https://raw.githubusercontent.com/ipverse/rir-ip/master/country/ru/ipv4-aggregated.txt"

    private data class Range(val start: Long, val end: Long)

    private val ipv4 = Regex("^\\d{1,3}(\\.\\d{1,3}){3}$")

    fun normalizeCidr(text: String): String? {
        var t = text.trim()
        if (t.isEmpty()) return null
        if (ipv4.matches(t)) t += "/32"
        val parts = t.split("/")
        if (parts.size != 2) return null
        val octets = parts[0].split(".")
        if (octets.size != 4) return null
        var v = 0L
        for (o in octets) {
            val n = o.toIntOrNull() ?: return null
            if (n !in 0..255) return null
            v = (v shl 8) or n.toLong()
        }
        val prefix = parts[1].toIntOrNull() ?: return null
        if (prefix !in 0..32) return null
        val mask = if (prefix == 0) 0L else (0xFFFFFFFFL shl (32 - prefix)) and 0xFFFFFFFFL
        return "${ipToString(v and mask)}/$prefix"
    }

    fun isIpv4Cidr(text: String): Boolean = normalizeCidr(text) != null

    private fun ipToString(v: Long): String =
        "${(v shr 24) and 0xFF}.${(v shr 16) and 0xFF}.${(v shr 8) and 0xFF}.${v and 0xFF}"

    private fun toRange(cidr: String): Range? {
        val n = normalizeCidr(cidr) ?: return null
        val parts = n.split("/")
        val octets = parts[0].split(".")
        var v = 0L
        for (o in octets) v = (v shl 8) or o.toLong()
        val prefix = parts[1].toInt()
        return Range(v, v + (1L shl (32 - prefix)) - 1)
    }

    private fun rangeToCidrs(start: Long, end: Long): List<String> {
        val out = ArrayList<String>()
        var cur = start
        while (cur <= end) {
            var bits = 0
            while (bits < 32) {
                val size = 1L shl (bits + 1)
                if (cur % size != 0L || cur + size - 1 > end) break
                bits++
            }
            out += "${ipToString(cur)}/${32 - bits}"
            cur += (1L shl bits)
        }
        return out
    }

    /** Prefixes covering 0.0.0.0/0 minus `excluded` (collapsed, minimal). */
    fun complementOfDefault(excluded: List<String>): List<String> {
        val ranges = excluded.mapNotNull { toRange(it) }.sortedBy { it.start }
        if (ranges.isEmpty()) return listOf("0.0.0.0/0")
        val merged = ArrayList<Range>()
        for (r in ranges) {
            if (merged.isNotEmpty() && r.start <= merged.last().end + 1) {
                val last = merged.removeAt(merged.size - 1)
                merged += Range(last.start, maxOf(last.end, r.end))
            } else {
                merged += r
            }
        }
        val out = ArrayList<String>()
        var cur = 0L
        val lastAddr = 0xFFFFFFFFL
        for (r in merged) {
            if (r.start > cur) out += rangeToCidrs(cur, r.start - 1)
            cur = r.end + 1
        }
        if (cur <= lastAddr) out += rangeToCidrs(cur, lastAddr)
        return out
    }

    /** Remote IPv4 of established TCP sessions whose local port is in `ports`. */
    fun establishedPeers(ports: Set<Int>): List<String> {
        val peers = sortedSetOf<String>()
        try {
            val p = ProcessBuilder("netstat", "-no", "-p", "tcp").redirectErrorStream(true).start()
            val text = p.inputStream.bufferedReader().readText()
            p.waitFor()
            for (line in text.lines()) {
                val parts = line.trim().split(Regex("\\s+"))
                if (parts.size >= 4 && parts[0].equals("TCP", true) && parts[3].equals("ESTABLISHED", true)) {
                    val local = parts[1]
                    val foreign = parts[2]
                    val lport = local.substringAfterLast(":", "").toIntOrNull() ?: continue
                    if (lport in ports) {
                        val host = foreign.substringBeforeLast(":")
                        if (ipv4.matches(host)) peers += "$host/32"
                    }
                }
            }
        } catch (_: Exception) {
        }
        return peers.toList()
    }

    fun resolveIpv4(domain: String): List<String> {
        val out = sortedSetOf<String>()
        try {
            InetAddress.getAllByName(domain.trim()).forEach { addr ->
                val host = addr.hostAddress ?: return@forEach
                if (ipv4.matches(host)) out += "$host/32"
            }
        } catch (_: Exception) {
        }
        return out.toList()
    }

    /** Russian IPv4 prefixes: cached file if present, otherwise download once. */
    fun loadRuCidrs(cachePath: File, download: Boolean = true, timeoutMs: Int = 25000): List<String> {
        fun read(): List<String> {
            if (!cachePath.isFile) return emptyList()
            return cachePath.readLines().mapNotNull { line ->
                val t = line.trim()
                if (t.isEmpty() || t.startsWith("#")) null else normalizeCidr(t)
            }
        }
        val cached = read()
        if (cached.isNotEmpty() || !download) return cached
        return try {
            val conn = URL(RU_LIST_URL).openConnection() as HttpURLConnection
            conn.connectTimeout = timeoutMs
            conn.readTimeout = timeoutMs
            conn.setRequestProperty("User-Agent", "pvpn-next-win/" + AppVersion.VERSION)
            val data = conn.inputStream.bufferedReader().readText()
            cachePath.parentFile?.mkdirs()
            cachePath.writeText(data)
            read()
        } catch (_: Exception) {
            emptyList()
        }
    }
}

object AppVersion {
    const val VERSION = "2.0.0"
    const val REPO = "7EnKo/pvpn-next-win"
    const val REPO_URL = "https://github.com/$REPO"
}
