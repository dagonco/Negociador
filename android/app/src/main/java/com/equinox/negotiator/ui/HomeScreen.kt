package com.equinox.negotiator.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.ProposalKind
import com.equinox.negotiator.domain.Service
import com.equinox.negotiator.domain.Wishes
import com.equinox.negotiator.ui.request.RequestScreen
import com.equinox.negotiator.ui.theme.extraColors

/** Everything the screen can ask of the view model. */
data class HomeActions(
    val onOpenRequest: (Service) -> Unit = {},
    val onEditWishes: (Wishes) -> Unit = {},
    val onSetTogether: (Boolean) -> Unit = {},
    val onNegotiate: () -> Unit = {},
    val onSendText: (String) -> Unit = {},
    val onBack: () -> Unit = {},
    val onChangeRequest: () -> Unit = {},
    val onAuthorize: () -> Unit = {},
    val onRetry: () -> Unit = {},
    val onReset: () -> Unit = {},
    val onToggleHowItWorks: () -> Unit = {},
)

/**
 * The one screen: a Material 3 top app bar on every state (back arrow where going back does something, the title, and
 * the "?" action; a long press on the title is the hidden reset of the demo), the content of the current state, and
 * the fixed bottom area of the states that have one (the composer of home, "Negociar" of the request, the actions of
 * the proposal).
 */
@Composable
fun HomeScreen(
    state: HomeState,
    actions: HomeActions,
    howItWorks: Boolean = false,
) {
    Scaffold(
        containerColor = MaterialTheme.colorScheme.surface,
        topBar = {
            NegotiatorTopBar(
                title = screenTitle(state),
                howItWorks = howItWorks,
                onToggleHowItWorks = actions.onToggleHowItWorks,
                onTitleLongPress = actions.onReset,
                onBack = when (state) {
                    is HomeState.Requesting -> actions.onBack
                    is HomeState.Reviewing -> actions.onChangeRequest.takeUnless { state.authorizing }
                    else -> null
                },
            )
        },
        bottomBar = {
            when (state) {
                is HomeState.Idle -> AgentComposer(state.draft, actions.onSendText)
                is HomeState.Requesting -> BottomBar { PrimaryAction("Negociar", enabled = !state.wishes.isEmpty, onClick = actions.onNegotiate) }
                is HomeState.Reviewing -> ProposalActions(state, actions.onAuthorize, actions.onChangeRequest)
                is HomeState.Failed -> BottomBar { PrimaryAction("Reintentar", onClick = actions.onRetry) }
                else -> {}
            }
        },
    ) { padding ->
        Box(Modifier.padding(padding).fillMaxSize()) {
            when (state) {
                HomeState.Loading -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                is HomeState.Idle -> IdleContent(state, actions.onOpenRequest)
                is HomeState.Requesting -> RequestScreen(state, actions.onEditWishes, actions.onSetTogether, actions.onBack)
                is HomeState.Working -> WorkingScreen(state)
                is HomeState.Reviewing -> ReviewingContent(state, actions.onChangeRequest)
                is HomeState.Failed -> FailedContent(state)
            }
        }
    }
}

private fun screenTitle(state: HomeState): String = when (state) {
    HomeState.Loading, is HomeState.Idle -> "El negociador"
    is HomeState.Requesting -> "Qué buscas"
    is HomeState.Working -> "Negociando"
    is HomeState.Reviewing -> "Tu agente te propone"
    is HomeState.Failed -> "Algo no ha ido bien"
}

/** Scrolling content with the screen margins. */
@Composable
private fun ScrollingContent(content: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = ScreenMargin).padding(bottom = ScreenMargin),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) { content() }
}

@Composable
private fun IdleContent(state: HomeState.Idle, onOpenRequest: (Service) -> Unit) {
    ScrollingContent {
        if (state.changed) ChangeDoneLine()
        state.unclear?.let { UnclearNote(it) }
        Heading("Tus servicios", Modifier.padding(horizontal = 4.dp))
        ServicesList(state.portfolio.services, onSelect = onOpenRequest)
    }
}

/** "Cambio hecho. Así quedan tus servicios.", shown once after authorizing. */
@Composable
private fun ChangeDoneLine() {
    TonalPill(
        "Cambio hecho. Así quedan tus servicios.",
        Icons.Filled.Check,
        MaterialTheme.extraColors.okContainer,
        MaterialTheme.extraColors.onOkContainer,
        iconTint = MaterialTheme.extraColors.ok,
        big = true,
    )
}

/** What the agent said when it could not tell which service the sentence meant; the sentence stays in the composer. */
@Composable
private fun UnclearNote(message: String) {
    InfoNote(
        message,
        Icons.Outlined.Info,
        container = MaterialTheme.extraColors.warnContainer,
        content = MaterialTheme.extraColors.onWarnContainer,
        iconTint = MaterialTheme.extraColors.onWarnContainer,
    )
}

@Composable
private fun ReviewingContent(state: HomeState.Reviewing, onChangeRequest: () -> Unit) {
    BackHandler(onBack = onChangeRequest)
    ScrollingContent {
        BodyText(state.proposal.wishesSummary, Modifier.padding(horizontal = 4.dp), MaterialTheme.colorScheme.onSurfaceVariant)
        ProposalCard(state.proposal)
    }
}

/** Fixed bottom bar of the proposal: both choices in one row, or only "Cambiar lo que pido" for the keep proposal. */
@Composable
private fun ProposalActions(state: HomeState.Reviewing, onAuthorize: () -> Unit, onChangeRequest: () -> Unit) {
    BottomBar {
        if (state.proposal.kind == ProposalKind.Keep) {
            PrimaryAction("Cambiar lo que pido", onClick = onChangeRequest)
        } else {
            Text(
                "Nada cambia hasta que autorices.",
                Modifier.fillMaxWidth().padding(bottom = 10.dp),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(onClick = onChangeRequest, enabled = !state.authorizing, modifier = Modifier.height(ActionHeight)) {
                    Text("Cambiar lo que pido", style = MaterialTheme.typography.labelLarge)
                }
                PrimaryAction("Autorizar", Modifier.weight(1f), enabled = !state.authorizing, busy = state.authorizing, onClick = onAuthorize)
            }
        }
    }
}

private val ActionHeight = 52.dp

/** Filled, full-height button of a bottom bar. */
@Composable
private fun PrimaryAction(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, busy: Boolean = false, onClick: () -> Unit) {
    Button(onClick = onClick, enabled = enabled, modifier = modifier.fillMaxWidth().height(ActionHeight)) {
        if (busy) {
            CircularProgressIndicator(Modifier.size(18.dp), color = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.38f), strokeWidth = 2.dp)
            Box(Modifier.size(8.dp))
        }
        Text(text, style = MaterialTheme.typography.labelLarge)
    }
}

@Composable
private fun FailedContent(state: HomeState.Failed) {
    ScrollingContent {
        Heading("Algo no ha ido bien", Modifier.padding(horizontal = 4.dp))
        BodyText(state.message, Modifier.fillMaxWidth().padding(horizontal = 4.dp), MaterialTheme.colorScheme.error)
    }
}
