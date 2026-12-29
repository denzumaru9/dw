package id.dw.terminal

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Green = Color(0xFF00FF41)
private val DarkGreen = Color(0xFF003B12)
private val Black = Color(0xFF000000)
private val Panel = Color(0xFF0D120E)
private val Ink = Color(0xFFE6F2E8)

private val DwColors = darkColorScheme(
    primary = Green,
    onPrimary = Black,
    primaryContainer = DarkGreen,
    onPrimaryContainer = Ink,
    secondary = Green,
    onSecondary = Black,
    secondaryContainer = DarkGreen,
    onSecondaryContainer = Ink,
    background = Black,
    onBackground = Ink,
    surface = Black,
    onSurface = Ink,
    surfaceVariant = Panel,
    onSurfaceVariant = Ink,
    surfaceContainerLowest = Black,
    surfaceContainerLow = Panel,
    surfaceContainer = Panel,
    surfaceContainerHigh = Panel,
    surfaceContainerHighest = Panel,
    outline = Color(0xFF2F5A3A),
    outlineVariant = Color(0xFF1C3322)
)

/** Single black theme shared by every DW screen. */
@Composable
fun DwTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DwColors, content = content)
}
