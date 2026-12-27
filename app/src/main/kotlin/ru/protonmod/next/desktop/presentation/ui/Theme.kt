package ru.protonmod.next.desktop.presentation.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Proton VPN-Next palette, ported from ProtonNextTheme.kt (GPL-3.0). */
object ProtonPalette {
    val Cinder = Color(0xFF0C0C14)
    val BalticSea = Color(0xFF1C1B24)
    val Bastille = Color(0xFF292733)
    val BlackCurrant = Color(0xFF3B3747)
    val GunPowder = Color(0xFF4A4658)
    val Smoky = Color(0xFF5B576B)
    val Dolphin = Color(0xFF6D697D)
    val CadetBlue = Color(0xFFA7A4B5)
    val CornflowerBlue = Color(0xFF6D4AFF)
    val Portage = Color(0xFF8A6EFF)
    val Perano = Color(0xFFC4B7FF)
    val Chambray = Color(0xFF372580)
    val SanMarino = Color(0xFF4D34B3)
    val PuertoRico = Color(0xFF4AB89A)
    val Mauvelous = Color(0xFFF08FA4)
    val TexasRose = Color(0xFFFFB84D)
    val White = Color(0xFFFFFFFF)
}

val ProtonColors = darkColorScheme(
    primary = ProtonPalette.CornflowerBlue,
    onPrimary = Color.White,
    primaryContainer = ProtonPalette.Chambray,
    onPrimaryContainer = ProtonPalette.Perano,
    secondary = ProtonPalette.Portage,
    onSecondary = Color.White,
    background = ProtonPalette.Cinder,
    onBackground = Color.White,
    surface = ProtonPalette.BalticSea,
    onSurface = Color.White,
    surfaceVariant = ProtonPalette.Bastille,
    onSurfaceVariant = ProtonPalette.CadetBlue,
    outline = ProtonPalette.GunPowder,
    error = ProtonPalette.Mauvelous,
)

val ProtonTypography = Typography(
    headlineMedium = TextStyle(fontSize = 26.sp, fontWeight = FontWeight.Bold, color = Color.White),
    titleLarge = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = Color.White),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, color = Color.White),
    bodyLarge = TextStyle(fontSize = 15.sp, color = Color.White),
    bodyMedium = TextStyle(fontSize = 14.sp, color = ProtonPalette.CadetBlue),
    labelLarge = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.SemiBold),
    labelMedium = TextStyle(fontSize = 12.sp, color = ProtonPalette.Dolphin),
)

@Composable
fun ProtonNextTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = ProtonColors, typography = ProtonTypography, content = content)
}
