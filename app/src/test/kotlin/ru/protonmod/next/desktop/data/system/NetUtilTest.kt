package ru.protonmod.next.desktop.data.system

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class NetUtilTest {
    @Test
    fun `normalizeCidr canonicalises addresses`() {
        assertEquals("1.2.3.4/32", NetUtil.normalizeCidr("1.2.3.4"))
        assertEquals("10.0.0.0/8", NetUtil.normalizeCidr("10.1.2.3/8"))
        assertEquals("192.168.1.0/24", NetUtil.normalizeCidr(" 192.168.1.77/24 "))
        assertEquals("0.0.0.0/0", NetUtil.normalizeCidr("0.0.0.0/0"))
        assertNull(NetUtil.normalizeCidr("300.1.1.1"))
        assertNull(NetUtil.normalizeCidr("1.2.3.4/33"))
        assertNull(NetUtil.normalizeCidr(""))
        assertNull(NetUtil.normalizeCidr("example.com"))
    }

    @Test
    fun `complementOfDefault with no exclusions is the whole internet`() {
        assertEquals(listOf("0.0.0.0/0"), NetUtil.complementOfDefault(emptyList()))
    }

    @Test
    fun `complementOfDefault excludes a single host`() {
        val out = NetUtil.complementOfDefault(listOf("1.2.3.4"))
        assertTrue(out.none { it == "1.2.3.4/32" })
        assertTrue(out.first().startsWith("0.0.0.0/"))
        assertTrue(out.contains("1.2.3.5/32"))
        assertTrue(out.last().endsWith("/1") || out.last().startsWith("128.0.0.0/"))
    }

    @Test
    fun `complementOfDefault merges overlapping ranges`() {
        val out = NetUtil.complementOfDefault(listOf("10.0.0.0/8", "10.1.0.0/16"))
        assertTrue(out.none { it.startsWith("10.") })
        assertTrue(out.contains("0.0.0.0/5"))
        assertTrue(out.contains("12.0.0.0/6"))
    }
}
