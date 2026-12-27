package ru.protonmod.next.desktop.data.local

import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings
import java.nio.file.Files
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class StoresTest {
    @Test
    fun `settings round trip keeps fields`() {
        val dir = Files.createTempDirectory("pvpn-test").toFile()
        val repo = JsonSettingsRepository(java.io.File(dir, "settings.json"))
        assertEquals(Settings(), repo.load())
        val custom = Settings(lastServer = "NL-FREE#1", recentServers = listOf("NL-FREE#1", "US-FREE#74"), ruDirect = true, sshPorts = listOf(22))
        repo.save(custom)
        assertEquals(custom, repo.load())
        dir.deleteRecursively()
    }

    @Test
    fun `session round trip keeps certificate data`() {
        val dir = Files.createTempDirectory("pvpn-test").toFile()
        val repo = JsonSessionRepository(java.io.File(dir, "session.json"))
        assertFalse(repo.load().loggedIn)
        val s = Session(accessToken = "t", sessionId = "s", wgPrivateKey = "P", vpnIpv4 = "10.2.0.2", certExpiresAt = 123L)
        repo.save(s)
        val back = repo.load()
        assertEquals(s, back)
        assertTrue(back.loggedIn)
        dir.deleteRecursively()
    }
}
