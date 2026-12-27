package ru.protonmod.next.desktop.presentation.ui

import java.awt.MouseInfo
import java.awt.Point
import java.awt.Window

/**
 * Перетаскивание окна без системной рамки за заголовок.
 *
 * Позиция окна считается от абсолютной позиции курсора на экране в момент нажатия.
 * Так делать обязательно: когда окно уже едет за курсором, координаты курсора
 * внутри окна почти не меняются, поэтому «прибавить смещение из события к
 * текущей позиции окна» даёт нулевые или запаздывающие приращения — окно
 * дёргается и отстаёт от курсора.
 */
class WindowDragController(private val window: Window) {
    private var pointerAtStart: Point? = null
    private var windowAtStart: Point? = null

    /** Запомнить точку захвата. Вызывается в момент нажатия кнопки мыши на заголовке. */
    fun start() {
        val pointer = pointerOnScreen() ?: return
        pointerAtStart = pointer
        windowAtStart = Point(window.location)
    }

    /** Сдвинуть окно так, чтобы точка захвата оставалась под курсором. */
    fun drag() {
        val pointerStart = pointerAtStart ?: return
        val windowStart = windowAtStart ?: return
        val pointer = pointerOnScreen() ?: return

        val x = windowStart.x + (pointer.x - pointerStart.x)
        val y = windowStart.y + (pointer.y - pointerStart.y)
        if (window.x != x || window.y != y) {
            window.setLocation(x, y)
        }
    }

    /** Завершить перетаскивание. */
    fun stop() {
        pointerAtStart = null
        windowAtStart = null
    }

    private fun pointerOnScreen(): Point? =
        MouseInfo.getPointerInfo()?.location?.let { Point(it.x, it.y) }
}
