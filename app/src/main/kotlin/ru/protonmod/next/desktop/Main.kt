package ru.protonmod.next.desktop

import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import androidx.compose.ui.window.rememberWindowState
import ru.protonmod.next.desktop.cli.Cli
import ru.protonmod.next.desktop.di.AppContainer
import ru.protonmod.next.desktop.presentation.AppState
import ru.protonmod.next.desktop.presentation.ui.App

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
        ) {
            App(state)
        }
    }
}
