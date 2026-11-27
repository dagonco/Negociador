package com.equinox.negotiator.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.unit.dp
import com.equinox.negotiator.domain.Ask
import com.equinox.negotiator.domain.HomeState

/** The request (the summary, or the sentence until the agent has chosen the service) on top in a tonal card, then the live timeline of the steps. */
@Composable
fun WorkingScreen(state: HomeState.Working) {
    Column(Modifier.fillMaxSize()) {
        LinearProgressIndicator(
            Modifier.fillMaxWidth().padding(horizontal = ScreenMargin).height(4.dp).clip(RoundedCornerShape(2.dp)),
            color = MaterialTheme.colorScheme.primary,
            trackColor = MaterialTheme.colorScheme.secondaryContainer,
        )
        Column(Modifier.weight(1f).padding(horizontal = ScreenMargin), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Surface(Modifier.fillMaxWidth().padding(top = 16.dp), color = MaterialTheme.colorScheme.surfaceContainer, shape = CardShape) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Caption("Tu petición", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(state.summary ?: requestLine(state), style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface)
                }
            }
            Text(
                "Tu agente está negociando",
                Modifier.padding(start = 4.dp, top = 20.dp, bottom = 8.dp),
                style = MaterialTheme.typography.titleLarge,
                color = MaterialTheme.colorScheme.onSurface,
            )
            StepsList(state.steps, Modifier.weight(1f).padding(horizontal = 4.dp))
        }
        InfoNote(
            "Nada se contrata sin tu toque.",
            Icons.Filled.VerifiedUser,
            Modifier.padding(horizontal = ScreenMargin, vertical = ScreenMargin),
        )
    }
}

/** The summary as soon as the service has said it; before that, the sentence the holder sent (a form has no wait). */
internal fun requestLine(state: HomeState.Working): String = when {
    state.summary != null -> "Negociando: ${state.summary}"
    state.ask is Ask.Text -> "«${state.ask.text}»"
    else -> "Negociando..."
}
