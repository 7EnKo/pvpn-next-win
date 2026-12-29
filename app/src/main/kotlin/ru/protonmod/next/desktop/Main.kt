package ru.protonmod.next.desktop

import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.WindowPlacement
import androidx.compose.ui.window.application
import androidx.compose.ui.window.rememberWindowState
import ru.protonmod.next.desktop.cli.Cli
import ru.protonmod.next.desktop.di.AppContainer
import ru.protonmod.next.desktop.presentation.AppState
import ru.protonmod.next.desktop.presentation.UiWatchdog
import ru.protonmod.next.desktop.presentation.ui.App
import ru.protonmod.next.desktop.presentation.ui.WindowDragController
import com.sun.jna.Library
import com.sun.jna.Native
import com.sun.jna.Pointer
import com.sun.jna.WString
import java.io.File
import javax.imageio.ImageIO

fun main(args: Array<String>) {
    if (args.isNotEmpty()) {
        Cli.run(args)
        return
    }
    // Сторож замираний UI-потока: пишет в ui.log, если окно перестало отвечать.
    UiWatchdog.start()
    application {
        val container = remember { AppContainer() }
        val scope = rememberCoroutineScope()
        val state = remember { AppState(container, scope) }
        val windowState = rememberWindowState(size = DpSize(430.dp, 840.dp))
        // Закрытие окна: если туннель поднят — сначала снимаем его. Иначе служба туннеля
        // остаётся установленной, и системный брандмауэр (BFE) держит в памяти её правила
        // фильтрации (~200–400 МБ) даже после выхода из приложения.
        val closeApp: () -> Unit = {
            val t = Thread { runCatching { if (container.checkTunnel.isUp()) container.disconnect() } }
            t.isDaemon = true
            t.start()
            runCatching { t.join(8000) }
            exitApplication()
        }
        Window(
            onCloseRequest = closeApp,
            title = "PVPN-Next",
            state = windowState,
            undecorated = true,
            resizable = false,
            icon = painterResource("icon.png"),
        ) {
            // Иконка окна и панели задач: у окна без системной рамки AWT не ставит WM_SETICON,
            // поэтому задаём иконку напрямую через Win32 (иначе в панели задач значок Java).
            LaunchedEffect(Unit) {
                val log = StringBuilder()
                runCatching {
                    val candidates = listOfNotNull(
                        System.getProperty("jpackage.app-path")?.let { File(File(it).parentFile, "app/pvpn-next.ico") },
                        System.getProperty("jpackage.app-path")?.let { File(File(it).parentFile, "pvpn-next.ico") },
                        runCatching {
                            val jar = File(object {}.javaClass.protectionDomain.codeSource.location.toURI())
                            File(jar.parentFile, "pvpn-next.ico")
                        }.getOrNull(),
                    )
                    log.append("appPath=").append(System.getProperty("jpackage.app-path")).append("\n")
                    log.append("candidates=").append(candidates.joinToString { it.absolutePath + ":" + it.isFile }).append("\n")
                    val ico = candidates.firstOrNull { it.isFile }
                    kotlinx.coroutines.delay(1200)
                    if (ico != null) {
                        val api = Native.load("user32", Win32Icon::class.java)
                        val hwnd = api.FindWindowW(null, WString("PVPN-Next"))
                        val big = api.LoadImageW(null, WString(ico.absolutePath), 1, 32, 32, 0x0010)
                        val small = api.LoadImageW(null, WString(ico.absolutePath), 1, 16, 16, 0x0010)
                        log.append("hwnd=").append(hwnd).append(" big=").append(big).append(" small=").append(small).append("\n")
                        if (big != null) api.SendMessageW(hwnd, 0x0080, 1, big)
                        if (small != null) api.SendMessageW(hwnd, 0x0080, 0, small)
                        // Иконка класса окна: её использует панель задач, если у окна нет своей.
                        if (big != null) api.SetClassLongPtrW(hwnd, -14, big)
                        if (small != null) api.SetClassLongPtrW(hwnd, -34, small)
                        api.SetWindowPos(hwnd, null, 0, 0, 0, 0, 0x0027)
                        val back = api.SendMessageW(hwnd, 0x007F, 1, null)
                        log.append("geticon_big=").append(back).append("\n")
                    }
                    val src = ImageIO.read(object {}.javaClass.getResourceAsStream("/icon.png"))
                    val icons = listOf(16, 24, 32, 48, 64, 128, 256).map { size ->
                        java.awt.image.BufferedImage(size, size, java.awt.image.BufferedImage.TYPE_INT_ARGB).also { out ->
                            val g = out.createGraphics()
                            g.drawImage(src, 0, 0, size, size, null)
                            g.dispose()
                        }
                    }
                    window.iconImages = icons
                    window.iconImage = icons[2]
                    window.repaint()
                    log.append("awt icon set\n")
                }.onFailure { log.append("err=").append(it.toString()).append("\n") }
                // Диагностика для жалоб на плавность: какой рендерер и режим vsync выбрала Skiko.
                runCatching {
                    log.append("renderApi=").append(org.jetbrains.skiko.SkikoProperties.renderApi).append("\n")
                    log.append("vsync=").append(org.jetbrains.skiko.SkikoProperties.vsyncEnabled)
                        .append(" waitVsyncWin=")
                        .append(org.jetbrains.skiko.SkikoProperties.windowsWaitForVsyncOnRedrawImmediately)
                        .append("\n")
                }
                runCatching {
                    File(File(System.getenv("LOCALAPPDATA") ?: ".", "PVPN-Next"), "icon.log").writeText(log.toString())
                }
            }
            val windowDrag = remember { WindowDragController(window) }
            App(
                state = state,
                onMinimize = { windowState.isMinimized = true },
                onMaximize = {
                    windowState.placement =
                        if (windowState.placement == WindowPlacement.Maximized) WindowPlacement.Floating
                        else WindowPlacement.Maximized
                },
                onClose = closeApp,
                onDragStart = {
                    // Развёрнутое окно не тащим: позиция всё равно управляется состоянием окна.
                    if (windowState.placement != WindowPlacement.Maximized) windowDrag.start()
                },
                onDrag = windowDrag::drag,
                onDragEnd = windowDrag::stop,
            )
        }
    }
}

/** Минимальный доступ к user32 для установки иконки окна. */
interface Win32Icon : Library {
    fun FindWindowW(cls: WString?, title: WString): Pointer?
    fun LoadImageW(hinst: Pointer?, name: WString, type: Int, cx: Int, cy: Int, fuLoad: Int): Pointer?
    fun SendMessageW(hwnd: Pointer?, msg: Int, wParam: Long, lParam: Pointer?): Long
    fun SetClassLongPtrW(hwnd: Pointer?, index: Int, value: Pointer?): Pointer?
    fun SetWindowPos(hwnd: Pointer?, after: Pointer?, x: Int, y: Int, cx: Int, cy: Int, flags: Int): Boolean
}
