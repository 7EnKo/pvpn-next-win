package ru.protonmod.next.desktop.data.local

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import ru.protonmod.next.desktop.domain.model.Server
import ru.protonmod.next.desktop.domain.model.Session
import ru.protonmod.next.desktop.domain.model.Settings
import ru.protonmod.next.desktop.domain.repository.SessionRepository
import ru.protonmod.next.desktop.domain.repository.SettingsRepository
import java.io.File

private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true; prettyPrint = true }

/** settings.json */
class JsonSettingsRepository(private val file: File) : SettingsRepository {
    override fun load(): Settings =
        runCatching { json.decodeFromString(Settings.serializer(), file.readText()) }.getOrElse { Settings() }

    override fun save(settings: Settings) {
        runCatching {
            file.parentFile?.mkdirs()
            file.writeText(json.encodeToString(Settings.serializer(), settings))
        }
    }
}

/** session.json */
class JsonSessionRepository(private val file: File) : SessionRepository {
    override fun load(): Session =
        runCatching { json.decodeFromString(Session.serializer(), file.readText()) }.getOrElse { Session() }

    override fun save(session: Session) {
        runCatching {
            file.parentFile?.mkdirs()
            file.writeText(json.encodeToString(Session.serializer(), session))
        }
    }
}

/** servers.json — кэш ответа API. */
class JsonServerCache(private val file: File) {
    // Разобранный список держим в памяти: за одно подключение его читали несколько раз
    // (выбор сервера, повторные попытки), а это чтение файла и разбор JSON.
    @Volatile private var memo: List<Server>? = null

    @Synchronized
    fun saveRaw(array: JsonArray) {
        runCatching {
            file.parentFile?.mkdirs()
            file.writeText(array.toString())
        }
        memo = null
    }

    /** Запомнить уже разобранный список (после fetch, чтобы не разбирать файл заново). */
    fun remember(list: List<Server>) {
        memo = list
    }

    @Synchronized
    fun load(): List<Server> {
        memo?.let { return it }
        if (!file.isFile) return emptyList()
        val list = runCatching {
            (json.parseToJsonElement(file.readText()) as JsonArray)
                .mapNotNull { it as? JsonObject }
                .map { Server.fromJson(it) }
        }.getOrElse { emptyList() }
        memo = list
        return list
    }
}
