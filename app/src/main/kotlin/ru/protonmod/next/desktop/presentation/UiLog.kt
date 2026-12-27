package ru.protonmod.next.desktop.presentation

import ru.protonmod.next.desktop.di.AppContainer
import java.io.File
import java.time.LocalTime

/** Простой журнал действий интерфейса (ui.log в каталоге данных). */
object UiLog {
    private val file: File by lazy { File(AppContainer.defaultDataDir(), "ui.log") }

    fun w(msg: String) {
        runCatching { file.appendText("${LocalTime.now().withNano(0)} $msg\n") }
    }
}
