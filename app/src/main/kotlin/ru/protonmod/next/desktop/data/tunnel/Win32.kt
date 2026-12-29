package ru.protonmod.next.desktop.data.tunnel

import com.sun.jna.Library
import com.sun.jna.Native
import com.sun.jna.Pointer
import com.sun.jna.Structure
import com.sun.jna.WString
import com.sun.jna.ptr.PointerByReference

/**
 * Прямые вызовы Windows API через JNA — без запуска внешних процессов.
 *
 * Раньше состояние туннеля узнавали, каждый раз стартуя sc.exe (опрос статуса службы
 * каждые полсекунды) и PowerShell (ожидание рукопожатия). Запуск процесса на Windows —
 * это работа антивируса и десятки миллисекунд процессорного времени, а холодный старт
 * PowerShell занимает до пары секунд. Всё это время окно приложения не успевает
 * обрабатывать системные сообщения: анимация дёргается, а курсор над окном мигает
 * «колесом загрузки».
 *
 * Те же данные берутся напрямую из системы:
 *  - состояние службы — у диспетчера служб (advapi32!QueryServiceStatus);
 *  - состояние адаптера и число принятых байт — из таблицы интерфейсов
 *    (iphlpapi!GetIfTable2).
 */
internal object Win32 {

    const val SERVICE_STOPPED = 1
    const val SERVICE_RUNNING = 4

    /** Размер MIB_IF_ROW2 в Windows x64. */
    const val IF_ROW2_SIZE = 1352

    /** MIB_IF_TABLE2 — это ULONG NumEntries, а сама таблица начинается с выравнивания на 8 байт. */
    const val IF_TABLE_HEADER_SIZE = 8

    private const val SC_MANAGER_CONNECT = 0x0001
    private const val SERVICE_QUERY_STATUS = 0x0004
    private const val IF_OPER_STATUS_UP = 1

    // ---------- Диспетчер служб (advapi32) ----------

    interface Advapi32 : Library {
        fun OpenSCManagerW(machine: WString?, database: WString?, access: Int): Pointer?
        fun OpenServiceW(scm: Pointer?, name: WString, access: Int): Pointer?
        fun QueryServiceStatus(service: Pointer?, status: ServiceStatus): Boolean
        fun CloseServiceHandle(handle: Pointer?): Boolean
    }

    @Structure.FieldOrder(
        "serviceType", "currentState", "controlsAccepted", "win32ExitCode",
        "serviceSpecificExitCode", "checkPoint", "waitHint",
    )
    class ServiceStatus : Structure() {
        @JvmField var serviceType: Int = 0
        @JvmField var currentState: Int = 0
        @JvmField var controlsAccepted: Int = 0
        @JvmField var win32ExitCode: Int = 0
        @JvmField var serviceSpecificExitCode: Int = 0
        @JvmField var checkPoint: Int = 0
        @JvmField var waitHint: Int = 0
    }

    private val advapi: Advapi32? by lazy {
        runCatching { Native.load("advapi32", Advapi32::class.java) }.getOrNull()
    }

    /** API диспетчера служб доступно (только Windows). */
    val hasServiceApi: Boolean get() = advapi != null

    /**
     * Состояние службы по данным диспетчера служб:
     * [SERVICE_RUNNING], [SERVICE_STOPPED] или null — службы нет / API недоступно.
     */
    fun serviceState(name: String): Int? {
        val api = advapi ?: return null
        val scm = api.OpenSCManagerW(null, null, SC_MANAGER_CONNECT) ?: return null
        try {
            // Для чтения состояния службы права администратора не нужны.
            val svc = api.OpenServiceW(scm, WString(name), SERVICE_QUERY_STATUS) ?: return null
            try {
                val status = ServiceStatus()
                return if (api.QueryServiceStatus(svc, status)) status.currentState else null
            } finally {
                api.CloseServiceHandle(svc)
            }
        } finally {
            api.CloseServiceHandle(scm)
        }
    }

    // ---------- Таблица интерфейсов (iphlpapi) ----------

    interface Iphlpapi : Library {
        fun GetIfTable2(table: PointerByReference): Int
        fun FreeMibTable(table: Pointer)
    }

    /**
     * MIB_IF_ROW2 из netioapi.h. Поля перечислены в том же порядке, что и в C.
     * Широкие строки (WCHAR[]) храним как short[]: тогда размер не зависит от того,
     * как JNA трактует char на конкретной платформе.
     */
    @Structure.FieldOrder(
        "interfaceLuid", "interfaceIndex", "interfaceGuid", "alias", "description",
        "physicalAddressLength", "physicalAddress", "permanentPhysicalAddress",
        "mtu", "type", "tunnelType", "mediaType", "physicalMediumType",
        "accessType", "directionType", "interfaceAndOperStatusFlags",
        "operStatus", "adminStatus", "mediaConnectState", "networkGuid",
        "connectionType", "transmitLinkSpeed", "receiveLinkSpeed", "inOctets",
        "inUcastPkts", "inNUcastPkts", "inDiscards", "inErrors", "inUnknownProtos",
        "inUcastOctets", "inMulticastOctets", "inBroadcastOctets", "outOctets",
        "outUcastPkts", "outNUcastPkts", "outDiscards", "outErrors",
        "outUcastOctets", "outMulticastOctets", "outBroadcastOctets", "outQLen",
    )
    class MibIfRow2(pointer: Pointer? = null) : Structure() {
        init {
            // Строка таблицы лежит в памяти, выделенной iphlpapi: читаем прямо оттуда.
            if (pointer != null) useMemory(pointer)
        }

        @JvmField var interfaceLuid: Long = 0
        @JvmField var interfaceIndex: Int = 0
        @JvmField var interfaceGuid: ByteArray = ByteArray(16)
        @JvmField var alias: ShortArray = ShortArray(257)
        @JvmField var description: ShortArray = ShortArray(257)
        @JvmField var physicalAddressLength: Int = 0
        @JvmField var physicalAddress: ByteArray = ByteArray(32)
        @JvmField var permanentPhysicalAddress: ByteArray = ByteArray(32)
        @JvmField var mtu: Int = 0
        @JvmField var type: Int = 0
        @JvmField var tunnelType: Int = 0
        @JvmField var mediaType: Int = 0
        @JvmField var physicalMediumType: Int = 0
        @JvmField var accessType: Int = 0
        @JvmField var directionType: Int = 0
        @JvmField var interfaceAndOperStatusFlags: Byte = 0
        @JvmField var operStatus: Int = 0
        @JvmField var adminStatus: Int = 0
        @JvmField var mediaConnectState: Int = 0
        @JvmField var networkGuid: ByteArray = ByteArray(16)
        @JvmField var connectionType: Int = 0
        @JvmField var transmitLinkSpeed: Long = 0
        @JvmField var receiveLinkSpeed: Long = 0
        @JvmField var inOctets: Long = 0
        @JvmField var inUcastPkts: Long = 0
        @JvmField var inNUcastPkts: Long = 0
        @JvmField var inDiscards: Long = 0
        @JvmField var inErrors: Long = 0
        @JvmField var inUnknownProtos: Long = 0
        @JvmField var inUcastOctets: Long = 0
        @JvmField var inMulticastOctets: Long = 0
        @JvmField var inBroadcastOctets: Long = 0
        @JvmField var outOctets: Long = 0
        @JvmField var outUcastPkts: Long = 0
        @JvmField var outNUcastPkts: Long = 0
        @JvmField var outDiscards: Long = 0
        @JvmField var outErrors: Long = 0
        @JvmField var outUcastOctets: Long = 0
        @JvmField var outMulticastOctets: Long = 0
        @JvmField var outBroadcastOctets: Long = 0
        @JvmField var outQLen: Long = 0
    }

    private val rowSize: Int by lazy { runCatching { MibIfRow2().size() }.getOrDefault(0) }

    private val iphlp: Iphlpapi? by lazy {
        runCatching { Native.load("iphlpapi", Iphlpapi::class.java) }.getOrNull()
    }

    /** API таблицы интерфейсов доступно и раскладка строки совпала с Windows. */
    val hasInterfaceApi: Boolean get() = iphlp != null && rowSize == IF_ROW2_SIZE

    /** Строка таблицы интерфейсов в том виде, в каком она нужна приложению. */
    data class Iface(val alias: String, val up: Boolean, val inOctets: Long)

    /** Снимок таблицы интерфейсов; null — API недоступно или раскладка не совпала. */
    fun interfaces(): List<Iface>? {
        val api = iphlp ?: return null
        if (rowSize != IF_ROW2_SIZE) return null
        val ref = PointerByReference()
        if (api.GetIfTable2(ref) != 0) return null
        val table = ref.value ?: return null
        try {
            val count = table.getInt(0)
            if (count <= 0 || count > 4096) return null
            val list = ArrayList<Iface>(count)
            for (i in 0 until count) {
                val row = MibIfRow2(table.share(IF_TABLE_HEADER_SIZE + i.toLong() * IF_ROW2_SIZE))
                row.read()
                list += Iface(
                    alias = wideString(row.alias),
                    up = row.operStatus == IF_OPER_STATUS_UP,
                    inOctets = row.inOctets,
                )
            }
            return list
        } finally {
            api.FreeMibTable(table)
        }
    }

    /** Широкая строка из WCHAR[] (как в C: до первого нуля). */
    fun wideString(chars: ShortArray): String {
        val sb = StringBuilder(chars.size)
        for (c in chars) {
            val code = c.toInt() and 0xFFFF
            if (code == 0) break
            sb.append(code.toChar())
        }
        return sb.toString()
    }
}
