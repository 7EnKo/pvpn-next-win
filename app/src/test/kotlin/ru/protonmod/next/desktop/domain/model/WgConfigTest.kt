package ru.protonmod.next.desktop.domain.model

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class WgConfigTest {
    @Test
    fun `parseAwgString reads junk params`() {
        val p = parseAwgString("Jc=3, Jmin=1, Jmax=3, S1=10, S2=20, H1=111, H4=222, I1=<b 0x01>, I5=<c>")
        assertEquals(3, p.jc); assertEquals(1, p.jmin); assertEquals(3, p.jmax)
        assertEquals(10, p.s1); assertEquals(20, p.s2)
        assertEquals("111", p.h1); assertEquals("222", p.h4)
        assertEquals("<b 0x01>", p.i1); assertEquals("<c>", p.i5)
        assertTrue(p.enabled)
        assertEquals(2, p.toConfLines().count { it.startsWith("I") })
    }

    @Test
    fun `parseAwgString ignores garbage and empty is disabled`() {
        val p = parseAwgString("foo=bar, Jc=abc, =5, noequals")
        assertEquals(0, p.jc)
        assertFalse(p.enabled)
        assertTrue(p.toConfLines().isEmpty())
    }

    @Test
    fun `buildWireguardConf contains interface and peer`() {
        val awg = parseAwgString("Jc=3,Jmin=1,Jmax=3")
        val conf = buildWireguardConf(
            privateKeyB64 = "PRIV=",
            serverPublicKeyB64 = "PUB=",
            endpointIp = "1.2.3.4",
            localIpv4 = "10.2.0.2",
            dnsServers = listOf("1.1.1.1", "8.8.8.8"),
            allowedIps = "0.0.0.0/0, ::/0",
            awg = awg,
        )
        assertTrue(conf.contains("[Interface]"))
        assertTrue(conf.contains("PrivateKey = PRIV="))
        assertTrue(conf.contains("Address = 10.2.0.2/32"))
        assertTrue(conf.contains("DNS = 1.1.1.1, 8.8.8.8"))
        assertTrue(conf.contains("Jc = 3"))
        assertTrue(conf.contains("[Peer]"))
        assertTrue(conf.contains("PublicKey = PUB="))
        assertTrue(conf.contains("Endpoint = 1.2.3.4:51820"))
        assertTrue(conf.contains("AllowedIPs = 0.0.0.0/0, ::/0"))
        assertTrue(conf.contains("PersistentKeepalive = 25"))
    }

    @Test
    fun `buildWireguardConf uses ipv6 and default dns when given`() {
        val conf = buildWireguardConf(
            privateKeyB64 = "P", serverPublicKeyB64 = "Q", endpointIp = "d.example",
            endpointPort = 443, localIpv4 = "10.2.0.2", localIpv6 = "2a00::1",
        )
        assertTrue(conf.contains("Address = 10.2.0.2/32, 2a00::1/128"))
        assertTrue(conf.contains("DNS = 10.2.0.1"))
        assertTrue(conf.contains("Endpoint = d.example:443"))
    }
}
