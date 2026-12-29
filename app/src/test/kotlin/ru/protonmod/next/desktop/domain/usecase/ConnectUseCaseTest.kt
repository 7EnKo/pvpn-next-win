package ru.protonmod.next.desktop.domain.usecase

import ru.protonmod.next.desktop.domain.model.PhysicalServer
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ConnectUseCaseTest {
    private fun build(
        servers: List<ru.protonmod.next.desktop.domain.model.Server>,
        tunnel: FakeTunnelRepo,
        settings: FakeSettingsRepo = FakeSettingsRepo(),
    ): ConnectUseCase {
        val sessions = FakeSessionRepo()
        return ConnectUseCase(
            servers = FakeServerRepo(servers),
            tunnel = tunnel,
            split = FakeSplitRepo(),
            settings = settings,
            sessions = sessions,
            ensureCertificate = EnsureCertificateUseCase(FakeAuthRepo(), sessions),
            attempts = 3,
            handshakeTimeoutMs = 30,
            pollMs = 5,
        )
    }

    @Test
    fun `paid server is rejected without touching tunnel`() {
        val tunnel = FakeTunnelRepo(rx = 100)
        val res = build(listOf(server("DE-PAID", "DE", tier = 2)), tunnel)(loggedSession(), "DE-PAID")
        assertFalse(res.ok)
        assertTrue(res.message.contains("PRO"))
        assertEquals(0, tunnel.installs)
    }

    @Test
    fun `server without healthy nodes is rejected`() {
        val bad = server("JP-FREE#1", "JP", nodes = listOf(PhysicalServer("K", "1.1.1.1", "d", status = 0, servicesDown = 35)))
        val tunnel = FakeTunnelRepo(rx = 100)
        val res = build(listOf(bad), tunnel)(loggedSession(), "JP-FREE#1")
        assertFalse(res.ok)
        assertTrue(res.message.contains("физических узлов"))
        assertEquals(0, tunnel.installs)
    }

    @Test
    fun `successful handshake saves last server and recent list`() {
        val settings = FakeSettingsRepo()
        val tunnel = FakeTunnelRepo(rx = 4096)
        val res = build(listOf(server("NL-FREE#1", "NL")), tunnel, settings)(loggedSession(), "NL-FREE#1")
        assertTrue(res.ok, res.message)
        assertEquals(1, tunnel.installs)
        assertEquals("NL-FREE#1", settings.current.lastServer)
        assertEquals(listOf("NL-FREE#1"), settings.current.recentServers)
        assertTrue(tunnel.lastConf.contains("Endpoint = 1.2.3.4:51820"))
    }

    @Test
    fun `no handshake retries and fails without saving last server`() {
        val settings = FakeSettingsRepo()
        val tunnel = FakeTunnelRepo(rx = 0)
        val res = build(listOf(server("CH-FREE#12", "CH")), tunnel, settings)(loggedSession(), "CH-FREE#12")
        assertFalse(res.ok)
        assertEquals(3, tunnel.installs)
        assertTrue(res.message.contains("трафик не пошёл"))
        assertEquals("", settings.current.lastServer)
    }

    @Test
    fun `no uninstall attempt when no tunnel service exists`() {
        val tunnel = FakeTunnelRepo(rx = 4096)
        tunnel.statusQueue = ArrayDeque(listOf("unknown", "up"))
        val res = build(listOf(server("NL-FREE#1", "NL")), tunnel)(loggedSession(), "NL-FREE#1")
        assertTrue(res.ok, res.message)
        assertEquals(0, tunnel.uninstalls)
        assertEquals(1, tunnel.installs)
    }

    @Test
    fun `existing tunnel is removed before install`() {
        val tunnel = FakeTunnelRepo(rx = 4096)
        tunnel.statusQueue = ArrayDeque(listOf("up", "up"))
        val res = build(listOf(server("NL-FREE#1", "NL")), tunnel)(loggedSession(), "NL-FREE#1")
        assertTrue(res.ok, res.message)
        assertEquals(1, tunnel.uninstalls)
        assertEquals(1, tunnel.installs)
    }

    @Test
    fun `unknown server returns error`() {
        val tunnel = FakeTunnelRepo()
        val res = build(listOf(server("NL-FREE#1", "NL")), tunnel)(loggedSession(), "XX#99")
        assertFalse(res.ok)
        assertTrue(res.message.contains("не найден"))
    }

    @Test
    fun `not logged in returns error`() {
        val tunnel = FakeTunnelRepo()
        val res = build(listOf(server("NL-FREE#1", "NL")), tunnel)(ru.protonmod.next.desktop.domain.model.Session(), "NL-FREE#1")
        assertFalse(res.ok)
        assertEquals(0, tunnel.installs)
    }
}
