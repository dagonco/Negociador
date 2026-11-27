package com.equinox.negotiator.ui.request

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.Service
import com.equinox.negotiator.domain.Wishes
import com.equinox.negotiator.ui.Avatar
import com.equinox.negotiator.ui.CardShape
import com.equinox.negotiator.ui.Caption
import com.equinox.negotiator.ui.InfoNote
import com.equinox.negotiator.ui.ScreenMargin
import com.equinox.negotiator.ui.label
import com.equinox.negotiator.ui.priceText

/**
 * "Qué buscas": what the holder has today and the wishes as compact controls (chips, segmented buttons, a stepper).
 * The "Negociar" button is pinned below, in the bottom bar of the screen.
 */
@Composable
fun RequestScreen(
    state: HomeState.Requesting,
    onChange: (Wishes) -> Unit,
    onSetTogether: (Boolean) -> Unit,
    onBack: () -> Unit,
) {
    BackHandler(onBack = onBack)
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = ScreenMargin).padding(bottom = ScreenMargin),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(
            subtitle(state),
            Modifier.padding(horizontal = 4.dp),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        TodayCard(state.service)
        WishesForm(state.wishes, onChange, together = state.canNegotiateTogether, onSetTogether = onSetTogether, togetherOn = state.together)
        InfoNote(
            "Tu agente compara todas las compañías con estas condiciones. Nada se contrata sin tu toque.",
            Icons.Filled.Info,
            Modifier.padding(top = 4.dp),
        )
    }
}

/** What is being asked about: the kind, or "Luz y gas" when both supplies go together. */
private fun subtitle(state: HomeState.Requesting): String =
    if (state.together) "Luz y gas juntos" else "${state.service.kind.label()} · ${state.service.company} · ${state.service.plan}"

/** The contract the request starts from. */
@Composable
private fun TodayCard(service: Service) {
    Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surfaceContainer, shape = CardShape) {
        Row(Modifier.padding(horizontal = 16.dp, vertical = 12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Avatar(Icons.Outlined.Description, size = 32.dp)
            Column(Modifier.weight(1f)) {
                Caption("Hoy tienes", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(service.company, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurface)
                Text(service.plan, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(
                service.priceText().first,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
                textAlign = TextAlign.End,
            )
        }
    }
}
