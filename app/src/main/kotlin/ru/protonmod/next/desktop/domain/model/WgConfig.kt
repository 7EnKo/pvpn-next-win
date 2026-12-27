package ru.protonmod.next.desktop.domain.model

/** AmneziaWG junk parameters (same defaults as the Android client). */
data class AwgParams(
    var jc: Int = 0, var jmin: Int = 0, var jmax: Int = 0,
    var s1: Int = 0, var s2: Int = 0, var s3: Int = 0, var s4: Int = 0,
    var h1: String = "", var h2: String = "", var h3: String = "", var h4: String = "",
    var i1: String = "", var i2: String = "", var i3: String = "", var i4: String = "", var i5: String = "",
) {
    val enabled: Boolean
        get() = jc != 0 || jmin != 0 || jmax != 0 || s1 != 0 || s2 != 0 || s3 != 0 || s4 != 0 ||
            h1.isNotEmpty() || h2.isNotEmpty() || h3.isNotEmpty() || h4.isNotEmpty() ||
            i1.isNotEmpty() || i2.isNotEmpty() || i3.isNotEmpty() || i4.isNotEmpty() || i5.isNotEmpty()

    fun toConfLines(): List<String> {
        val out = ArrayList<String>()
        if (jc != 0) out += "Jc = $jc"
        if (jmin != 0) out += "Jmin = $jmin"
        if (jmax != 0) out += "Jmax = $jmax"
        if (s1 != 0) out += "S1 = $s1"
        if (s2 != 0) out += "S2 = $s2"
        if (s3 != 0) out += "S3 = $s3"
        if (s4 != 0) out += "S4 = $s4"
        listOf("H1" to h1, "H2" to h2, "H3" to h3, "H4" to h4, "I1" to i1, "I2" to i2, "I3" to i3, "I4" to i4, "I5" to i5)
            .forEach { (k, v) -> if (v.isNotEmpty()) out += "$k = $v" }
        return out
    }
}

fun parseAwgString(text: String): AwgParams {
    val p = AwgParams()
    text.replace("\n", ",").split(",").forEach { raw ->
        val part = raw.trim()
        val idx = part.indexOf('=')
        if (idx <= 0) return@forEach
        val k = part.substring(0, idx).trim().lowercase()
        val v = part.substring(idx + 1).trim()
        when (k) {
            "jc" -> v.toIntOrNull()?.let { p.jc = it }
            "jmin" -> v.toIntOrNull()?.let { p.jmin = it }
            "jmax" -> v.toIntOrNull()?.let { p.jmax = it }
            "s1" -> v.toIntOrNull()?.let { p.s1 = it }
            "s2" -> v.toIntOrNull()?.let { p.s2 = it }
            "s3" -> v.toIntOrNull()?.let { p.s3 = it }
            "s4" -> v.toIntOrNull()?.let { p.s4 = it }
            "h1" -> p.h1 = v
            "h2" -> p.h2 = v
            "h3" -> p.h3 = v
            "h4" -> p.h4 = v
            "i1" -> p.i1 = v
            "i2" -> p.i2 = v
            "i3" -> p.i3 = v
            "i4" -> p.i4 = v
            "i5" -> p.i5 = v
        }
    }
    return p
}

fun buildWireguardConf(
    privateKeyB64: String,
    serverPublicKeyB64: String,
    endpointIp: String,
    endpointPort: Int = 51820,
    localIpv4: String = "10.2.0.2",
    localIpv6: String = "",
    dnsServers: List<String> = emptyList(),
    allowedIps: String = "0.0.0.0/0, ::/0",
    awg: AwgParams? = null,
    persistentKeepalive: Int = 25,
): String {
    var address = "$localIpv4/32"
    if (localIpv6.isNotBlank()) address += ", $localIpv6/128"
    val dns = if (dnsServers.isEmpty()) "10.2.0.1" else dnsServers.joinToString(", ")
    val lines = ArrayList<String>()
    lines += "[Interface]"
    lines += "PrivateKey = $privateKeyB64"
    lines += "Address = $address"
    lines += "DNS = $dns"
    if (awg != null && awg.enabled) lines += awg.toConfLines()
    lines += ""
    lines += "[Peer]"
    lines += "PublicKey = $serverPublicKeyB64"
    lines += "Endpoint = $endpointIp:$endpointPort"
    lines += "AllowedIPs = $allowedIps"
    lines += "PersistentKeepalive = $persistentKeepalive"
    return lines.joinToString("\n") + "\n"
}
