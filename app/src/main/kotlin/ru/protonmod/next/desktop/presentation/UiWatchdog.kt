package ru.protonmod.next.desktop.presentation

import java.awt.EventQueue
import java.lang.management.ManagementFactory
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

/**
 * Сторож «замираний» интерфейса (пишет в ui.log).
 *
 * Раз в 100 мс проверяет, как быстро UI-поток (AWT EDT) выполняет пустую задачу.
 * Если поток занят дольше 150 мс — это и есть замирание: в это время не рисуется
 * анимация и не обновляется курсор над окном. В журнал пишется длительность,
 * сколько из неё заняла сборка мусора, что в этот момент делало приложение и
 * верхние кадры стека UI-потока — по ним видно, кто его держал.
 */
object UiWatchdog {
    private const val PERIOD_MS = 100L
    private const val STALL_MS = 150L

    private val started = AtomicBoolean(false)

    /** Последняя строка состояния приложения — попадает в журнал вместе с замиранием. */
    @Volatile var note: String = ""

    fun start() {
        if (!started.compareAndSet(false, true)) return
        runCatching {
            UiLog.w(
                "start: cores=${Runtime.getRuntime().availableProcessors()} " +
                    "heapMaxMb=${Runtime.getRuntime().maxMemory() / 1048576} " +
                    "renderApi=${org.jetbrains.skiko.SkikoProperties.renderApi} " +
                    "vsync=${org.jetbrains.skiko.SkikoProperties.vsyncEnabled}"
            )
        }
        Thread({
            while (true) {
                val posted = System.nanoTime()
                val gcAtPost = gcTime()
                val done = CountDownLatch(1)
                val executed = AtomicLong(0)
                EventQueue.invokeLater {
                    executed.set(System.nanoTime())
                    done.countDown()
                }
                val inTime = try {
                    done.await(STALL_MS, TimeUnit.MILLISECONDS)
                } catch (_: InterruptedException) {
                    return@Thread
                }
                if (!inTime) {
                    val edt = edtStack()
                    val finished = try {
                        done.await(5, TimeUnit.SECONDS)
                    } catch (_: InterruptedException) {
                        false
                    }
                    val lagMs = (executed.get() - posted) / 1_000_000
                    UiLog.w(
                        "ui-stall ${lagMs}ms gc=${(gcTime() - gcAtPost)}ms done=$finished " +
                            "cpu=${cpuLoad()} note=\"$note\" edt=$edt"
                    )
                }
                try {
                    Thread.sleep(PERIOD_MS)
                } catch (_: InterruptedException) {
                    return@Thread
                }
            }
        }, "ui-watchdog").apply {
            isDaemon = true
            start()
        }
    }

    /** Загрузка процессора: наша (процент одного ядра) и общая по системе. */
    private fun cpuLoad(): String = runCatching {
        val os = ManagementFactory.getOperatingSystemMXBean() as com.sun.management.OperatingSystemMXBean
        val proc = (os.processCpuLoad * 100).toInt()
        val sys = (os.cpuLoad * 100).toInt()
        "proc=${proc}% sys=${sys}%"
    }.getOrDefault("n/a")

    private fun gcTime(): Long =
        runCatching { ManagementFactory.getGarbageCollectorMXBeans().sumOf { it.collectionTime } }.getOrDefault(0L)

    private fun edtStack(): String =
        runCatching {
            Thread.getAllStackTraces().entries
                .firstOrNull { it.key.name.startsWith("AWT-EventQueue") }?.value
                ?.take(8)?.joinToString(" <- ") { it.toString().substringAfterLast('.') }
                ?: ""
        }.getOrDefault("")
}
