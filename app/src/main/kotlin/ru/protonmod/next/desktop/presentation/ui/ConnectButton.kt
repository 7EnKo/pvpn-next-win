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
import androidx.compose.runtime.getValue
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
import androidx.compose.ui.unit.dp
import ru.protonmod.next.desktop.presentation.AppState

/**
 * Кнопка подключения с живой анимацией вокруг:
 *  - при подключении (busy): расходящиеся волны, два встречных дуговых «спиннера» и пульсирующее свечение;
 *  - при активном VPN: ровное зелёное свечение и медленно вращающаяся дуга;
 *  - в покое: приглушённое кольцо.
 */
@Composable
fun ConnectButton(state: AppState) {
    val transition = rememberInfiniteTransition(label = "connect")
    val spin by transition.animateFloat(
        0f, 360f,
        infiniteRepeatable(tween(1500, easing = LinearEasing), RepeatMode.Restart),
        label = "spin",
    )
    val spinReverse by transition.animateFloat(
        360f, 0f,
        infiniteRepeatable(tween(2600, easing = LinearEasing), RepeatMode.Restart),
        label = "spinReverse",
    )
    val wave by transition.animateFloat(
        0f, 1f,
        infiniteRepeatable(tween(1700, easing = LinearEasing), RepeatMode.Restart),
        label = "wave",
    )
    val breath by transition.animateFloat(
        0.35f, 1f,
        infiniteRepeatable(tween(900, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "breath",
    )

    val connected = state.connected
    val busy = state.busy
    val accent = if (connected) ProtonPalette.PuertoRico else ProtonPalette.CornflowerBlue
    val accent2 = if (connected) ProtonPalette.Perano else ProtonPalette.Portage

    Box(Modifier.size(280.dp), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            val c = center
            val r = size.minDimension / 2f
            val base = r * 0.80f

            // Расходящиеся волны при подключении.
            if (busy) {
                for (k in 0..2) {
                    val t = (wave + k / 3f) % 1f
                    val radius = base * (0.80f + 0.55f * t)
                    drawCircle(
                        color = accent.copy(alpha = (1f - t) * 0.45f),
                        radius = radius,
                        center = c,
                        style = Stroke(width = 2.5.dp.toPx()),
                    )
                }
            }

            // Мягкое свечение под кнопкой.
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(
                        accent.copy(alpha = when {
                            busy -> 0.42f * breath
                            connected -> 0.30f
                            else -> 0.10f
                        }),
                        Color.Transparent,
                    ),
                    center = c,
                    radius = base * 1.05f,
                ),
                radius = base * 1.05f,
                center = c,
            )

            // Постоянное кольцо.
            drawCircle(
                color = if (connected) ProtonPalette.PuertoRico.copy(alpha = 0.35f) else ProtonPalette.Bastille,
                radius = base,
                center = c,
                style = Stroke(width = 3.dp.toPx()),
            )

            // Вращающиеся дуги.
            if (busy || connected) {
                val sweep = if (busy) 120f else 70f
                rotate(spin) {
                    drawArc(
                        brush = Brush.sweepGradient(listOf(Color.Transparent, accent, accent2, Color.Transparent), c),
                        startAngle = 0f,
                        sweepAngle = sweep,
                        useCenter = false,
                        topLeft = Offset(c.x - base, c.y - base),
                        size = Size(base * 2f, base * 2f),
                        style = Stroke(width = 4.5.dp.toPx(), cap = StrokeCap.Round),
                    )
                }
                rotate(spinReverse) {
                    val r2 = base * 0.88f
                    drawArc(
                        brush = Brush.sweepGradient(listOf(Color.Transparent, accent2.copy(alpha = 0.85f), Color.Transparent), c),
                        startAngle = 0f,
                        sweepAngle = sweep * 0.7f,
                        useCenter = false,
                        topLeft = Offset(c.x - r2, c.y - r2),
                        size = Size(r2 * 2f, r2 * 2f),
                        style = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round),
                    )
                }
            }
        }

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
