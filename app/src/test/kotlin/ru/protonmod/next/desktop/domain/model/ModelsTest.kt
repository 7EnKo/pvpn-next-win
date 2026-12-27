package ru.protonmod.next.desktop.domain.model

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ModelsTest {
    private val sample = """
    {
      "ID": "srv-1", "Name": "NL-FREE#1", "ExitCountry": "nl", "Tier": 0, "Load": 42,
      "Servers": [
        {"Domain": "node-nl-1.protonvpn.net", "ExitIP": "1.2.3.4", "X25519PublicKey": "KEY1=", "Status": 1, "ServicesDown": 0},
        {"Domain": "node-nl-2.protonvpn.net", "ExitIP": "5.6.7.8", "X25519PublicKey": "KEY2=", "Status": 0, "ServicesDown": 32}
      ]
    }
    """.trimIndent()

    @Test
    fun `fromJson parses fields and health`() {
        val s = Server.fromJson(Json.parseToJsonElement(sample).jsonObject)
        assertEquals("srv-1", s.id)
        assertEquals("NL-FREE#1", s.name)
        assertEquals("NL", s.country)
        assertEquals(0, s.tier)
        assertEquals(42, s.load)
        assertTrue(s.free)
        assertEquals(2, s.physical.size)
        assertTrue(s.physical[0].healthy)
        assertFalse(s.physical[1].healthy)
        assertEquals("1.2.3.4", s.physical[0].endpoint)
        assertEquals(listOf("1.2.3.4"), s.usablePhysical.map { it.exitIp })
    }

    @Test
    fun `paid server is not free`() {
        val paid = Server.fromJson(Json.parseToJsonElement("""{"ID":"p","Name":"DE#1","ExitCountry":"de","Tier":2,"Load":1,"Servers":[]}""").jsonObject)
        assertFalse(paid.free)
        assertTrue(paid.usablePhysical.isEmpty())
    }

    @Test
    fun `physical defaults are healthy and endpoint falls back to domain`() {
        val p = PhysicalServer("k", "", "node.example")
        assertTrue(p.healthy)
        assertEquals("node.example", p.endpoint)
        val down = PhysicalServer("k", "1.1.1.1", "d", status = 1, servicesDown = 35)
        assertFalse(down.usable)
    }
}
