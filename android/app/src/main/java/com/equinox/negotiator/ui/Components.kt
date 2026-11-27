package com.equinox.negotiator.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Help
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.equinox.negotiator.ui.theme.extraColors

/** Card radius and the screen margin shared by every screen. */
val CardShape = RoundedCornerShape(16.dp)
val ScreenMargin = 16.dp

/**
 * The top app bar of every screen: [onBack] adds the arrow when the screen has somewhere to go back to, the "?" is
 * always there, and a long press on the title is the hidden reset of the demo ([onTitleLongPress]).
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalFoundationApi::class)
@Composable
fun NegotiatorTopBar(
    title: String,
    howItWorks: Boolean,
    onToggleHowItWorks: () -> Unit,
    onTitleLongPress: () -> Unit,
    onBack: (() -> Unit)? = null,
) {
    TopAppBar(
        title = {
            Text(
                title,
                Modifier.combinedClickable(
                    interactionSource = remember { MutableInteractionSource() },
                    indication = null, // a hidden gesture: no ripple or focus highlight on the projected screen
                    onClick = {},
                    onLongClick = onTitleLongPress,
                ),
                style = MaterialTheme.typography.titleLarge,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        },
        navigationIcon = {
            if (onBack != null) {
                IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Volver") }
            }
        },
        actions = { HowItWorksButton(howItWorks, onToggleHowItWorks) },
    )
}

/** The "?" of the top bar: it fills when the projected dashboard shows "Cómo funciona". */
@Composable
fun HowItWorksButton(active: Boolean, onClick: () -> Unit) {
    val label = if (active) "Volver al mercado" else "Cómo funciona"
    if (active) {
        FilledIconButton(onClick = onClick) { Icon(Icons.AutoMirrored.Filled.Help, contentDescription = label) }
    } else {
        IconButton(onClick = onClick) { Icon(Icons.AutoMirrored.Outlined.HelpOutline, contentDescription = label) }
    }
}

/** Fixed area under the content (composer or actions): it clears the navigation bar and the keyboard. */
@Composable
fun BottomBar(modifier: Modifier = Modifier, shape: Shape = RoundedCornerShape(0.dp), content: @Composable () -> Unit) {
    Surface(
        modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.surfaceContainer,
        shape = shape,
        shadowElevation = 6.dp,
    ) {
        Column(
            Modifier
                .windowInsetsPadding(WindowInsets.navigationBars.union(WindowInsets.ime))
                .padding(horizontal = ScreenMargin, vertical = 12.dp),
        ) { content() }
    }
}

/** Round tonal holder of an icon: the kind of a service or of a change. */
@Composable
fun Avatar(
    icon: ImageVector,
    size: Dp = 40.dp,
    container: Color = MaterialTheme.colorScheme.primaryContainer,
    tint: Color = MaterialTheme.colorScheme.onPrimaryContainer,
) {
    Surface(color = container, shape = CircleShape, modifier = Modifier.size(size)) {
        Box(contentAlignment = Alignment.Center) {
            Icon(icon, contentDescription = null, Modifier.size(size / 2), tint = tint)
        }
    }
}

/** A small rounded tag with an icon: the permanence left, the first-year difference, a seal. */
@Composable
fun TonalPill(
    text: String,
    icon: ImageVector,
    container: Color,
    content: Color,
    iconTint: Color = content,
    big: Boolean = false,
) {
    Surface(color = container, shape = RoundedCornerShape(if (big) 16.dp else 8.dp)) {
        Row(
            Modifier.padding(horizontal = if (big) 10.dp else 8.dp, vertical = if (big) 6.dp else 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Icon(icon, contentDescription = null, Modifier.size(if (big) 20.dp else 16.dp), tint = iconTint)
            Text(text, style = if (big) MaterialTheme.typography.labelLarge else MaterialTheme.typography.labelMedium, color = content)
        }
    }
}

/** The soft warning pill (permanence left, extra cost). */
@Composable
fun WarnPill(text: String, icon: ImageVector, big: Boolean = false) =
    TonalPill(text, icon, MaterialTheme.extraColors.warnContainer, MaterialTheme.extraColors.onWarnContainer, big = big)

/** A short note in the primary container (or the colors given), with an icon. */
@Composable
fun InfoNote(
    text: String,
    icon: ImageVector,
    modifier: Modifier = Modifier,
    container: Color = MaterialTheme.colorScheme.primaryContainer,
    content: Color = MaterialTheme.colorScheme.onPrimaryContainer,
    iconTint: Color = MaterialTheme.colorScheme.primary,
) {
    Surface(modifier.fillMaxWidth(), color = container, shape = CardShape) {
        Row(Modifier.padding(horizontal = 16.dp, vertical = 14.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(icon, contentDescription = null, tint = iconTint)
            Text(text, style = MaterialTheme.typography.bodyMedium, color = content)
        }
    }
}

/** Heading of a state. */
@Composable
fun Heading(text: String, modifier: Modifier = Modifier) {
    Text(text, modifier, style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.onSurface)
}

/** Small uppercase label above a block. */
@Composable
fun Caption(text: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.primary) {
    Text(text.uppercase(), modifier, style = MaterialTheme.typography.labelMedium, color = color, letterSpacing = 0.5.sp)
}

@Composable
fun BodyText(text: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.onSurface) {
    Text(text, modifier, style = MaterialTheme.typography.bodyMedium, color = color)
}
