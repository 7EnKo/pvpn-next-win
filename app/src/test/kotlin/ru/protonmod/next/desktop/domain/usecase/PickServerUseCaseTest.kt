package ru.protonmod.next.desktop.domain.usecase

import ru.protonmod.next.desktop.domain.model.PhysicalServer
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class PickServerUseCaseTest {
    @Test
    fun `quick ignores paid servers even when they are less loaded`() {
        val repo = FakeServerRepo(listOf(
            server("DE-PAID", "DE", tier = 2, load = 1),
            server("NL-FREE#2", "NL", tier = 0, load = 80),
            server("NL-FREE#1", "NL", tier = 0, load = 20),
        ))
        assertEquals("NL-FREE#1", PickServerUseCase(repo).quick())
    }

    @Test
    fun `byCountry returns null for paid-only country`() {
        val repo = FakeServerRepo(listOf(
            server("DE-PAID", "DE", tier = 2, load = 1),
            server("NL-FREE#1", "NL", tier = 0, load = 20),
        ))
        val pick = PickServerUseCase(repo)
        assertNull(pick.byCountry("DE"))
        assertEquals("NL-FREE#1", pick.byCountry("nl"))
    }

    @Test
    fun `byCountry skips free servers with no healthy nodes`() {
        val broken = server("JP-FREE#1", "JP", tier = 0, load = 1,
            nodes = listOf(PhysicalServer("K", "9.9.9.9", "d", status = 0, servicesDown = 32)))
        val good = server("JP-FREE#2", "JP", tier = 0, load = 50)
        val pick = PickServerUseCase(FakeServerRepo(listOf(broken, good)))
        assertEquals("JP-FREE#2", pick.byCountry("JP"))
    }

    @Test
    fun `quick returns null when only paid servers exist`() {
        val repo = FakeServerRepo(listOf(server("DE-PAID", "DE", tier = 2, load = 1)))
        assertNull(PickServerUseCase(repo).quick())
    }
}
