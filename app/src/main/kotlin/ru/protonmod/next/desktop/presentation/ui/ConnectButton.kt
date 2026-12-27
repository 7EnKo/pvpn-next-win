package ru.protonmod.next.desktop.presentation.ui

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.PowerSettingsNew
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import ru.protonmod.next.desktop.presentation.AppState

/**
 * Кнопка подключения с анимацией вокруг:
 *  - подключение (busy): расходящиеся волны, две встречные дуги, пульсирующее свечение;
 *  - VPN активен: статичное зелёное свечение и кольцо (без постоянной перерисовки);
 *  - покой: приглушённое кольцо.
 *
 * Анимация создаётся только на время подключения, а её значения читаются в фазе отрисовки,
 * поэтому в простое кадры не пересчитываются (меньше CPU и памяти).
 */
@Composable
fun ConnectButton(state: AppState) {
    val connected = state.connected
    val busy = state.busy
    val accent = if (connected) ProtonPalette.PuertoRico else ProtonPalette.CornflowerBlue
    val accent2 = if (connected) ProtonPalette.Perano else ProtonPalette.Portage

    Box(Modifier.size(280.dp), contentAlignment = Alignment.Center) {
        if (busy) BusyRing(accent, accent2) else IdleRing(connected, accent)
        Box(
            modifier = Modifier
                .size(196.dp)
                .clip(CircleShape)
                .background(
                    if (connected) Brush.radialGradient(listOf(ProtonPalette.PuertoRico, ProtonPalette.SanMarino))
                    else Brush.radialGradient(listOf(ProtonPalette.Bastille, ProtonPalette.BalticSea)),
                )
                .clickable(enabled = !busy) {
                    if (connected) state.disconnect() else state.ensureLoginThenConnect()
                },
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                Icons.Rounded.PowerSettingsNew,
                contentDescription = if (connected) "Отключить" else "Подключить",
                tint = if (connected) Color.White else ProtonPalette.CadetBlue,
                modifier = Modifier.size(86.dp),
            )
        }
    }
}

@Composable
private fun IdleRing(connected: Boolean, accent: Color) {
    val density = LocalDensity.current
    val px = with(density) { 280.dp.toPx() }
    val c = Offset(px / 2f, px / 2f)
    val glow = remember(px, accent) {
        Brush.radialGradient(
            colors = listOf(accent.copy(alpha = 0.30f), Color.Transparent),
            center = c,
            radius = px * 0.42f,
        )
    }
    Canvas(Modifier.fillMaxSize()) {
        val r = size.minDimension / 2f
        val base = r * 0.80f
        drawCircle(brush = glow, radius = base * 1.05f, center = center, alpha = if (connected) 1f else 0.35f)
        drawCircle(
            color = if (connected) ProtonPalette.PuertoRico.copy(alpha = 0.55f) else ProtonPalette.Bastille,
            radius = base,
            center = center,
            style = Stroke(width = 3.dp.toPx()),
        )
    }
}

@Composable
private fun BusyRing(accent: Color, accent2: Color) {
    val density = LocalDensity.current
    val px = with(density) { 280.dp.toPx() }
    val c = Offset(px / 2f, px / 2f)
    val sweepMain = remember(px, accent, accent2) {
        Brush.sweepGradient(listOf(Color.Transparent, accent, accent2, Color.Transparent), c)
    }
    val sweepSecond = remember(px, accent2) {
        Brush.sweepGradient(listOf(Color.Transparent, accent2.copy(alpha = 0.85f), Color.Transparent), c)
    }
    val glow = remember(px, accent) {
        Brush.radialGradient(
            colors = listOf(accent.copy(alpha = 0.45f), Color.Transparent),
            center = c,
            radius = px * 0.42f,
        )
    }

    val transition = rememberInfiniteTransition(label = "connect")
    val spin = transition.animateFloat(
        0f, 360f,
        infiniteRepeatable(tween(1500, easing = LinearEasing), RepeatMode.Restart),
        label = "spin",
    )
    val spinReverse = transition.animateFloat(
        360f, 0f,
        infiniteRepeatable(tween(2600, easing = LinearEasing), RepeatMode.Restart),
        label = "spinReverse",
    )
    val wave = transition.animateFloat(
        0f, 1f,
        infiniteRepeatable(tween(1700, easing = LinearEasing), RepeatMode.Restart),
        label = "wave",
    )
    val breath = transition.animateFloat(
        0.35f, 1f,
        infiniteRepeatable(tween(900, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "breath",
    )

    Canvas(Modifier.fillMaxSize()) {
        val r = size.minDimension / 2f
        val base = r * 0.80f
        val w = wave.value
        val s = spin.value
        val sr = spinReverse.value
        val b = breath.value

        for (k in 0..2) {
            val t = (w + k / 3f) % 1f
            drawCircle(
                color = accent.copy(alpha = (1f - t) * 0.45f),
                radius = base * (0.80f + 0.55f * t),
                center = center,
                style = Stroke(width = 2.5.dp.toPx()),
            )
        }
        drawCircle(brush = glow, radius = base * 1.05f, center = center, alpha = b)
        drawCircle(
            color = ProtonPalette.Bastille,
            radius = base,
            center = center,
            style = Stroke(width = 3.dp.toPx()),
        )
        rotate(s) {
            drawArc(
                brush = sweepMain,
                startAngle = 0f,
                sweepAngle = 120f,
                useCenter = false,
                topLeft = Offset(center.x - base, center.y - base),
                size = Size(base * 2f, base * 2f),
                style = Stroke(width = 4.5.dp.toPx(), cap = StrokeCap.Round),
            )
        }
        rotate(sr) {
            val r2 = base * 0.88f
            drawArc(
                brush = sweepSecond,
                startAngle = 0f,
                sweepAngle = 84f,
                useCenter = false,
                topLeft = Offset(center.x - r2, center.y - r2),
                size = Size(r2 * 2f, r2 * 2f),
                style = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round),
            )
        }
    }
}
