package ru.protonmod.next.desktop

import androidx.compose.runtime.remember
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
import ru.protonmod.next.desktop.presentation.ui.App
import java.awt.Point

fun main(args: Array<String>) {
    if (args.isNotEmpty()) {
        Cli.run(args)
        return
    }
    application {
        val container = remember { AppContainer() }
        val scope = rememberCoroutineScope()
        val state = remember { AppState(container, scope) }
        val windowState = rememberWindowState(size = DpSize(430.dp, 840.dp))
        Window(
            onCloseRequest = ::exitApplication,
            title = "PVPN-Next",
            state = windowState,
            undecorated = true,
            resizable = false,
            icon = painterResource("icon.png"),
        ) {
            App(
                state = state,
                onMinimize = { windowState.isMinimized = true },
                onMaximize = {
                    windowState.placement =
                        if (windowState.placement == WindowPlacement.Maximized) WindowPlacement.Floating
                        else WindowPlacement.Maximized
                },
                onClose = ::exitApplication,
                onDrag = { dx, dy ->
                    val loc = window.location
                    window.location = Point(loc.x + dx.toInt(), loc.y + dy.toInt())
                },
            )
        }
    }
}
