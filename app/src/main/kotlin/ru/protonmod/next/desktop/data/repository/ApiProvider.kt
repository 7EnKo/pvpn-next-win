package ru.protonmod.next.desktop.data.repository

import ru.protonmod.next.desktop.data.remote.ApiTransport
import ru.protonmod.next.desktop.data.remote.ProtonApi
import ru.protonmod.next.desktop.data.remote.TransportConfig
import ru.protonmod.next.desktop.domain.repository.SettingsRepository

/** Создаёт API-клиент под текущие настройки (прокси/стратегия). */
class ProtonApiProvider(private val settings: SettingsRepository) {
    fun create(): ProtonApi = ProtonApi(
        ApiTransport(
            TransportConfig(
                strategy = settings.load().strategy,
                proxyType = settings.load().proxyType,
                proxyHost = settings.load().proxyHost,
                proxyPort = settings.load().proxyPort,
                proxyUsername = settings.load().proxyUsername,
                proxyPassword = settings.load().proxyPassword,
                customBase = settings.load().customBase,
                spoofCountry = settings.load().spoofCountry,
            ),
        ),
    )
}
