package ru.protonmod.next.desktop.di

import ru.protonmod.next.desktop.data.local.JsonServerCache
import ru.protonmod.next.desktop.data.local.JsonSessionRepository
import ru.protonmod.next.desktop.data.local.JsonSettingsRepository
import ru.protonmod.next.desktop.data.repository.ProtonApiProvider
import ru.protonmod.next.desktop.data.repository.ProtonAuthRepositoryImpl
import ru.protonmod.next.desktop.data.repository.ProtonServerRepositoryImpl
import ru.protonmod.next.desktop.data.repository.SplitTunnelRepositoryImpl
import ru.protonmod.next.desktop.data.repository.WireGuardTunnelRepositoryImpl
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.repository.AuthRepository
import ru.protonmod.next.desktop.domain.repository.ServerRepository
import ru.protonmod.next.desktop.domain.repository.SessionRepository
import ru.protonmod.next.desktop.domain.repository.SettingsRepository
import ru.protonmod.next.desktop.domain.repository.SplitTunnelRepository
import ru.protonmod.next.desktop.domain.repository.TunnelRepository
import ru.protonmod.next.desktop.domain.usecase.CheckTunnelUseCase
import ru.protonmod.next.desktop.domain.usecase.ConnectUseCase
import ru.protonmod.next.desktop.domain.usecase.DisconnectUseCase
import ru.protonmod.next.desktop.domain.usecase.EnsureCertificateUseCase
import ru.protonmod.next.desktop.domain.usecase.FetchServersUseCase
import ru.protonmod.next.desktop.domain.usecase.GuestLoginUseCase
import ru.protonmod.next.desktop.domain.usecase.LogoutUseCase
import ru.protonmod.next.desktop.domain.usecase.PickServerUseCase
import ru.protonmod.next.desktop.domain.usecase.RefreshCertificateUseCase
import ru.protonmod.next.desktop.domain.usecase.UpdateSettingsUseCase
import java.io.File

/** Точка сборки зависимостей: data → domain → presentation. */
class AppContainer(val dataDir: File = defaultDataDir()) {
    init {
        dataDir.mkdirs()
    }

    // --- repositories (data) ---
    val settingsRepository: SettingsRepository = JsonSettingsRepository(File(dataDir, "settings.json"))
    val sessionRepository: SessionRepository = JsonSessionRepository(File(dataDir, "session.json"))
    private val apiProvider = ProtonApiProvider(settingsRepository)
    private val authRepository: AuthRepository = ProtonAuthRepositoryImpl(apiProvider)
    private val serverRepository: ServerRepository = ProtonServerRepositoryImpl(apiProvider, JsonServerCache(File(dataDir, "servers.json")))
    private val tunnelRepository: TunnelRepository = WireGuardTunnelRepositoryImpl(File(dataDir, "pvpn-next.conf"))
    private val splitTunnelRepository: SplitTunnelRepository = SplitTunnelRepositoryImpl(File(dataDir, "ru-ipv4.txt"))

    // --- use cases (domain) ---
    private val ensureCertificate = EnsureCertificateUseCase(authRepository, sessionRepository)
    val updateSettings = UpdateSettingsUseCase(settingsRepository)
    val guestLogin = GuestLoginUseCase(authRepository, sessionRepository, settingsRepository, ensureCertificate)
    val refreshCertificate = RefreshCertificateUseCase(settingsRepository, ensureCertificate)
    val fetchServers = FetchServersUseCase(serverRepository)
    val connect = ConnectUseCase(serverRepository, tunnelRepository, splitTunnelRepository, settingsRepository, sessionRepository, ensureCertificate)
    val disconnect = DisconnectUseCase(tunnelRepository)
    val logout = LogoutUseCase(authRepository, sessionRepository, tunnelRepository)
    val checkTunnel = CheckTunnelUseCase(tunnelRepository)
    val pickServer = PickServerUseCase(serverRepository)

    fun serversCached(): List<Server> = serverRepository.cached()

    companion object {
        fun defaultDataDir(): File {
            System.getenv("PVPN_NEXT_HOME")?.let { if (it.isNotBlank()) return File(it) }
            val local = System.getenv("LOCALAPPDATA")
            if (!local.isNullOrBlank()) return File(local, "PVPN-Next")
            return File(System.getProperty("user.home", "."), ".pvpn-next")
        }
    }
}
