package com.equinox.negotiator.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/** "Azul Telefónica" palette, the tokens approved in the mockup. */
private val Primary = Color(0xFF0066FF)
private val OnPrimary = Color(0xFFFFFFFF)
private val PrimaryContainer = Color(0xFFD9E4FF)
private val OnPrimaryContainer = Color(0xFF001B44)
private val SecondaryContainer = Color(0xFFDDE3F6)
private val OnSecondaryContainer = Color(0xFF131A2E)
private val Surface = Color(0xFFFFFFFF)
private val SurfaceContainerLow = Color(0xFFF5F6FB)
private val SurfaceContainer = Color(0xFFEFF1F8)
private val SurfaceContainerHigh = Color(0xFFE8EBF4)
private val OnSurface = Color(0xFF1A1C22)
private val OnSurfaceVariant = Color(0xFF454853)
private val Outline = Color(0xFF757885)
private val OutlineVariant = Color(0xFFC6C9D6)

private val LightColors = lightColorScheme(
    primary = Primary,
    onPrimary = OnPrimary,
    primaryContainer = PrimaryContainer,
    onPrimaryContainer = OnPrimaryContainer,
    // Not part of the approved tokens: a quiet blue-grey that stays out of the way of the primary.
    secondary = Color(0xFF555B70),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = SecondaryContainer,
    onSecondaryContainer = OnSecondaryContainer,
    background = Surface,
    onBackground = OnSurface,
    surface = Surface,
    onSurface = OnSurface,
    surfaceVariant = SurfaceContainerHigh,
    onSurfaceVariant = OnSurfaceVariant,
    surfaceTint = Primary,
    surfaceContainerLowest = Surface,
    surfaceContainerLow = SurfaceContainerLow,
    surfaceContainer = SurfaceContainer,
    surfaceContainerHigh = SurfaceContainerHigh,
    surfaceContainerHighest = SurfaceContainerHigh,
    outline = Outline,
    outlineVariant = OutlineVariant,
)

/** Semantic colors Material 3 has no slot for: success and the soft warning of extra costs and permanence. */
@Immutable
data class ExtraColors(
    val ok: Color,
    val okContainer: Color,
    val onOkContainer: Color,
    val warnContainer: Color,
    val onWarnContainer: Color,
)

private val LightExtraColors = ExtraColors(
    ok = Color(0xFF1B7A3E),
    okContainer = Color(0xFFD6F2DD),
    onOkContainer = Color(0xFF04361A),
    warnContainer = Color(0xFFFFE9C7),
    onWarnContainer = Color(0xFF4A2F00),
)

private val LocalExtraColors = staticCompositionLocalOf { LightExtraColors }

/** The extra semantic colors of the current theme, next to `MaterialTheme.colorScheme`. */
val MaterialTheme.extraColors: ExtraColors
    @Composable get() = LocalExtraColors.current

/** Always light and never dynamic: the phone is projected. Material 3 default type scale (Roboto on Android). */
@Composable
fun NegotiatorTheme(content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalExtraColors provides LightExtraColors) {
        MaterialTheme(colorScheme = LightColors, content = content)
    }
}
