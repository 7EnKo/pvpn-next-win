package ru.protonmod.next.desktop.data.tunnel

import kotlin.test.Test
import kotlin.test.assertEquals

/**
 * Раскладка MIB_IF_ROW2 должна байт в байт совпадать с Windows x64: иначе
 * iphlpapi запишет в нашу структуру больше, чем мы выделили. Проверка размеров
 * выполняется на любой системе — JNA считает структуру одинаково.
 */
class Win32LayoutTest {
    @Test
    fun `MIB_IF_ROW2 matches windows x64 size`() {
        assertEquals(1352, Win32.IF_ROW2_SIZE)
        assertEquals(Win32.IF_ROW2_SIZE, Win32.MibIfRow2().size())
    }

    @Test
    fun `service status structure is 28 bytes`() {
        assertEquals(28, Win32.ServiceStatus().size())
    }

    @Test
    fun `wide string stops at first zero`() {
        val chars = ShortArray(8)
        chars[0] = 'p'.code.toShort()
        chars[1] = 'v'.code.toShort()
        chars[2] = 0
        chars[3] = 'x'.code.toShort()
        assertEquals("pv", Win32.wideString(chars))
    }
}
