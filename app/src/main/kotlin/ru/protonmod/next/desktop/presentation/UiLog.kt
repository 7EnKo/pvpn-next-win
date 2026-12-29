package ru.protonmod.next.desktop.presentation

import ru.protonmod.next.desktop.di.AppContainer
import java.io.File
import java.time.LocalTime
import java.util.concurrent.ArrayBlockingQueue

/**
 * Простой журнал действий интерфейса (ui.log в каталоге данных).
 *
 * Запись идёт в отдельном потоке: раньше каждая строка дописывалась прямо в том потоке,
 * откуда её писали (в том числе из UI-потока при клике), а это лишняя работа для кадра.
 */
object UiLog {
    private val file: File by lazy { File(AppContainer.defaultDataDir(), "ui.log") }
    private val queue = ArrayBlockingQueue<String>(512)

    init {
        Thread({
            while (true) {
                val line = try {
                    queue.take()
                } catch (_: InterruptedException) {
                    break
                }
                runCatching { file.appendText(line) }
            }
        }, "ui-log").apply {
            isDaemon = true
            start()
        }
    }

    fun w(msg: String) {
        // Если журнал не успевает писаться — строку просто теряем, интерфейс важнее.
        queue.offer("${LocalTime.now().withNano(0)} $msg\n")
    }
}
